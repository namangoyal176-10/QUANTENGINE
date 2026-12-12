"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, BookOpen, Check, Pause, Play, SkipForward, Wallet as WalletIcon } from "lucide-react";
import Link from "next/link";
import { passwordStrength } from "./password-strength";
import { endBrowserSession } from "./session-boundary";
import { api, inr, type Candle, type Fill, type PaperOrder, type Profile, type Session, type Wallet } from "./api";
import { MarketChart } from "./chart";
import { Load, PageHeading, SymbolSelect } from "./market";

type Lesson = { id: string; title: string; body: string; question: string; choices: string[]; exercise: string };
export type Curriculum = { lessons: Lesson[]; progress: Record<string, { passed: boolean; attempts: number }> };

export function Academy({ initialLesson }: { initialLesson?: string }) {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["academy"], queryFn: () => api<Curriculum>("/academy") });
  const [requestedLesson, setId] = useState(initialLesson ?? "markets");
  const id = query.data?.lessons.some(lesson => lesson.id === requestedLesson) ? requestedLesson : "markets";
  const [exampleRange, setExampleRange] = useState(20);
  const showExample = id === "charts" || id === "indicators";
  const example = useQuery({ queryKey: ["lesson-example", exampleRange], enabled: showExample,
    queryFn: () => api<{ candles: Candle[] }>(`/stocks/RELIANCE?limit=${exampleRange}`) });
  const [choice, setChoice] = useState<number>();
  const [message, setMessage] = useState("");
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  const lesson = query.data?.lessons.find(item => item.id === id);
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (choice == null) return;
    const lessonId = id;
    setBusy(true); setError(null);
    try {
      const grade = await api<{ correct: boolean; passed: boolean; attempts: number }>(`/academy/${lessonId}/answers`, "POST", { answer: choice });
      client.setQueryData<Curriculum>(["academy"], old => old && ({ ...old, progress: { ...old.progress, [lessonId]: grade } }));
      setMessage(grade.correct ? "Correct. Your progress is saved." : "Try again after reviewing the lesson.");
    } catch (error) { setError(error as Error); } finally { setBusy(false); }
  }
  return <><PageHeading title="Trading academy" subtitle="Work through the foundations, then apply them in the simulator." /><Load pending={query.isPending} error={query.error} />
    {query.data && lesson && <div className="dashboard-grid reverse"><section className="panel inset lesson-nav"><h2>Curriculum</h2>
      {query.data.lessons.map((item, index) => <button className={item.id === id ? "selected" : ""} key={item.id} disabled={busy} onClick={() => { setId(item.id); setChoice(undefined); setMessage(""); setError(null); }}><span>{index + 1}. {item.title}</span>{query.data?.progress[item.id]?.passed && <Check aria-label="Passed" size={16} />}</button>)}</section>
      <section className="panel inset lesson"><span className="eyebrow"><BookOpen size={16} /> LESSON</span><h2>{lesson.title}</h2><p>{lesson.body}</p><div className="exercise"><strong>Try it in the workspace</strong><p>{lesson.exercise}</p>
          <Link className="text-link" href={id === "charts" || id === "indicators" ? "/terminal/markets"
            : id === "risk" ? "/terminal/planner" : id === "strategies" || id === "quant" ? "/terminal/backtesting" : "/terminal/paper"}>Open practice workspace</Link></div>
        {showExample && <><div className="segments" aria-label="Example candle range">{[20, 60].map(item => <button key={item} className={item === exampleRange ? "selected" : ""} onClick={() => setExampleRange(item)}>{item}D</button>)}</div>
          <Load pending={example.isPending} error={example.error} />{example.data && <MarketChart candles={example.data.candles} height={220} label="Synthetic lesson candlestick example" />}</>}
        <form className="stack" onSubmit={submit}><fieldset><legend>{lesson.question}</legend>
          {lesson.choices.map((option, index) => <label className="checkbox choice" key={option}><input type="radio" name="answer" checked={choice === index} onChange={() => setChoice(index)} /> {option}</label>)}</fieldset>
          <div><button type="submit" className="button primary" disabled={choice == null || busy}>Check answer</button></div>
          {message && <p role="status">{message}</p>}<Load error={error} />
        </form></section></div>}
  </>;
}

function WalletMetrics({ wallet }: { wallet?: Wallet }) {
  return <div className="metric-grid">
    {[["Available cash", wallet?.available_cash], ["Portfolio value", wallet?.equity], ["Realized P&L", wallet?.realized], ["Unrealized P&L", wallet?.unrealized]]
      .map(([label, value]) => <div className="panel metric" key={label}><div><span>{label}</span><WalletIcon size={16} /></div><strong>{inr(value)}</strong></div>)}
  </div>;
}

function FillTable({ fills, journal = false }: { fills: Fill[]; journal?: boolean }) {
  if (!fills.length) return <p className="muted inset">No executions yet. Place a virtual order in Paper trading.</p>;
  return <div className="table-scroll"><table><thead><tr>{["Instrument", "Side", "Shares", "Fill price", "Fee", "Cash change", "Realized P&L", ...(journal ? ["Recorded"] : [])].map(column => <th key={column}>{column}</th>)}</tr></thead>
    <tbody>{fills.map(fill => <tr key={fill.key}><td>{fill.symbol}</td><td>{fill.side === "buy" ? "Buy" : "Sell"}</td><td>{fill.shares}</td><td>{inr(fill.price)}</td><td>{inr(fill.fee)}</td><td>{inr(fill.cash_delta)}</td><td>{inr(fill.realized)}</td>{journal && <td>{new Date(fill.created * 1000).toISOString().slice(0, 16).replace("T", " ")} UTC</td>}</tr>)}</tbody></table></div>;
}

export function Paper({ symbol, setSymbol, beginner = false }: { symbol: string; setSymbol: (value: string) => void; beginner?: boolean }) {
  const query = useQuery({ queryKey: ["paper"], queryFn: () => api<Wallet>("/paper") });
  const client = useQueryClient();
  const [side, setSide] = useState("buy");
  const [shares, setShares] = useState("1");
  const [kind, setKind] = useState("market");
  const [limit, setLimit] = useState("");
  const [stop, setStop] = useState("");
  const [practice, setPractice] = useState<{ symbol: string; shares: number; entry: string; target: string; stop: string }>();
  const [confirmed, setConfirmed] = useState(false);
  useEffect(() => {
    const saved = window.sessionStorage.getItem("qe_paper_practice");
    if (!saved) return;
    window.sessionStorage.removeItem("qe_paper_practice");
    try {
      const terms = JSON.parse(saved);
      queueMicrotask(() => { setPractice(terms); setShares(String(terms.shares)); });
    } catch { /* A malformed practice draft has no effect on the order ticket. */ }
  }, []);
  const [error, setError] = useState<Error | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const orderRef = useRef<{ fingerprint: string; key: string } | null>(null);
  const instrument = practice?.symbol ?? (symbol === "NIFTY50" ? "RELIANCE" : symbol);
  async function changeOrder(path: string, method: string) {
    setBusy(true); setError(null); setMessage("");
    try {
      await api(path, method);
      await client.invalidateQueries({ queryKey: ["paper"] });
    } catch (error) { setError(error as Error); } finally { setBusy(false); }
  }
  async function order(event: FormEvent) {
    event.preventDefault();
    if (practice && !confirmed) return;
    setBusy(true); setError(null); setMessage("");
    const terms = { symbol: instrument, side, shares: Number(shares), kind,
      ...(["limit", "target", "bracket"].includes(kind) ? { limit } : {}),
      ...(["stop", "bracket"].includes(kind) ? { stop } : {}) };
    const fingerprint = JSON.stringify(terms);
    if (orderRef.current?.fingerprint !== fingerprint) orderRef.current = { fingerprint, key: crypto.randomUUID() };
    try {
      const fill = await api<(Fill | PaperOrder) & { status: string }>("/paper/orders", "POST", { key: orderRef.current.key, ...terms });
      setMessage("price" in fill ? `Filled ${fill.shares} ${fill.symbol} at ${inr(fill.price)} with a ${inr(fill.fee)} fee.`
        : `Order ${fill.status}. Advance the simulation to check open conditions.`);
      setPractice(undefined); setConfirmed(false);
      orderRef.current = null;
      await client.invalidateQueries({ queryKey: ["paper"] });
    } catch (error) { setError(error as Error); } finally { setBusy(false); }
  }
  return <><PageHeading title="Paper trading" subtitle="Practice long-only cash orders with virtual money and a reconciled ledger." />
    {beginner && <section className="panel inset study-card top-gap"><h2>Your first paper order</h2><p className="muted">Choose an instrument and the number of shares. A market order fills at the current synthetic close in this simulator. A limit order fills only if the selected price is reached when you advance the simulation.</p><p className="muted">A buy uses virtual cash and adds to your holdings. A sale of existing shares updates your realized gain or loss after the fee.</p><Link className="text-link" href="/terminal/academy?lesson=practice">Review the practice lesson <ArrowRight size={15} /></Link></section>}
    <Load pending={query.isPending} error={query.error} /><WalletMetrics wallet={query.data} />
    <div className="dashboard-grid form-grid"><form className="panel inset stack" onSubmit={order}><h2>Order ticket</h2><p className="muted small">Market-style fills use the synthetic daily close and a fixed 10 bps paper fee.</p>
      {practice && <div className="exercise"><strong>Practice plan for {practice.symbol}</strong>
      <p>Hypothetical entry {inr(practice.entry)} · Target {inr(practice.target)} · Stop {inr(practice.stop)}. This ticket submits only the selected order; add protective orders after the entry fills.</p>
      <label className="checkbox"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} /> Confirm this simulated order</label>
      <button className="text-link" type="button" onClick={() => { setPractice(undefined); setConfirmed(false); }}>Discard practice draft</button>
      </div>}
      <SymbolSelect symbol={instrument} setSymbol={value => { setPractice(undefined); setConfirmed(false); setSymbol(value); }} tradable />
      <label>Side<select value={side} onChange={event => { setSide(event.target.value); setKind("market"); setConfirmed(false); }}><option value="buy">Buy</option><option value="sell">Sell existing shares</option></select></label>
      <label>Order type<select value={kind} onChange={event => { setKind(event.target.value); setConfirmed(false); }}>
        <option value="market">Market</option><option value="limit">Limit</option>{side === "sell" && <><option value="stop">Stop-loss</option><option value="target">Target</option><option value="bracket">Stop and target bracket</option></>}
      </select></label>
      {["limit", "target", "bracket"].includes(kind) && <label>Limit or target (₹)<input required type="number" min=".01" step=".01" value={limit} onChange={event => { setLimit(event.target.value); setConfirmed(false); }} /></label>}
      {["stop", "bracket"].includes(kind) && <label>Stop price (₹)<input required type="number" min=".01" step=".01" value={stop} onChange={event => { setStop(event.target.value); setConfirmed(false); }} /></label>}
      <label>Quantity<input required type="number" min="1" max="10000" value={shares} onChange={event => { setShares(event.target.value); setConfirmed(false); }} /></label><button className="button primary" disabled={busy || Boolean(practice && !confirmed)} type="submit">{busy ? "Processing…" : "Submit paper order"}</button>
      {message && <p role="status" className="positive">{message}</p>}<Load error={error} /></form>
      <section className="panel"><div className="block-heading"><div><h2>Holdings</h2><p>{query.data?.reconciled ? "Cash ledger reconciled" : "Synthetic close valuation"}</p></div></div>
      {query.data?.holdings.length ? <div className="table-scroll"><table><thead><tr><th>Symbol</th><th>Shares</th><th>Cost basis</th><th>Value</th><th>Unrealized P&L</th></tr></thead><tbody>{query.data.holdings.map(item => <tr key={item.symbol}><td>{item.symbol}</td><td>{item.shares}{item.available_shares < item.shares && <small> ({item.available_shares} free)</small>}</td><td>{inr(item.basis)}</td><td>{inr(item.value)}</td><td>{inr(item.unrealized)}</td></tr>)}</tbody></table></div> : <p className="muted inset">Your virtual portfolio is empty.</p>}</section>
    </div>
    <section className="panel top-gap"><div className="block-heading"><div><h2>Conditional orders</h2>
      <p>Synthetic session {query.data?.as_of ?? "—"} · {query.data?.sessions_remaining ?? "—"} remaining · Reserved cash {inr(query.data?.reserved_cash)}</p></div>
      <button className="button secondary" disabled={busy || !query.data?.sessions_remaining}
        onClick={() => void changeOrder(`/paper/advance?expected_cursor=${query.data?.cursor}`, "POST")}>Advance simulation</button></div>
      {query.data?.orders.length ? <div className="table-scroll"><table><thead><tr><th>Instrument</th><th>Order</th><th>Shares</th><th>Limit / target</th><th>Stop</th><th>Status</th><th>Action</th></tr></thead><tbody>
      {query.data.orders.map(item => <tr key={item.key}><td>{item.symbol}</td><td>{item.side} {item.kind}</td><td>{item.shares}</td><td>{inr(item.limit)}</td><td>{inr(item.stop)}</td><td>{item.status}</td>
      <td>{item.status === "open" && <button disabled={busy} className="button secondary" onClick={() => void changeOrder(`/paper/orders/${item.key}`, "DELETE")}>Cancel order</button>}</td></tr>)}
      </tbody></table></div> : <p className="muted inset">Limit and protective orders evaluate against the next synthetic candle after you advance the simulation.</p>}
    </section>
    <section className="panel top-gap"><div className="block-heading"><div><h2>Recent fills</h2><p>Price, costs and recorded cash movement</p></div></div><FillTable fills={query.data?.fills ?? []} /></section>
  </>;
}

export function Journal() {
  const [offset, setOffset] = useState(0);
  const query = useQuery({ queryKey: ["paper", "journal", offset], queryFn: () => api<Wallet>(`/paper?offset=${offset}`) });
  return <><PageHeading title="Trading journal" subtitle="Review the recorded fees, transactions and realized results of paper trades." />
    <Load pending={query.isPending} error={query.error} /><WalletMetrics wallet={query.data} />
    <section className="panel"><div className="block-heading"><div><h2>Executions and cash movements</h2><p>{query.data?.reconciled ? `Ledger reconciles to ${inr(query.data.cash)}` : "Paper trades only"}</p></div>
      <div className="segments"><button disabled={offset === 0} onClick={() => setOffset(value => value - 50)}>Previous</button><button disabled={(query.data?.fills.length ?? 0) < 50} onClick={() => setOffset(value => value + 50)}>Next</button></div>
    </div><FillTable fills={query.data?.fills ?? []} journal /></section></>;
}

type ReplayGame = { id: string; symbol: string; cash: string; equity: string; shares: number; pending: { side: string; shares: number } | null;
  price_source: string; complete: boolean; remaining: number; candles: Candle[]; events: { side: string; shares: number; date: string; price: string; status: string }[] };
export function Replay({ symbol, setSymbol, mode }: { symbol: string; setSymbol: (value: string) => void; mode: string }) {
  const [game, setGame] = useState<ReplayGame>();
  const [length, setLength] = useState(30);
  const [speed, setSpeed] = useState(900);
  const [playing, setPlaying] = useState(false);
  const [side, setSide] = useState("buy");
  const [shares, setShares] = useState("1");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const instrument = symbol === "NIFTY50" ? "RELIANCE" : symbol;
  const advance = useCallback(async () => {
    if (!game || busy || game.complete) return;
    setBusy(true); setError(null);
    try {
      const next = await api<ReplayGame>(`/replays/${game.id}/advance?expected_remaining=${game.remaining}`, "POST");
      setGame(next); if (next.complete) setPlaying(false);
    } catch (error) { setError(error as Error); setPlaying(false); } finally { setBusy(false); }
  }, [game, busy]);
  useEffect(() => {
    if (!playing || busy) return;
    const timer = window.setTimeout(() => void advance(), speed);
    return () => clearTimeout(timer);
  }, [advance, busy, playing, speed]);
  async function start() {
    setBusy(true); setError(null); setPlaying(false);
    try { setGame(await api<ReplayGame>("/replays", "POST", { symbol: instrument, length, mode })); }
    catch (error) { setError(error as Error); } finally { setBusy(false); }
  }
  async function queue(event: FormEvent) {
    event.preventDefault();
    if (!game) return;
    setBusy(true); setError(null);
    try { setGame(await api<ReplayGame>(`/replays/${game.id}/order`, "PUT", { side, shares: Number(shares) })); }
    catch (error) { setError(error as Error); } finally { setBusy(false); }
  }
  return <><PageHeading title="Market replay" subtitle="Reveal one candle at a time and simulate orders at the next open. Replay uses a separate virtual wallet." />
    <div className="panel controls"><SymbolSelect symbol={instrument} setSymbol={setSymbol} tradable mode={mode} /><label>Replay length<select value={length} onChange={event => setLength(Number(event.target.value))}>{[15, 30, 60].map(value => <option key={value}>{value}</option>)}</select></label>
      <button className="button primary" onClick={start} disabled={busy}>Start replay</button></div><Load error={error} />
    {game && <><div className="dashboard-grid top-gap"><section className="panel"><div className="block-heading"><div><h2>{game.symbol} · {game.price_source}</h2><p>{game.complete ? "Replay completed" : `${game.remaining} candles remaining`}</p></div><div className="segments"><button disabled={busy || game.complete} aria-label="Reveal next candle" onClick={advance}><SkipForward size={15} /> Step</button>
      <button disabled={game.complete} onClick={() => setPlaying(old => !old)}>{playing ? <Pause size={15} /> : <Play size={15} />}{playing ? "Pause" : "Play"}</button></div></div>
      <MarketChart candles={game.candles} /><div className="chart-footer"><span>Visible through {game.candles.at(-1)?.date}</span><label>Speed <select value={speed} onChange={event => setSpeed(Number(event.target.value))}><option value={1600}>Slow</option><option value={900}>Normal</option><option value={350}>Fast</option></select></label></div></section>
      <form className="panel inset stack" onSubmit={queue}><h2>Replay order</h2><p className="muted small">Cash {inr(game.cash)} · {game.shares} shares · Equity {inr(game.equity)}</p>
        <label>Side<select value={side} onChange={event => setSide(event.target.value)}><option value="buy">Buy</option><option value="sell">Sell</option></select></label><label>Shares<input type="number" min="1" max="1000" value={shares} onChange={event => setShares(event.target.value)} /></label>
        <button className="button secondary" disabled={busy || !!game.pending || game.complete}>Queue for next open</button>
        {game.pending && <p role="status">Queued {game.pending.side} for {game.pending.shares} shares.</p>}</form></div>
      <section className="panel inset top-gap"><h2>Replay review</h2><p>Marked P&L {inr(Number(game.equity) - 100000)} · {game.events.length} recorded order events</p>
        {game.events.length > 0 && <div className="table-scroll"><table><thead><tr><th>Date</th><th>Side</th><th>Shares</th><th>Open price</th><th>Status</th></tr></thead><tbody>{game.events.map(event => <tr key={event.date}><td>{event.date}</td><td>{event.side}</td><td>{event.shares}</td><td>{inr(event.price)}</td><td>{event.status}</td></tr>)}</tbody></table></div>}
        <p className="muted small">Compare each recorded entry with your plan. Virtual positions are marked at the last revealed close.</p></section></>}
  </>;
}

export function SettingsPage({ session }: { session: Session }) {
  const client = useQueryClient();
  const p = session.profile;
  const [profile, setProfile] = useState<Profile>({ name: p.name ?? "", objective: p.objective ?? "", interests: p.interests ?? "",
    experience: p.experience ?? "new", style: p.style ?? "exploring", mode: p.mode ?? "beginner", risk_pct: p.risk_pct ?? 1,
    market: "NSE cash equities", starting_capital: p.starting_capital ?? 100000, notifications: p.notifications ?? true });
  const [success, setSuccess] = useState("");
  const [error, setError] = useState<Error | null>(null);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  async function save(event: FormEvent) {
    event.preventDefault(); setSuccess(""); setError(null); setBusy(true);
    try {
      const user = await api<Session>("/auth/me", "PUT", profile);
      client.setQueryData(["session"], user); await client.invalidateQueries({ queryKey: ["paper"] });
      setProfile(old => ({ ...old, starting_capital: user.profile.starting_capital }));
      setSuccess("Preferences saved.");
    } catch (error) { setError(error as Error); } finally { setBusy(false); }
  }
  async function deleteAccount(event: FormEvent) {
    event.preventDefault();
    if (!window.confirm("Permanently delete the account, paper history and learning progress?")) return;
    setBusy(true); setError(null);
    try { await api("/auth/me", "DELETE", { email: session.email, password }); client.clear(); endBrowserSession(); }
    catch (error) { setError(error as Error); } finally { setBusy(false); }
  }
  return <><PageHeading title={p.objective ? "Workspace settings" : "Set up your workspace"} subtitle="Save your learning preferences and simulated risk assumptions." />
    <form className="panel inset stack" onSubmit={save}><h2>Profile and preferences</h2>
    {session.workspace_id && <p className="muted small">Workspace ID <code>{session.workspace_id}</code></p>}<div className="form-fields auto">
      <label>Display name<input required maxLength={60} value={profile.name} onChange={event => setProfile({ ...profile, name: event.target.value })} /></label>
      <label>Learning objective<input required maxLength={120} value={profile.objective} onChange={event => setProfile({ ...profile, objective: event.target.value })} /></label>
      <label>Research interests<input maxLength={120} value={profile.interests} onChange={event => setProfile({ ...profile, interests: event.target.value })} /></label>
      <label>Experience<select value={profile.experience} onChange={event => setProfile({ ...profile, experience: event.target.value })}><option value="new">New to markets</option><option value="intermediate">Intermediate</option><option value="advanced">Advanced</option></select></label>
      <label>Preferred workspace mode<select value={profile.mode} onChange={event => setProfile({ ...profile, mode: event.target.value as Profile["mode"] })}><option value="beginner">Beginner</option><option value="professional">Professional</option></select></label>
      <label>Trading style<select value={profile.style} onChange={event => setProfile({ ...profile, style: event.target.value })}><option value="exploring">Exploring</option><option value="swing">Swing</option><option value="position">Position</option></select></label>
      <label>Preferred market<select value={profile.market} onChange={event => setProfile({ ...profile, market: event.target.value })}><option>NSE cash equities</option></select></label>
      <label>Starting virtual capital (₹)<input type="number" min="1000" max="10000000" disabled={session.demo} readOnly value={profile.starting_capital} /></label>
      <label>Research risk budget (%)<input type="number" min=".01" max="10" step=".01" required value={profile.risk_pct} onChange={event => setProfile({ ...profile, risk_pct: Number(event.target.value) })} /></label>
    </div><label className="checkbox"><input type="checkbox" checked={profile.notifications} onChange={event => setProfile({ ...profile, notifications: event.target.checked })} /> Save preference for future alerts</label><div><button className="button primary" disabled={busy}>Save preferences</button></div>{success && <p className="positive" role="status">{success}</p>}</form>
    <PasswordSettings enabled={session.password_enabled} />
    {session.password_enabled && <form className="panel inset stack top-gap" onSubmit={deleteAccount}><h2>Delete account</h2><p className="muted">Account deletion removes the workspace, paper trades and learning progress.</p><label>Current password<input required type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} /></label><div><button className="button destructive" disabled={busy}>Delete my account</button></div></form>}
    <Load error={error} />
  </>;
}


function PasswordSettings({ enabled }: { enabled: boolean }) {
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  async function change(event: FormEvent) {
    event.preventDefault(); setError(""); setMessage("");
    if (password !== confirm) { setError("Passwords must match"); return; }
    setBusy(true);
    try {
      await api("/auth/password/change", "POST", { current, password });
      setCurrent(""); setPassword(""); setConfirm("");
      setMessage("Password updated. Other sessions were signed out.");
    } catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }
  return <section id="change-password" className="panel inset top-gap auth-password-settings"><h2>Change password</h2>
    {enabled ? <form className="stack" onSubmit={change}>
      <label>Current password<input required type={visible ? "text" : "password"} autoCapitalize="none" autoCorrect="off" spellCheck={false} maxLength={128} autoComplete="current-password" value={current} onChange={event => setCurrent(event.target.value)} /></label>
      <label>New password<input required minLength={12} type={visible ? "text" : "password"} autoCapitalize="none" autoCorrect="off" spellCheck={false} maxLength={128} autoComplete="new-password" value={password} onChange={event => setPassword(event.target.value)} /></label>
      <label>Confirm new password<input required minLength={12} type={visible ? "text" : "password"} autoCapitalize="none" autoCorrect="off" spellCheck={false} maxLength={128} autoComplete="new-password" value={confirm} onChange={event => setConfirm(event.target.value)} /></label>
      <p className="muted small" aria-live="polite">{passwordStrength(password)}</p>
      <div className="choice-row"><button type="button" className="button quiet" aria-pressed={visible} onClick={() => setVisible(value => !value)}>{visible ? "Hide passwords" : "Show passwords"}</button><button type="submit" className="button secondary" aria-busy={busy} disabled={busy}>{busy ? "Updating…" : "Update password"}</button></div>
      {message && <p role="status" className="positive">{message}</p>}
      {error && <p role="alert" className="error">{error}</p>}
    </form> : <p className="muted">This workspace uses social sign-in. You can set a password through <Link href="/forgot-password">email recovery</Link> where configured.</p>}
  </section>;
}

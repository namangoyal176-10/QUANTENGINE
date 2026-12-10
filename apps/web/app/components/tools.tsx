"use client";

import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, inr, pct, type DataSource, type Wallet } from "./api";
import { Load, PageHeading, SymbolSelect } from "./market";

type ExchangeEvent = { type: string; id?: string; maker?: string; taker?: string; ticks?: number; quantity?: number; reason?: string };
type ExchangeResult = { bids: BookOrder[]; asks: BookOrder[]; events: ExchangeEvent[] };
type BookOrder = { id: string; ticks: number; quantity: number };
type ExchangeCommand = { id: string; command: string; side?: string; ticks?: number; quantity?: number };
const seed: ExchangeCommand[] = [
  { id: "ask-a", command: "limit", side: "sell", ticks: 50000, quantity: 20 },
  { id: "ask-b", command: "limit", side: "sell", ticks: 50000, quantity: 15 },
  { id: "bid-a", command: "limit", side: "buy", ticks: 49950, quantity: 25 },
];

export function Exchange() {
  const [commands, setCommands] = useState<ExchangeCommand[]>([]);
  const [command, setCommand] = useState("limit");
  const [side, setSide] = useState("buy");
  const [id, setId] = useState("order-1");
  const [price, setPrice] = useState("500");
  const [quantity, setQuantity] = useState("10");
  const [result, setResult] = useState<ExchangeResult>();
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  async function run(next: ExchangeCommand[]) {
    setBusy(true); setError(null);
    try { setResult(await api<ExchangeResult>("/exchange", "POST", next)); setCommands(next); }
    catch (failure) { setError(failure as Error); } finally { setBusy(false); }
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    const next: ExchangeCommand = { id, command };
    if (command !== "cancel") { next.side = side; next.quantity = Number(quantity); }
    if (command === "limit") next.ticks = Math.round(Number(price) * 100);
    void run([...commands, next]);
  }
  const orderBook = (items: BookOrder[]) => items.length ? <div className="table-scroll"><table><thead><tr><th>Order</th><th>Price</th><th>Shares</th></tr></thead><tbody>
    {items.map(item => <tr key={item.id}><td>{item.id}</td><td>{inr(item.ticks / 100)}</td><td>{item.quantity}</td></tr>)}</tbody></table></div> : <p className="inset muted">No working orders.</p>;
  return <><PageHeading title="Synthetic exchange" subtitle="Explore price-time matching, partial fills, cancellations and market-order liquidity." action={<button className="button secondary" onClick={() => run(seed)} disabled={busy}>Load example book</button>} />
    <form className="panel controls" onSubmit={submit}>
      <label>Command<select value={command} onChange={event => setCommand(event.target.value)}><option value="limit">Limit order</option><option value="market">Market order</option><option value="cancel">Cancel</option></select></label>
      <label>Order ID<input value={id} onChange={event => setId(event.target.value)} required maxLength={36} pattern="[A-Za-z0-9_\-]+" /></label>
      {command !== "cancel" && <><label>Side<select value={side} onChange={event => setSide(event.target.value)}><option value="buy">Buy</option><option value="sell">Sell</option></select></label>
        <label>Shares<input type="number" min="1" max="100000" required value={quantity} onChange={event => setQuantity(event.target.value)} /></label></>}
      {command === "limit" && <label>Limit price (₹)<input type="number" min=".01" max="1000000" step=".01" required value={price} onChange={event => setPrice(event.target.value)} /></label>}
      <button type="submit" className="button primary" disabled={busy || commands.length >= 100}>Submit command</button>
      <button type="button" className="button secondary" disabled={busy || !commands.length} onClick={() => { setCommands([]); setResult(undefined); setError(null); }}>Clear book</button>
    </form><Load error={error} />
    <div className="dashboard-grid form-grid"><section className="panel"><div className="block-heading"><h2>Bids</h2></div>{orderBook(result?.bids ?? [])}</section>
      <section className="panel"><div className="block-heading"><h2>Asks</h2></div>{orderBook(result?.asks ?? [])}</section></div>
    <section className="panel top-gap"><div className="block-heading"><div><h2>Matching events</h2><p>Synthetic liquidity · Maker price · FIFO at each level</p></div></div>
      {result?.events.length ? <div className="table-scroll"><table><thead><tr><th>Event</th><th>Order</th><th>Counterparty</th><th>Price</th><th>Shares</th><th>Reason</th></tr></thead>
        <tbody>{result.events.toReversed().map((entry, index) => <tr key={index}><td>{entry.type}</td><td>{entry.taker ?? entry.id}</td><td>{entry.maker ?? "—"}</td><td>{entry.ticks == null ? "—" : inr(entry.ticks / 100)}</td><td>{entry.quantity ?? "—"}</td><td>{entry.reason ?? "—"}</td></tr>)}</tbody></table></div> : <p className="inset muted">Submit an order to see matching events.</p>}</section>
  </>;
}

type RiskReport = { exposure: number; cash_weight: number; sectors: Record<string, number>; volatility: number | null;
  historical_drawdown: number | null; stress: Record<string, number>; source?: string;
  correlations: { a: string; b: string; value: number }[];
  bootstrap: { p05: number; median: number; p95: number; sessions: number; paths: number } | null };
export function PortfolioRisk() {
  const query = useQuery({ queryKey: ["risk"], queryFn: () => api<RiskReport>("/portfolio/risk"), staleTime: 0 });
  const wallet = useQuery({ queryKey: ["paper"], queryFn: () => api<Wallet>("/paper") });
  const risk = query.data;
  return <><PageHeading title="Portfolio risk" subtitle="Inspect cash, sector exposure and how current paper holdings respond to hypothetical stress." />
    <Load pending={query.isPending || wallet.isPending} error={query.error ?? wallet.error} />
    {wallet.data && <section className="panel inset" style={{ marginBottom: 16 }}><h2>Paper holdings</h2>
      <p>Equity {inr(wallet.data.equity)} · Available cash {inr(wallet.data.available_cash)} · Unrealized P&L {inr(wallet.data.unrealized)}</p>
      {wallet.data.holdings.length ? <dl className="stats-list">{wallet.data.holdings.map(item => <div key={item.symbol}><dt>{item.symbol} × {item.shares}</dt><dd>{inr(item.value)}</dd></div>)}</dl> : <p className="muted">No paper holdings yet.</p>}
    </section>}
    {risk && <div className="dashboard-grid form-grid"><section className="panel inset"><h2>Exposure and dispersion</h2><dl className="stats-list">
      {[["Equity exposure", risk.exposure], ["Cash weight", risk.cash_weight], ["Annualized volatility", risk.volatility], ["Historical proxy drawdown", risk.historical_drawdown], ...Object.entries(risk.sectors)]
        .map(([label, value]) => <div key={String(label)}><dt>{label}</dt><dd>{pct(value as number | null)}</dd></div>)}</dl>
      {risk.correlations.length > 0 && <details><summary>Asset correlations</summary><dl className="stats-list">{risk.correlations.map(pair => <div key={`${pair.a}/${pair.b}`}><dt>{pair.a} / {pair.b}</dt><dd>{pair.value.toFixed(2)}</dd></div>)}</dl></details>}
    </section><section className="panel inset"><h2>Stress and resampling</h2>
      {risk.bootstrap ? <><p className="muted small">{risk.source}</p><dl className="stats-list">{Object.entries(risk.stress).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{pct(value)}</dd></div>)}
      {[["5th percentile", risk.bootstrap.p05], ["Median", risk.bootstrap.median], ["95th percentile", risk.bootstrap.p95]].map(([label, value]) => <div key={label}><dt>{risk.bootstrap?.sessions}-session {label}</dt><dd>{pct(value as number)}</dd></div>)}</dl></> : <p className="muted">Add a virtual holding to calculate exposure, stress and resampling estimates.</p>}</section></div>}
  </>;
}

type Optimized = { data: DataSource; holdout_start: string; seed: number; parameters: Record<string, number>; validation_score: number;
  nearby_stop_validation_score: number; trials: { params: Record<string, number>; score: number }[];
  holdout: { net_return: number | null; max_drawdown: number }; default_holdout: { net_return: number | null };
  double_fee_holdout: { net_return: number | null }; note: string; classification: string };
export function Optimizer({ symbol, setSymbol, mode }: { symbol: string; setSymbol: (value: string) => void; mode: string }) {
  const [strategy, setStrategy] = useState("breakout");
  const [trials, setTrials] = useState("8");
  const [result, setResult] = useState<Optimized>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(null); setResult(undefined);
    try { setResult(await api<Optimized>("/optimizations", "POST", { symbol, strategy, mode, trials: Number(trials) })); }
    catch (error) { setError(error as Error); } finally { setBusy(false); }
  }
  return <><PageHeading title="Strategy optimizer" subtitle="Search parameters on chronological development windows and review the final holdout once." />
    <form className="panel controls" onSubmit={submit}><SymbolSelect symbol={symbol} setSymbol={setSymbol} mode={mode} />
      <label>Strategy<select value={strategy} onChange={event => setStrategy(event.target.value)}><option value="breakout">Momentum breakout</option><option value="ema">EMA trend</option><option value="reversion">Mean reversion</option></select></label>
      <label>Search trials<input type="number" min="3" max="15" required value={trials} onChange={event => setTrials(event.target.value)} /></label><button className="button primary" disabled={busy}>{busy ? "Optimizing…" : "Run optimization"}</button>
    </form><Load pending={busy} error={error} />{result && <section className="panel inset"><span className="pill caution">{result.classification}</span><h2 className="top-gap">Chronological evaluation</h2><p className="muted">{result.data.source} · Holdout from {result.holdout_start} · Seed {result.seed}</p>
      <dl className="stats-list">{[["Selected lookback", result.parameters.lookback], ["Selected stop", `${result.parameters.stop_pct}%`], ["Selected target", `${result.parameters.target_pct}%`],
        ["Selected holdout net return", pct(result.holdout.net_return)], ["Default holdout net return", pct(result.default_holdout.net_return)], ["Doubled fees holdout return", pct(result.double_fee_holdout.net_return)], ["Selected holdout drawdown", pct(result.holdout.max_drawdown)], ["Validation score", result.validation_score.toFixed(4)], ["Nearby stop validation score", result.nearby_stop_validation_score.toFixed(4)]]
        .map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      <details><summary>Search trials</summary><div className="table-scroll"><table><thead><tr><th>Lookback</th><th>Stop</th><th>Target</th><th>Score</th></tr></thead><tbody>
        {result.trials.map((entry, index) => <tr key={index}><td>{entry.params.lookback}</td><td>{entry.params.stop_pct}%</td><td>{entry.params.target_pct}%</td><td>{entry.score.toFixed(4)}</td></tr>)}</tbody></table></div></details><p className="muted">{result.note}</p></section>}
  </>;
}

type MentorResponse = { answer: string; exercise: string; title: string; source: string; type: string };
export function Mentor() {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<MentorResponse>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  async function search(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(null); setAnswer(undefined);
    try { setAnswer(await api<MentorResponse>("/mentor", "POST", { question })); }
    catch (error) { setError(error as Error); } finally { setBusy(false); }
  }
  return <><PageHeading title="Trading mentor" subtitle="Find explanations and practice exercises from the QuantEngine curriculum." />
    <form className="panel inset stack" onSubmit={search}><label>Question<input minLength={3} maxLength={300} required placeholder="How does expected value work?" value={question} onChange={event => setQuestion(event.target.value)} /></label>
      <button className="button primary" disabled={busy}>{busy ? "Looking up…" : "Find explanation"}</button></form><Load error={error} />
    {answer && <article className="panel inset top-gap"><h2>{answer.title}</h2><p>{answer.answer}</p><div className="exercise"><strong>Practice exercise</strong><p>{answer.exercise}</p></div><p className="muted small">{answer.source} · {answer.type}</p></article>}</>;
}

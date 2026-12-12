"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Calculator, ChevronDown, FlaskConical, ShieldCheck } from "lucide-react";
import { api, inr, number, pct, type DataSource, type Stock } from "./api";
import { MarketChart, type Curve } from "./chart";
import { Load, PageHeading, SymbolSelect } from "./market";

type ResearchProps = { symbol: string; mode: string; setSymbol: (value: string) => void };
type Component = { outcome: string; probability: number; net_per_share: number; weighted_per_share: number };
type Audit = { formula: string; result: string | number | null; inputs: Record<string, number | string | Component[]> };

const auditLabels: Record<string, string> = {
  affordable: "Affordable shares", exposure: "Exposure-constrained shares", risk: "Risk-constrained shares",
  budget: "Risk budget", fixed_cost: "Fixed cost", loss_per_share: "Planned loss per share",
  per_share: "Round-trip cost per share", quantity: "Shares", net_win_per_share: "Net win per share",
  profit: "Potential net profit", loss: "Planned net loss",
};

function MetricAudit({ audit, display, version, rounding }: {
  audit: Audit; display: string; version: string; rounding: string;
}) {
  const components = audit.inputs.components;
  return <div className="audit-panel">
    <strong>{audit.formula}</strong>
    {Array.isArray(components) && components.length > 0 &&
      <div className="table-scroll top-gap"><table><thead><tr><th>Outcome</th><th>Probability</th><th>Net/share</th><th>Weighted/share</th></tr></thead>
        <tbody>{components.map(item => <tr key={item.outcome}><td>{item.outcome}</td><td>{pct(item.probability)}</td><td>{inr(item.net_per_share)}</td><td>{inr(item.weighted_per_share)}</td></tr>)}</tbody></table></div>}
    <dl className="stats-list">
      {Object.entries(audit.inputs).filter(([, value]) => !Array.isArray(value)).map(([key, value]) => <div key={key}>
        <dt>{auditLabels[key] ?? key}</dt><dd>{["affordable", "exposure", "risk", "quantity"].includes(key) ? String(value) : inr(Number(value))}</dd>
      </div>)}
      <div><dt>Calculated result</dt><dd>{display}</dd></div>
    </dl>
    <p className="small muted">Submitted trade assumptions · {version} · {rounding}</p>
  </div>;
}
type PlanResult = { quantity: number; affordable_quantity: number; gross_purchase: string; potential_profit: string;
  planned_loss: string; costs: string; expectancy: string | null; reward_to_risk: string | null;
  break_even_probability: string | null; remaining_cash: string; risk_budget: string; exposure: string | null;
  audit: Record<string, Audit>; calculation_version: string; rounding: string; assumption: string; probability_source: string | null };
type Rule = { id: string; name: string; entry: string; exit: string; stop_pct: number; target_pct: number; max_hold: number; regime: string; risk: string; limitations: string };
type Candidate = Rule & { holdout: Pick<Runs, "net_return" | "win_rate" | "max_drawdown" | "trade_count">; evidence_issues: string[] };
type Report = { invalidation?: string[]; candidate?: Candidate; holding_sessions?: number; practice_available?: boolean; outcome: string; market: Stock | null; plan: PlanResult; reasons: string[]; prediction: string };
const initialFields = {
  entry: "500", target: "530", stop: "485", capital: "100000", risk_pct: "1", exposure_pct: "100",
  per_share_cost: "2", fixed_cost: "0", adverse_stop_cost: "0",
};
const labels: Record<keyof typeof initialFields, string> = {
  entry: "Entry price (₹)", target: "Target price (₹)", stop: "Stop price (₹)", capital: "Virtual capital (₹)",
  risk_pct: "Risk budget (%)", exposure_pct: "Exposure cap (%)", per_share_cost: "Round-trip cost per share (₹)",
  fixed_cost: "Fixed round-trip cost (₹)", adverse_stop_cost: "Adverse stop execution per share (₹)",
};

export function Planner({ symbol, setSymbol, mode, pretrade = false, beginner = false }: ResearchProps & { pretrade?: boolean; beginner?: boolean }) {
  const [fields, setFields] = useState(initialFields);
  const [horizon, setHorizon] = useState(5);
  const [side, setSide] = useState("buy");
  const [hypothesis, setHypothesis] = useState(false);
  const [targetProb, setTargetProb] = useState("55");
  const [stopProb, setStopProb] = useState("45");
  const [expiryProb, setExpiryProb] = useState("0");
  const [expiryPrice, setExpiryPrice] = useState("500");
  const [result, setResult] = useState<PlanResult>();
  const [report, setReport] = useState<Report>();
  const [submitted, setSubmitted] = useState(initialFields);
  const [audit, setAudit] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [draft, setDraft] = useState<{ symbol: string; fields: typeof initialFields }>();
  useEffect(() => {
    if (pretrade) return;
    const saved = window.sessionStorage.getItem("qe_strategy_plan");
    if (!saved) return;
    window.sessionStorage.removeItem("qe_strategy_plan");
    try {
      const plan = JSON.parse(saved);
      queueMicrotask(() => { setFields(plan.fields); setDraft(plan); setHorizon(plan.horizon); });
    } catch { /* Malformed drafts do not affect the calculator. */ }
  }, [pretrade]);
  async function useClose() {
    setBusy(true); setError(null);
    try {
      const quote = await api<Stock>(`/stocks/${encodeURIComponent(symbol)}?mode=${mode}&limit=20`);
      const entry = quote.close;
      setFields(old => ({ ...old, entry: entry.toFixed(2), target: (entry * 1.06).toFixed(2), stop: (entry * 0.97).toFixed(2),
        per_share_cost: (entry * 0.002).toFixed(2) }));
    } catch (error) { setError(error as Error); } finally { setBusy(false); }
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(null); setResult(undefined); setReport(undefined); setAudit(null);
    const toRate = (value: string) => (Number(value) / 100).toFixed(8);
    const plan = { ...fields, holding_sessions: horizon, outcomes: hypothesis ? [
      { kind: "target", probability: toRate(targetProb) }, { kind: "stop", probability: toRate(stopProb) },
      ...(Number(expiryProb) > 0 ? [{ kind: "expiry", probability: toRate(expiryProb), expiry_price: expiryPrice }] : []),
    ] : [] };
    try {
      if (pretrade) {
        const snapshot = await api<Report>("/pretrade", "POST", { symbol, mode, side, plan });
        setReport(snapshot); setResult(snapshot.plan);
      } else setResult(await api<PlanResult>("/trade-plan", "POST", plan));
      setSubmitted(fields);
    } catch (error) { setError(error as Error); } finally { setBusy(false); }
  }
  const cards = result ? [
    ["quantity", "Risk-constrained shares", result.quantity.toLocaleString("en-IN")],
    ["potential_profit", "Potential net profit", inr(result.potential_profit)],
    ["planned_loss", "Planned net loss", inr(result.planned_loss)],
    ["costs", "Round-trip costs", inr(result.costs)],
    ["reward_to_risk", "Net reward to risk", result.reward_to_risk == null ? "—" : `${Number(result.reward_to_risk).toFixed(2)}×`],
    ["expectancy", "Hypothetical expectancy", inr(result.expectancy)],
  ] : [];
  const levels = [
    { name: "Target", value: submitted.target, color: "positive" },
    { name: "Entry", value: submitted.entry, color: "" },
    { name: "Stop", value: submitted.stop, color: "negative" },
  ];
  return <>
    <PageHeading title={pretrade ? "Analyze before trading" : "Trade plan builder"} subtitle={pretrade
      ? "Review the market context, execution assumptions and evidence for a hypothetical decision."
      : "Size a hypothetical long position and audit each calculation."} />
    {beginner && <section className="panel inset study-card top-gap"><h2>How to read your trade plan</h2>
      <dl className="beginner-glossary">
        <div><dt>Entry price</dt><dd>What you would pay per share in this example.</dd></div>
        <div><dt>Target</dt><dd>A price you would aim to reach before selling.</dd></div>
        <div><dt>Stop-loss</dt><dd>A planned exit level if the price moves against you. A gap can result in a worse fill.</dd></div>
        <div><dt>Virtual money and costs</dt><dd>The share count determines how much practice cash you would use. Fees reduce a gain and make a loss larger.</dd></div>
        <div><dt>When to avoid a trade</dt><dd>Consider skipping it when the evidence is weak, the price data is stale, or the planned loss exceeds your practice budget.</dd></div>
      </dl></section>}
    <div className="dashboard-grid form-grid">
      <form className="panel inset stack" onSubmit={submit}><h2>Trade assumptions{draft ? ` · ${draft.symbol}` : ""}</h2>
        {pretrade && <div className="form-fields"><SymbolSelect symbol={symbol} setSymbol={setSymbol} mode={mode} />
          <label>Decision<select value={side} onChange={event => setSide(event.target.value)}><option value="buy">Hypothetical buy</option><option value="exit">Review an existing long</option></select></label></div>}
        {pretrade && <button type="button" className="button secondary" onClick={useClose} disabled={busy}>Use latest research close</button>}
        <div className="form-fields">{(Object.keys(fields) as (keyof typeof fields)[]).map(key =>
          <label key={key}>{labels[key]}<input type="number" required min={["entry", "target", "stop", "risk_pct", "exposure_pct"].includes(key) ? "0.01" : "0"}
            max={["risk_pct", "exposure_pct"].includes(key) ? "100" : undefined} step="0.01" value={fields[key]} onChange={event => setFields(old => ({ ...old, [key]: event.target.value }))} /></label>)}
          <label>Holding horizon<select value={horizon} onChange={event => setHorizon(Number(event.target.value))}>{[1, 5, 20].map(value => <option key={value} value={value}>{value} sessions</option>)}</select></label>
        </div>
        <label className="checkbox"><input type="checkbox" checked={hypothesis} onChange={event => setHypothesis(event.target.checked)} /> Use my hypothetical probabilities</label>
        {hypothesis && <div className="form-fields">{[["Target probability (%)", targetProb, setTargetProb], ["Stop probability (%)", stopProb, setStopProb], ["Expiry probability (%)", expiryProb, setExpiryProb]].map(([label, value, setter]) => <label key={String(label)}>{String(label)}<input type="number" min="0" max="100" step=".01" required value={String(value)} onChange={event => (setter as (value: string) => void)(event.target.value)} /></label>)}
          {Number(expiryProb) > 0 && <label>Conditional expiry price (₹)<input type="number" min=".01" step=".01" required value={expiryPrice} onChange={event => setExpiryPrice(event.target.value)} /></label>}
        </div>}
        <button className="button primary" type="submit" disabled={busy}><Calculator size={17} />{busy ? "Calculating…" : pretrade ? "Analyze trade" : "Calculate trade plan"}</button><Load error={error} />
      </form>
      <div className="stack">
        {report && <section className="panel inset"><span className="pill caution">{report.outcome}</span><h2 className="top-gap">Evidence review</h2>
          {report.market && <p className="muted small">{report.market.name} · {inr(report.market.close)} · {String(report.market.technical.regime)} · {report.market.data.source} · {report.market.data.as_of}</p>}
          {beginner && <p className="muted">{report.outcome === "NO TRADE"
            ? "This research did not find enough evidence to support a trade. You can still review the arithmetic. A matching rule alone does not justify taking the trade."
            : "Review the data and the reasons below before deciding what to practice."}</p>}
          <ul className="reason-list">{report.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul><p className="eyebrow">{report.prediction}</p>
          {report.market && <dl className="stats-list">{[["RSI (14)", "rsi14"], ["ATR (14)", "atr14"], ["Relative volume", "relative_volume"], ["Annualized volatility", "volatility"]].map(([label,key]) => {
            const value = report.market?.technical[key]; return <div key={key}><dt>{label}</dt><dd>{typeof value === "number" ? key === "volatility" ? pct(value) : number(value) : "—"}</dd></div>;
          })}</dl>}
          {report.holding_sessions && <p>Planned holding period: {report.holding_sessions} sessions.</p>}
          {report.market && <>
            {report.market.fundamentals?.ratios.length ? <dl className="stats-list">
              {report.market.fundamentals.ratios.map(ratio => <div key={ratio.name}><dt>{ratio.name} · company / sector</dt><dd>{ratio.company} / {ratio.sector}</dd></div>)}
              <div><dt>Fundamentals source</dt><dd>{report.market.fundamentals.source}</dd></div>
            </dl> : <p className="muted small">Fundamental ratios are unavailable for this report.</p>}
            {report.market.news?.slice(0, 3).map(item => <p key={item.url}><a className="text-link" href={item.url} target="_blank" rel="noreferrer">{item.title}</a></p>)}
            <p className="muted small">No independently validated news sentiment score is available.</p>
          </>}
          {report.candidate ? <div className="exercise"><h3>Candidate rule · {report.candidate.name}</h3>
            <p>{beginner ? "The rule matched because " : ""}{report.candidate.entry}. {report.candidate.exit}</p><p>{report.candidate.regime} · {report.candidate.risk} research risk</p>
            <p>Holdout net return {pct(report.candidate.holdout.net_return)} · Drawdown {pct(report.candidate.holdout.max_drawdown)} · Win rate {pct(report.candidate.holdout.win_rate)} · {report.candidate.holdout.trade_count} trades</p>
            <ul className="reason-list">{report.candidate.evidence_issues.map(issue => <li key={issue}>{issue}</li>)}</ul>
          </div> : <p className="muted">No candidate rule matched the latest completed session.</p>}
          {report.invalidation?.length ? <details><summary>Conditions that invalidate the hypothesis</summary><ul className="reason-list">{report.invalidation.map(reason => <li key={reason}>{reason}</li>)}</ul></details> : null}
          {report.practice_available && report.market && <Link className="button secondary top-gap" href="/terminal/planner"
            onClick={() => window.sessionStorage.setItem("qe_strategy_plan", JSON.stringify({ symbol: report.market?.symbol, fields: submitted, horizon: report.holding_sessions }))}>Practice this strategy</Link>}
          </section>}
        {result ? <section className="panel inset"><h2>Calculated position</h2><p className="muted small">Select a metric to inspect its formula and inputs.</p>
          <div className="result-grid">{cards.map(([key, label, value]) => <button key={key} aria-expanded={audit === key} onClick={() => setAudit(previous => previous === key ? null : key)}><span>{label} <ChevronDown size={13} /></span><strong>{value}</strong></button>)}</div>
          {audit && <MetricAudit audit={result.audit[audit]} display={cards.find(card => card[0] === audit)?.[2] ?? "—"} version={result.calculation_version} rounding={result.rounding} />}
          <dl className="stats-list">
            <div><dt>Risk budget</dt><dd>{inr(result.risk_budget)}</dd></div><div><dt>Gross purchase</dt><dd>{inr(result.gross_purchase)}</dd></div>
            <div><dt>Maximum affordable shares</dt><dd>{result.affordable_quantity}</dd></div><div><dt>Capital exposure</dt><dd>{pct(result.exposure)}</dd></div>
            <div><dt>Remaining after cost reserve</dt><dd>{inr(result.remaining_cash)}</dd></div><div><dt>Two-outcome break-even rate</dt><dd>{pct(result.break_even_probability)}</dd></div></dl>
          <p className="small muted">{result.probability_source ?? "Expectancy is unavailable without a complete outcome distribution."}</p>
          {beginner && <p>If you bought {result.quantity} shares in this example, the purchase would cost {inr(result.gross_purchase)} before fees. The estimated round-trip cost is {inr(result.costs)}. The estimated result at the target is {inr(result.potential_profit)}, and the planned loss at the stop is {inr(result.planned_loss)}.</p>}
          <p className="small muted">{result.assumption}</p>
          {draft && result.quantity > 0 && result.quantity <= 10000 && <Link className="button secondary" href="/terminal/paper"
            onClick={() => window.sessionStorage.setItem("qe_paper_practice", JSON.stringify({ symbol: draft.symbol, shares: result.quantity, ...submitted }))}>Review simulated order</Link>}
        </section> : <section className="panel inset next-step"><ShieldCheck size={24} /><h2>Review planned downside</h2>
          <p>Enter your own assumptions to see how expenses and adverse execution affect position sizing. The starting values are an educational example.</p></section>}
        {result && <section className="panel inset levels"><h2>Hypothetical price levels</h2>{levels.map(level => <div key={level.name}><span>{level.name}</span><i className={level.color} /><strong>{inr(level.value)}</strong></div>)}</section>}
      </div>
    </div>
  </>;
}

type Runs = { by_regime: Record<string, { trades: number; net_pnl: number; expectancy: number }>; rule: Rule; name: string; strategy: string; trade_count: number; net_return: number | null; max_drawdown: number;
  expectancy: number | null; cagr: number | null; sortino: number | null; benchmark_return: number | null; sharpe: number | null; win_rate: number | null;
  profit_factor: number | null; equity: Curve["points"]; trades: { entry: string; entry_date: string; exit_date: string; pnl: string; shares: number; reason: string }[] };
type Exhibition = { data: DataSource; outcome: string; assumptions: string[];
  reports: { development: Runs; holdout: Runs; evidence_issues: string[]; double_fee_expectancy: number | null; parameter_sensitivity: { stop_pct: number; net_return: number | null; expectancy: number | null } }[] };


type StrategyConfig = { fee_bps: number; execution_bps: number; capital: string; lookback: number; stop_pct: number; target_pct: number; max_hold: number };
type SavedPreset = { id: string; name: string; symbol: string; mode: string; strategies: string[]; config: StrategyConfig };

export function StrategyLab({ symbol, setSymbol, mode, setMode, beginner = false }: ResearchProps & { setMode: (mode: string) => void; beginner?: boolean }) {
  const catalogue = useQuery({ queryKey: ["strategies"], queryFn: () => api<Record<string, Rule>>("/strategies") });
  const client = useQueryClient();
  const presets = useQuery({ queryKey: ["saved-strategies"], queryFn: () => api<SavedPreset[]>("/saved-strategies") });
  const [presetName, setPresetName] = useState("");
  const [presetBusy, setPresetBusy] = useState(false);
  const [presetMessage, setPresetMessage] = useState("");
  const [presetError, setPresetError] = useState<Error | null>(null);
  const [picked, setPicked] = useState(["breakout", "ema", "reversion"]);
  const [fee, setFee] = useState("10");
  const [impact, setImpact] = useState("5");
  const [capital, setCapital] = useState("100000");
  const [lookback, setLookback] = useState("20");
  const [stop, setStop] = useState("3");
  const [target, setTarget] = useState("6");
  const [holding, setHolding] = useState("12");
  const [selection, setSelection] = useState<"holdout" | "development">("holdout");
  const [result, setResult] = useState<Exhibition>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  function parameters() {
    return { symbol, mode, strategies: picked, config: { fee_bps: Number(fee), execution_bps: Number(impact),
      capital, lookback: Number(lookback), stop_pct: Number(stop), target_pct: Number(target), max_hold: Number(holding) } };
  }
  async function run(event: FormEvent) {
    event.preventDefault(); setError(null); setBusy(true); setResult(undefined);
    try { setResult(await api<Exhibition>("/backtests", "POST", parameters())); }
    catch (error) { setError(error as Error); } finally { setBusy(false); }
  }
  async function changePreset(id?: string) {
    setPresetBusy(true); setPresetMessage(""); setPresetError(null);
    try {
      if (id) await api(`/saved-strategies/${id}`, "DELETE");
      else {
        await api("/saved-strategies", "POST", { ...parameters(), name: presetName.trim() });
        setPresetName(""); setPresetMessage("Strategy saved.");
      }
      await client.invalidateQueries({ queryKey: ["saved-strategies"] });
    } catch (failure) { setPresetError(failure as Error); }
    finally { setPresetBusy(false); }
  }
  function loadPreset(item: SavedPreset) {
    setSymbol(item.symbol); setMode(item.mode); setPicked(item.strategies);
    setCapital(item.config.capital); setFee(String(item.config.fee_bps)); setImpact(String(item.config.execution_bps));
    setLookback(String(item.config.lookback)); setStop(String(item.config.stop_pct)); setTarget(String(item.config.target_pct));
    setHolding(String(item.config.max_hold)); setResult(undefined); setPresetMessage(`Loaded ${item.name}.`);
  }
  return <><PageHeading title="Strategy lab" subtitle="Compare strategy rules under identical costs and execution assumptions." />
    {beginner && <section className="panel inset study-card top-gap"><h2>What a backtest can tell you</h2><p className="muted">A backtest applies a rule to past prices. The holdout is a later period used to check how that rule performed after fees. A good result in one period can still fail later.</p><Link className="text-link" href="/terminal/academy?lesson=strategies">Review the strategy lesson</Link></section>}
    <form className="panel inset stack" onSubmit={run}><div className="form-fields auto"><SymbolSelect symbol={symbol} setSymbol={setSymbol} mode={mode} />
      <label>Capital (₹)<input type="number" min="1" max="100000000" required value={capital} onChange={event => setCapital(event.target.value)} /></label>
      <label>Fee per fill (bps)<input type="number" min="0" max="1000" required value={fee} onChange={event => setFee(event.target.value)} /></label>
      <label>Impact per fill (bps)<input type="number" min="0" max="1000" required value={impact} onChange={event => setImpact(event.target.value)} /></label>
      <label>Lookback sessions<input type="number" min="10" max="60" required value={lookback} onChange={event => setLookback(event.target.value)} /></label>
      <label>Stop (%)<input type="number" min="1" max="20" required value={stop} onChange={event => setStop(event.target.value)} /></label>
      <label>Target (%)<input type="number" min="1" max="50" required value={target} onChange={event => setTarget(event.target.value)} /></label>
      <label>Max holding sessions<input type="number" min="1" max="60" required value={holding} onChange={event => setHolding(event.target.value)} /></label>
    </div><Load pending={catalogue.isPending} error={catalogue.error} /><div className="choice-row">{Object.entries(catalogue.data ?? {}).map(([id, rule]) => <label className="checkbox choice" key={id}><input type="checkbox" checked={picked.includes(id)} onChange={event => setPicked(old => event.target.checked ? [...old, id] : old.filter(value => value !== id))} />{rule.name}</label>)}</div>
    <div><button type="submit" disabled={busy || !picked.length} className="button primary"><FlaskConical size={17} />{busy ? "Running…" : "Run backtests"}</button></div><Load pending={busy} error={error} /></form>
    <section className="panel inset stack top-gap"><h2>Saved strategies</h2>
      <div className="choice-row"><label>Strategy name<input value={presetName} maxLength={80} onChange={event => setPresetName(event.target.value)} /></label>
        <button className="button secondary" type="button" disabled={presetBusy || !picked.length || !presetName.trim()} onClick={() => void changePreset()}>Save strategy</button></div>
      <Load pending={presets.isPending} error={presetError ?? presets.error} />
      {presetMessage && <p role="status" className="positive">{presetMessage}</p>}
      {!!presets.data?.length && <ul className="stack">{presets.data.map(item => <li className="row" key={item.id}>
        <button className="text-link" type="button" onClick={() => loadPreset(item)}>Load {item.name}</button>
        <button className="button quiet" type="button" aria-label={`Remove ${item.name}`} disabled={presetBusy} onClick={() => void changePreset(item.id)}>Remove</button>
      </li>)}</ul>}
    </section>
    {result && <div className="stack top-gap"><section className="panel"><div className="block-heading"><div><h2>Equity curves</h2><p>{result.data.source}</p></div><div className="segments"><button className={selection === "holdout" ? "selected" : ""} onClick={() => setSelection("holdout")}>Holdout</button><button className={selection === "development" ? "selected" : ""} onClick={() => setSelection("development")}>Development</button></div></div>
      <MarketChart label="Strategy equity curves" curves={result.reports.map(item => ({ name: item[selection].name, points: item[selection].equity }))} />
      <div className="table-scroll"><table><thead><tr>{["Strategy", "Trades", "Net return", "Buy & hold", "Max drawdown", "CAGR", "Sharpe", "Sortino", "Win rate", "Profit factor", "Net P&L per trade"].map(heading => <th key={heading}>{heading}</th>)}</tr></thead><tbody>
        {result.reports.map(({ [selection]: run }) => <tr key={run.strategy}><td>{run.name}</td><td>{run.trade_count}</td><td>{pct(run.net_return)}</td><td>{pct(run.benchmark_return)}</td><td>{pct(run.max_drawdown)}</td><td>{pct(run.cagr)}</td><td>{number(run.sharpe)}</td><td>{number(run.sortino)}</td><td>{pct(run.win_rate)}</td><td>{number(run.profit_factor)}</td><td>{inr(run.expectancy)}</td></tr>)}
      </tbody></table></div></section><section className="panel inset"><h2>Strategy verification</h2><span className="pill caution top-gap">{result.outcome}</span>
      {result.reports.map(item => <details key={item.holdout.strategy}><summary>{item.holdout.name}</summary>
      <p>{item.holdout.rule.entry}. {item.holdout.rule.exit}</p>
      <p className="muted">{item.holdout.rule.regime} · {item.holdout.rule.risk} risk · {item.holdout.rule.max_hold} sessions max · Stop {item.holdout.rule.stop_pct}% · Target {item.holdout.rule.target_pct}%</p>
      <p className="muted">{item.holdout.rule.limitations}</p>
      {item[selection].trades.at(-1) && <p>Last simulated entry was {inr(item[selection].trades.at(-1)?.entry)}.</p>}<ul className="reason-list">{item.evidence_issues.map(issue => <li key={issue}>{issue}</li>)}</ul><p className="muted">Expectancy at double fees {inr(item.double_fee_expectancy)} · At a {item.parameter_sensitivity.stop_pct}% stop {inr(item.parameter_sensitivity.expectancy)}</p>
      <dl className="stats-list">{Object.entries(item[selection].by_regime).map(([regime, values]) => <div key={regime}><dt>{regime}</dt><dd>{values.trades} trades · {inr(values.net_pnl)} net P&amp;L</dd></div>)}</dl>
        <div className="table-scroll"><table><thead><tr>{["Entry date","Exit date","Shares","P&L","Exit reason"].map(text => <th key={text}>{text}</th>)}</tr></thead><tbody>{item[selection].trades.slice(-15).reverse().map(trade => <tr key={trade.entry_date}><td>{trade.entry_date}</td><td>{trade.exit_date}</td><td>{trade.shares}</td><td>{inr(trade.pnl)}</td><td>{trade.reason}</td></tr>)}</tbody></table></div></details>)}
      <ul className="reason-list">{result.assumptions.map(value => <li key={value}>{value}</li>)}</ul></section></div>}
  </>;
}

type PredictionResult = { status: string; reason: string; version: string; data: DataSource; threshold_return: number; horizon: number;
  validation: { direction?: { accuracy: number; balanced_accuracy: number; confusion_matrix: number[][];
      per_class: Record<string, { precision: number | null; recall: number | null; f1: number | null; support: number }> };
    baseline_accuracy?: number; holdout_end?: string; market_regimes?: Record<string, { samples: number; accuracy: number; log_loss: number }>;
    drift?: { threshold: number; flagged: string[] };
    permutation_importance?: Record<string, number>; holdout_policy?: { trades: number; net_return: number | null; cost_bps_per_side: number };
    samples: number; log_loss: number; baseline_log_loss: number; brier: number; baseline_brier: number;
    holdout_start: string; mean_holdout_confidence?: number; passes_holdout_screen: boolean; walk_forward_log_loss: number[]; reliability: { class: string; count: number; confidence: number; frequency: number }[] } | null };
export function Prediction({ symbol, setSymbol, mode, beginner = false }: ResearchProps & { beginner?: boolean }) {
  const [horizon, setHorizon] = useState(5);
  const [algorithm, setAlgorithm] = useState("logistic");
  const history = useQuery({ queryKey: ["prediction-history", symbol, mode],
    queryFn: () => api<PredictionResult[]>(`/prediction-history/${encodeURIComponent(symbol)}?mode=${mode}`) });
  const [result, setResult] = useState<PredictionResult>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [forwardNote, setForwardNote] = useState("");
  const forward = useQuery({ queryKey: ["forward-evaluation", symbol], enabled: mode !== "synthetic",
    queryFn: () => api<{ id: string; source: string; as_of: string; horizon: number; algorithm: string;
      outcome: { actual: string; brier: number; log_loss: number; correct: boolean } | null }[]>(`/forward-evaluation/${encodeURIComponent(symbol)}`) });
  async function updateForward(action: "record" | "resolve") {
    setError(null); setBusy(true); setForwardNote("");
    try {
      if (action === "record") {
        await api("/forward-evaluation/record", "POST", { symbol, mode, horizon, algorithm });
        setForwardNote("Private forward evaluation recorded.");
      } else {
        const result = await api<{ resolved: number }>(`/forward-evaluation/${encodeURIComponent(symbol)}/resolve?mode=${mode}`, "POST");
        setForwardNote(`${result.resolved} forward evaluations resolved.`);
      }
      await forward.refetch();
    } catch (failure) { setError(failure as Error); } finally { setBusy(false); }
  }
  async function run(event: FormEvent) {
    event.preventDefault(); setError(null); setResult(undefined); setBusy(true);
    try { setResult(await api<PredictionResult>(`/predictions/${encodeURIComponent(symbol)}?mode=${mode}&horizon=${horizon}&algorithm=${algorithm}`)); await history.refetch(); }
    catch (error) { setError(error as Error); } finally { setBusy(false); }
  }
  return <><PageHeading title="Model evaluation" subtitle="Inspect how a calibrated baseline performed on later observations." />
    {beginner && <section className="panel inset study-card top-gap"><h2>How to read a prediction result</h2>
      <p className="muted">The models try to tell apart rising, falling and mostly unchanged prices. They are checked on later periods they did not train on. If the evidence is too weak, the app does not show a forecast.</p>
      <p className="muted">Log loss and Brier score measure how well the model’s earlier probabilities matched what happened. Lower is better when comparing the same period and horizon.</p></section>}
    <form className="panel controls" onSubmit={run}><SymbolSelect symbol={symbol} setSymbol={setSymbol} mode={mode} /><label>Horizon<select value={horizon} onChange={event => setHorizon(Number(event.target.value))}>{[1, 5, 20].map(value => <option key={value} value={value}>{value} sessions</option>)}</select></label>
      <label>Model<select aria-label="Prediction model" value={algorithm} onChange={event => setAlgorithm(event.target.value)}><option value="logistic">Logistic regression</option><option value="xgboost">XGBoost</option><option value="lightgbm">LightGBM</option></select></label>
      <button className="button primary" disabled={busy}>{busy ? "Evaluating…" : "Evaluate model"}</button></form><Load pending={busy} error={error} />
    {result && <section className="panel inset top-gap"><span className="pill caution">{result.status}</span><h2 className="top-gap">{result.version}</h2><p>{result.reason}</p><p className="muted">{result.data.source} · {result.data.as_of} · {result.horizon} sessions · Sideways threshold ±{pct(result.threshold_return)}</p>
      {result.validation && <><dl className="stats-list"><div><dt>Historical holdout screen</dt><dd>{result.validation.passes_holdout_screen ? "Passed" : "Insufficient"}</dd></div><div><dt>Holdout start / observations</dt><dd>{result.validation.holdout_start} / {result.validation.samples}</dd></div><div><dt>Log loss / baseline</dt><dd>{number(result.validation.log_loss)} / {number(result.validation.baseline_log_loss)}</dd></div><div><dt>Multiclass Brier score / baseline</dt><dd>{number(result.validation.brier)} / {number(result.validation.baseline_brier)}</dd></div><div><dt>Walk-forward log loss</dt><dd>{result.validation.walk_forward_log_loss.map(number).join(" / ") || "—"}</dd></div></dl>
        {result.validation.direction && <details open={!beginner}><summary>Directional accuracy and confusion matrix</summary>
          <p className="muted small">Holdout {result.validation.holdout_start} to {result.validation.holdout_end}. Rows are observed classes and columns are predicted classes.</p>
          <dl className="stats-list"><div><dt>Directional accuracy / prevalence baseline</dt><dd>{pct(result.validation.direction.accuracy)} / {pct(result.validation.baseline_accuracy)}</dd></div>
          <div><dt>Balanced accuracy</dt><dd>{pct(result.validation.direction.balanced_accuracy)}</dd></div>
          <div><dt>Mean held-out confidence</dt><dd>{pct(result.validation.mean_holdout_confidence)}</dd></div>
          {result.validation.holdout_policy && <div><dt>Illustrative holdout policy after {result.validation.holdout_policy.cost_bps_per_side} bps per side</dt><dd>{pct(result.validation.holdout_policy.net_return)} · {result.validation.holdout_policy.trades} trades</dd></div>}</dl>
          <div className="table-scroll"><table><thead><tr><th>Observed</th><th>Bearish</th><th>Sideways</th><th>Bullish</th><th>Precision</th><th>Recall</th><th>F1</th></tr></thead>
          <tbody>{Object.entries(result.validation.direction.per_class).map(([label, metric]) => {
            const matrixIndex = ["bearish", "sideways", "bullish"].indexOf(label);
            return <tr key={label}><td>{label}</td>{result.validation!.direction!.confusion_matrix[matrixIndex].map((cell, column) => <td key={column}>{cell}</td>)}
              <td>{pct(metric.precision)}</td><td>{pct(metric.recall)}</td><td>{pct(metric.f1)}</td></tr>; })}</tbody></table></div>
        </details>}
        {result.validation.market_regimes && <details><summary>Performance by market regime</summary><dl className="stats-list">
          {Object.entries(result.validation.market_regimes).map(([regime, values]) => <div key={regime}><dt>{regime} · {values.samples} samples</dt><dd>{pct(values.accuracy)} accuracy · {number(values.log_loss)} log loss</dd></div>)}
        </dl></details>}
        {result.validation.drift && <details><summary>Feature drift and importance</summary><p className="muted small">{result.validation.drift.flagged.join(", ") || "No observed index exceeded the drift threshold."}</p>
          <dl className="stats-list">{Object.entries(result.validation.permutation_importance ?? {}).sort((a,b) => b[1] - a[1]).map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{number(value)} change in held-out log loss</dd></div>)}</dl></details>}
        <details><summary>Calibration bins</summary>
          <p className="muted small">Confidence is a model probability recalibrated on a separate chronological sample. Mean held-out confidence averages the top class probability for each held-out observation. The table compares each probability band with how often that outcome occurred. Synthetic results are practice evidence only.</p>
          <div className="table-scroll"><table><thead><tr><th>Class</th><th>Count</th><th>Mean probability</th><th>Observed frequency</th></tr></thead><tbody>{result.validation.reliability.map((bin, index) => <tr key={index}><td>{bin.class}</td><td>{bin.count}</td><td>{pct(bin.confidence)}</td><td>{pct(bin.frequency)}</td></tr>)}</tbody></table></div></details></>}
    </section>}
    {mode !== "synthetic" && <section className="panel inset top-gap"><h2>Private forward evaluation</h2>
      <p className="muted">Recording requires fresh authorized data, a passing historical screen and no flagged feature drift. Outcomes are scored after the horizon closes.</p>
      <div className="choice-row"><button className="button secondary" disabled={busy} onClick={() => void updateForward("record")}>Record forward evaluation</button>
        <button className="button secondary" disabled={busy} onClick={() => void updateForward("resolve")}>Resolve matured outcomes</button></div>
      {forwardNote && <p role="status">{forwardNote}</p>}
      <dl className="stats-list">{forward.data?.filter(item => item.source === mode).map(item => <div key={item.id}><dt>{item.as_of} · {item.algorithm} · {item.horizon} sessions</dt>
        <dd>{item.outcome ? `${item.outcome.actual} · Brier ${number(item.outcome.brier)}` : "Awaiting outcome"}</dd></div>)}</dl></section>}
    {history.data?.length ? <section className="panel inset top-gap"><h2>Saved evaluations</h2><dl className="stats-list">
      {history.data.map((item, index) => <div key={index}><dt>{item.version} · {item.horizon} sessions · {item.data.as_of}</dt>
        <dd>Log loss {number(item.validation?.log_loss)} · Brier {number(item.validation?.brier)}</dd></div>)}</dl></section> : null}
  </>;
}

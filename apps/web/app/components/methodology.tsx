"use client";

import Link from "next/link";
import { useState, type FormEvent, type ReactNode } from "react";

import { api, inr, pct } from "./api";
import { Brand } from "./brand";
import { Load } from "./market";

const topics = [
  ["Market data and validation", "Synthetic series are for demonstration. Private CSV imports use the source you supply. Upstox requires a configured owner and token.",
    "Daily bars must be ordered and unique. We validate OHLC bounds, nonnegative volume and completed session dates. Weekday gaps include exchange holidays unless a separate calendar confirms them. Historical returns use the supplied adjustment basis. Review corporate actions and large discontinuities."],
  ["Technical and fundamental analysis", "Moving averages describe trend. RSI and MACD describe momentum. ATR and volatility describe movement and dispersion.",
    "SMA weights the trailing observations equally. EMA starts with a simple mean. RSI, ATR and ADX use Wilder smoothing. Volume ratios compare a completed session with its preceding 20 sessions. Rolling daily VWAP is a proxy. Fundamental ratios and headlines are shown as optional source evidence and are excluded from training without point-in-time history."],
  ["Targets and model training", "A model estimates whether the close will be up, down or within a preset range after 1, 5 or 20 sessions.",
    "The sideways band is ±0.004 × square-root of the horizon. Logistic regression, XGBoost and LightGBM use causal price and volume features. Aligned benchmark and sector features are used when available. Logistic preprocessing is fit on the fit partition only. A separate chronological segment calibrates model scores into probabilities."],
  ["Walk-forward and independent evaluation", "The app trains on older observations and evaluates on newer ones. If the evidence is insufficient, it withholds probabilities.",
    "Two walk-forward folds and a final temporal holdout purge overlapping labels and leave a one-session embargo. The prevalence baseline is fit from training labels. Compare log loss, multiclass Brier score, confusion matrix and class metrics. Drift uses population stability index with training-derived bins. Holdout feature permutation shows sensitivity without fitting a new model."],
  ["Strategy selection and backtesting", "Strategies must show credible results after costs on data they did not use to fit their rules.",
    "Orders signal at a completed close and enter at the next open. A previous-session volume cap avoids using future opening liquidity. An ambiguous bar touching both exits resolves to the stop. Development and holdout results, transaction cost sensitivity and rejected findings remain visible. Survivorship and adjustment limitations remain when the universe or feed lacks historical metadata."],
  ["Position sizing and transaction costs", "Size depends on how much you are willing to lose, the planned stop, and available cash.",
    "Quantity is the minimum of the affordable, exposure-constrained and risk-constrained share counts, floored to whole shares. Variable costs are per share and fixed costs are deducted once. Expected value weights target, stop and expiry net P&L by their supplied probabilities. Gaps can increase the realized loss."],
  ["Forward evaluation and limits", "Qualifying history can be recorded privately before the next session. Results are resolved only after the horizon completes.",
    "The forward log rejects stale data, flagged discontinuities, retrospective screen failure and flagged drift. A recorded distribution is private and is compared with observed outcomes once the horizon matures. Prospective approval, prediction intervals, and point-in-time fundamental and sentiment features remain unavailable."],
];

type Result = { quantity: number; potential_profit: string; planned_loss: string; expectancy: string | null; break_even_probability: string | null };
export function Methodology({ signedIn, children }: { signedIn: boolean; children?: ReactNode }) {
  const [advanced, setAdvanced] = useState(false);
  const [risk, setRisk] = useState("1");
  const [result, setResult] = useState<Result>();
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  async function calculate(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(null);
    try {
      setResult(await api<Result>("/trade-plan", "POST", { entry: "500", target: "530", stop: "485", capital: "100000",
        risk_pct: risk, per_share_cost: "2", outcomes: [{ kind: "target", probability: "0.55" }, { kind: "stop", probability: "0.45" }] }));
    } catch (failure) { setError(failure as Error); }
    finally { setBusy(false); }
  }
  return <main><header className="public-header"><div className="public-nav"><Brand /><Link className="button secondary" href="/">Return home</Link></div></header>
    <article className="public-article panel"><div className="row"><h1>Research methodology</h1>
      <div className="segments"><button className={!advanced ? "selected" : ""} onClick={() => setAdvanced(false)}>Beginner</button>
        <button className={advanced ? "selected" : ""} onClick={() => setAdvanced(true)}>Advanced</button></div></div>
    {children}
    {topics.map(([heading, basic, detail]) => <details key={heading}><summary>{heading}</summary><p>{basic}</p>{advanced && <p>{detail}</p>}</details>)}
    <section className="panel inset top-gap"><h2>Worked example</h2><p>Hypothetical entry ₹500, target ₹530, stop ₹485 and ₹2 round-trip cost per share. The example assigns 55% to the target and 45% to the stop.</p>
      {signedIn ? <form className="controls" onSubmit={calculate}><label>Planned risk budget (%)<input type="number" min=".01" max="100" step=".01" required value={risk} onChange={event => setRisk(event.target.value)} /></label>
        <button className="button primary" disabled={busy}>Calculate example</button></form> : <Link className="text-link" href="/login?next=%2Fmethodology">Sign in to calculate</Link>}
      <Load error={error} />{result && <dl className="stats-list"><div><dt>Shares</dt><dd>{result.quantity}</dd></div>
        <div><dt>Potential net profit</dt><dd>{inr(result.potential_profit)}</dd></div><div><dt>Planned net loss</dt><dd>{inr(result.planned_loss)}</dd></div>
        <div><dt>Hypothetical expectancy</dt><dd>{inr(result.expectancy)}</dd></div><div><dt>Breakeven probability</dt><dd>{pct(result.break_even_probability)}</dd></div></dl>}
      <details><summary>View the calculation</summary><p>At 1%, the ₹100,000 starting balance sets a ₹1,000 risk allowance. A losing share costs ₹17 and a winning share nets ₹28. Floor ₹1,000 ÷ ₹17 to 58 shares. The expectancy is 58 × (0.55 × ₹28 − 0.45 × ₹17).</p></details></section>
    </article></main>;
}

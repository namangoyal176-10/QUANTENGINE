import Link from "next/link";
import { cookies } from "next/headers";
import { backendHeaders, backendSettings } from "./backend";

type MeasuredRow = {
  model: "logistic" | "xgboost" | "lightgbm";
  sessions: number;
  samples: number;
  correct: number;
  baseline_correct: number;
  retained: number;
  retained_correct: number;
  log_loss: number;
  baseline_log_loss: number;
  brier: number;
  baseline_brier: number;
};

type PredictionAudit = {
  audited_on: string;
  first_signal: string;
  observed_through: string;
  stocks: number;
  sectors: number;
  confidence_threshold: number;
  rows: MeasuredRow[];
};

const models = { logistic: "Logistic regression", xgboost: "XGBoost", lightgbm: "LightGBM" };
const percent = new Intl.NumberFormat("en-IN", { style: "percent", maximumFractionDigits: 2, minimumFractionDigits: 2 });

async function readAudit(): Promise<PredictionAudit | null> {
  const cookie = (await cookies()).get("qe_session")?.value;
  if (!cookie || !/^[A-Za-z0-9_-]{43}$/.test(cookie)) return null;
  try {
    const { origin, secret } = backendSettings();
    const response = await fetch(`${origin}/prediction-audit`, {
      headers: backendHeaders(new Headers({ Cookie: `qe_session=${cookie}` }), secret),
      cache: "no-store", redirect: "error", signal: AbortSignal.timeout(5000),
    });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}

export async function PredictionAccuracy() {
  const audit = await readAudit();
  if (!audit) return null;

  const totals = audit.rows.reduce((sum, row) => ({
    samples: sum.samples + row.samples, correct: sum.correct + row.correct, baseline: sum.baseline + row.baseline_correct,
  }), { samples: 0, correct: 0, baseline: 0 });

  return <section className="panel inset top-gap" aria-labelledby="measured-accuracy">
    <h2 id="measured-accuracy">Measured prediction accuracy</h2>
    <p><Link className="text-link" href="/model-research">Advanced model research</Link></p>
    <p>{audit.stocks} NSE stocks across {audit.sectors} sectors. Walk-forward forecasts start {audit.first_signal}.
      Outcomes observed through {audit.observed_through}. Evaluated {audit.audited_on}.</p>
    <p><strong>{percent.format(totals.correct / totals.samples)} overall accuracy</strong>
      {" vs "}{percent.format(totals.baseline / totals.samples)} for the training-prevalence baseline. Pooled across models and horizons.</p>
    <div className="table-scroll" role="region" aria-label="Walk-forward accuracy results" tabIndex={0}>
      <table>
        <caption>Upstox daily history. Counts include every out-of-sample class decision.</caption>
        <thead><tr><th scope="col">Model</th><th scope="col">Sessions</th><th scope="col">Accuracy</th>
          <th scope="col">Correct / total</th><th scope="col">Baseline</th>
          <th scope="col">Withheld</th><th scope="col">Above threshold accuracy</th><th scope="col">Probability quality</th></tr></thead>
        <tbody>{audit.rows.map(row => <tr key={`${row.model}-${row.sessions}`}>
          <th scope="row">{models[row.model]}</th><td>{row.sessions}</td><td>{percent.format(row.correct / row.samples)}</td>
          <td>{row.correct.toLocaleString("en-IN")} / {row.samples.toLocaleString("en-IN")}</td>
          <td>{percent.format(row.baseline_correct / row.samples)}</td>
          <td>{percent.format((row.samples - row.retained) / row.samples)}</td>
          <td>{row.retained ? percent.format(row.retained_correct / row.retained) : "No forecasts"}</td>
          <td>{row.log_loss < row.baseline_log_loss && row.brier < row.baseline_brier ? "Beat baseline" : "Did not beat both baseline scores"}</td>
        </tr>)}</tbody>
      </table>
    </div>
    <p>Withheld means top-class confidence below {percent.format(audit.confidence_threshold)} in this audit. The baseline uses the most common training outcome.
      These retrospective measurements do not authorize publishing forecasts or executing trades. Intraday forecasts are unavailable.</p>
  </section>;
}

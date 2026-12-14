import { cookies } from "next/headers";
import Link from "next/link";
import { backendHeaders, backendSettings } from "./backend";
import { Brand } from "./brand";
import { ProspectiveResearch, type Prospective } from "./prospective-research";

type Row = {
  model: string; horizon: number; accuracy: number; baseline: number; n: number;
  correct: number; coverage: number; retained: number | null; net: number; approved: boolean;
};
type Snapshot = {
  date: string; holdout: string[]; eligible: number; broad: number; observations: number;
  previous: number; target: number; rows: Row[]; rejected: string[]; limits: string[];
  selected: Row[]; importance: { feature: string; weight: number }[];
  thresholds: { horizon: number; threshold: number; n: number; correct: number; accuracy: number | null; coverage: number }[];
};

const percentages = new Intl.NumberFormat("en-IN", { style: "percent", minimumFractionDigits: 2 });
const pct = (value: number | null) => value === null ? "—" : percentages.format(value);

async function privateAudit<T>(path: string): Promise<T | null> {
  const cookie = (await cookies()).get("qe_session")?.value;
  if (!cookie || !/^[A-Za-z0-9_-]{43}$/.test(cookie)) return null;
  try {
    const { origin, secret } = backendSettings();
    const response = await fetch(`${origin}${path}`, {
      headers: backendHeaders(new Headers({ Cookie: `qe_session=${cookie}` }), secret),
      cache: "no-store", redirect: "error", signal: AbortSignal.timeout(5000),
    });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}

export async function ModelResearch() {
  const [snapshot, prospective] = await Promise.all([
    privateAudit<Snapshot>("/advanced-model-audit"), privateAudit<Prospective>("/prospective-research"),
  ]);
  return <main>
    <header className="public-header"><div className="public-nav"><Brand /><Link className="button secondary" href="/methodology">Methodology</Link></div></header>
    <article className="public-article panel">
      <h1>Advanced model research</h1>
      {snapshot ? <>
        <p>Completed {snapshot.date}. Retrospective holdout {snapshot.holdout.join(" to ")}.</p>
        <p>{snapshot.eligible} equities in the model cohort. {snapshot.broad} equities with verified daily bars in the separate broad archive. {snapshot.observations.toLocaleString("en-IN")} evaluated instrument-horizon observations.</p>
        <p>Previous five-session accuracy {pct(snapshot.previous)}. Research target {pct(snapshot.target)}.</p>
        <ProspectiveResearch data={prospective} />
        <h2>Frozen candidate by horizon</h2>
        <Results rows={snapshot.selected} />
        <h2>All holdout comparisons</h2>
        <Results rows={snapshot.rows} />
        <h2>Confidence thresholds on the frozen candidates</h2>
        <div className="table-scroll" role="region" aria-label="Accuracy by confidence threshold" tabIndex={0}>
          <table><thead><tr><th scope="col">Sessions</th><th scope="col">Minimum confidence</th><th scope="col">Accepted</th>
            <th scope="col">Correct</th><th scope="col">Coverage</th><th scope="col">Observed accuracy</th></tr></thead>
            <tbody>{snapshot.thresholds.map(row => <tr key={`${row.horizon}-${row.threshold}`}>
              <th scope="row">{row.horizon}</th><td>{pct(row.threshold)}</td><td>{row.n}</td>
              <td>{row.correct}</td><td>{pct(row.coverage)}</td><td>{pct(row.accuracy)}</td>
            </tr>)}</tbody></table>
        </div>
        <h2>Development feature attribution</h2>
        <p>Five-session XGBoost mean absolute TreeSHAP contributions. These describe the fitted model.</p>
        <ul>{snapshot.importance.map(item => <li key={item.feature}>{item.feature.replaceAll("_", " ")} {item.weight.toFixed(4)}</li>)}</ul>
        <h2>Approval and data limitations</h2>
        <ul>{[...snapshot.rejected, ...snapshot.limits].map(item => <li key={item}>{item}</li>)}</ul>
      </> : <p>A completed research snapshot is available to the configured data owner.</p>}
    </article>
  </main>;
}

function Results({ rows }: { rows: Row[] }) {
  return <div className="table-scroll" role="region" aria-label="Holdout model results" tabIndex={0}>
    <table><thead><tr><th scope="col">Model</th><th scope="col">Sessions</th><th scope="col">Accuracy</th>
      <th scope="col">Baseline</th><th scope="col">Coverage</th><th scope="col">Net paper return</th><th scope="col">Status</th></tr></thead>
      <tbody>{rows.map(row => <tr key={`${row.model}-${row.horizon}`}>
        <th scope="row">{row.model}</th><td>{row.horizon}</td><td>{pct(row.accuracy)}</td><td>{pct(row.baseline)}</td>
        <td>{pct(row.coverage)}</td><td>{pct(row.net)}</td><td>{row.approved ? "Qualified" : "Research only"}</td>
      </tr>)}</tbody></table>
  </div>;
}

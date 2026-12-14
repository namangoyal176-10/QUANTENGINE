type Scores = { n: number; correct: number; incorrect: number; accuracy: number | null; baseline: number | null };
export type Prospective = {
  configured: boolean;
  overall: Scores; accepted: Scores; actionable: Scores; buy: Scores; sell: Scores; hold: Scores; coverage: number | null;
  net_paper_inr: number; matured_sessions: number; pending_forecasts: number; target_sessions: number; accepted_sessions: number;
  latest_run: { state: string; recorded_at: string } | null;
  history: (Scores & { month: string; version: string })[];
  curve: (Scores & { threshold: number; coverage: number | null })[];
  challengers: { month: string; version: string }[];
};
const format = new Intl.NumberFormat("en-IN", { style: "percent", maximumFractionDigits: 2 });
const amount = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });
const rate = (n: number | null) => n === null ? "—" : format.format(n);

export function ProspectiveResearch({ data }: { data: Prospective | null }) {
  return <section className="panel inset top-gap" aria-labelledby="prospective-title">
    <h2 id="prospective-title">Prospective paper research</h2>
    <p><strong>NO TRADE</strong></p>
    {!data?.configured ? <p>The private cloud journal is unavailable.</p> : <>
      <p>{data.matured_sessions} of {data.target_sessions} logged sessions have matured. {data.pending_forecasts} forecasts await outcomes.</p>
      <p>{data.accepted.n} resolved accepted forecasts across {data.accepted_sessions} sessions. Review requires 100 accepted forecasts across at least 20 sessions.</p>
      <p>Accepted coverage {rate(data.coverage)}. Net virtual P&amp;L {data.overall.n ? amount.format(data.net_paper_inr) : "—"}.</p>
      {data.latest_run ? <p>Latest worker record <time dateTime={data.latest_run.recorded_at}>{new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" }).format(new Date(data.latest_run.recorded_at))} IST</time> ({data.latest_run.state}).</p> : <p>No worker heartbeat recorded.</p>}
      <div className="table-scroll" role="region" aria-label="Resolved prospective predictions" tabIndex={0}>
        <table><thead><tr><th scope="col">Predictions</th><th scope="col">Resolved</th><th scope="col">Correct</th><th scope="col">Incorrect</th><th scope="col">Accuracy</th><th scope="col">Matched baseline</th></tr></thead>
          <tbody>{([[ "Overall", data.overall ], [ "Accepted", data.accepted ], [ "Accepted BUY or SELL", data.actionable ], [ "Accepted BUY", data.buy ], [ "Accepted SELL", data.sell ], [ "Accepted HOLD", data.hold ]] as [string, Scores][]).map(([name, row]) =>
            <tr key={name}><th scope="row">{name}</th><td>{row.n}</td><td>{row.correct}</td><td>{row.incorrect}</td><td>{rate(row.accuracy)}</td><td>{rate(row.baseline)}</td></tr>)}</tbody>
        </table>
      </div>
      <h3>Accuracy and coverage by confidence</h3>
      <p>Diagnostic thresholds on resolved forecasts. The frozen research rule also checks data quality.</p>
      <div className="table-scroll" role="region" aria-label="Confidence threshold chart" tabIndex={0}>
        <table><thead><tr><th scope="col">Threshold</th><th scope="col">Coverage</th><th scope="col">Accuracy</th><th scope="col">Matched baseline</th></tr></thead>
          <tbody>{data.curve.map(row => <tr key={row.threshold}><th scope="row">{rate(row.threshold)}</th>
            <td><MetricBar value={row.coverage} label="Coverage" /></td><td><MetricBar value={row.accuracy} label="Accuracy" /></td><td>{rate(row.baseline)}</td></tr>)}</tbody>
        </table>
      </div>
      <h3>Model performance history</h3>
      {data.history.length ? <div className="table-scroll" role="region" aria-label="Monthly model history" tabIndex={0}>
        <table><thead><tr><th scope="col">Month</th><th scope="col">Version</th><th scope="col">Resolved</th><th scope="col">Accuracy</th><th scope="col">Baseline</th></tr></thead>
          <tbody>{data.history.map(row => <tr key={row.month + row.version}><th scope="row">{row.month}</th><td>{row.version.slice(0, 12)}</td><td>{row.n}</td><td><MetricBar value={row.accuracy} label="Accuracy" /></td><td>{rate(row.baseline)}</td></tr>)}</tbody>
        </table>
      </div> : <p>History appears after the first outcome resolves.</p>}
      <h3>Monthly challengers</h3>
      {data.challengers.length ? <ul>{data.challengers.map(row => <li key={row.month}>{row.month} · {row.version.slice(0, 12)} · Research only</li>)}</ul> : <p>No cloud challenger has been recorded.</p>}
    </>}
  </section>;
}

function MetricBar({ value, label }: { value: number | null; label: string }) {
  return <>{rate(value)}{value !== null && <meter aria-label={label} min={0} max={1} value={value} style={{ display: "block", width: "100%" }} />}</>;
}

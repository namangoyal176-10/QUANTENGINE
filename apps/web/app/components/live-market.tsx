"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { api, inr, number, pct, type Headline } from "./api";
import { Load, PageHeading } from "./market";

type MarketQuote = { symbol: string; name: string; price: number; change: number | null; volume: number | null; as_of: string; classification: string; source: string; session?: string };
type Plan = { entry: string; target: string; stop: string; costs: string; reward_to_risk: string | null; quantity: number; planned_loss: string; potential_profit: string };
type DailyItem = {
  symbol: string; regime: string; rules: string[]; hypothetical: Plan | null;
  model: { status: string; reason: string; algorithm: string; holdout_samples: number | null; log_loss: number | null; baseline_log_loss: number | null; drift: boolean | null };
};
export type LiveMarket = {
  data_status: string; market_status: string; feed_connected: boolean; feed_as_of: string | null;
  calendar_as_of: string | null; holiday: string | null;
  authorized: boolean; observed_through: string | null; coverage: number; membership_lists: string[];
  benchmarks: { symbol: string; name: string; quote: MarketQuote | null }[];
  gainers: MarketQuote[]; losers: MarketQuote[]; sectors: { name: string; change: number; count: number }[];
  news: Headline[]; news_refreshed?: number;
  daily: { as_of: string; expected: number; research: DailyItem[]; alerts: { symbol: string; message: string }[] } | null;
  forecast_accuracy: { algorithm: string; horizon: number; pending: number; resolved: number; accuracy: number | null;
    brier: number | null; log_loss: number | null; scored_through: string | null }[];
};

function indiaDate(value?: string | null) {
  if (!value) return "—";
  if (!value.includes("T")) return value;
  return new Date(value).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", timeZoneName: "short" });
}

export function useLiveMarket(mode: string, enabled = true) {
  return useQuery({
    queryKey: ["live-market", mode], queryFn: () => api<LiveMarket>(`/live-market?mode=${mode}`),
    enabled, refetchInterval: mode === "upstox" ? 10000 : false,
  });
}

function Movers({ title, rows, openMarket }: { title: string; rows: MarketQuote[]; openMarket: (symbol: string) => void }) {
  return <section className="panel inset"><h2>{title}</h2>
    {!rows.length ? <p className="muted">No qualifying quotes for this observation date.</p> :
      <div className="table-scroll"><table><thead><tr><th>Company</th><th>Price</th><th>Change</th><th>Volume</th><th>Observed</th></tr></thead>
        <tbody>{rows.map(row => <tr key={row.symbol}><td><button className="table-symbol" type="button" onClick={() => openMarket(row.symbol)}>{row.symbol}<small>{row.name}</small></button></td>
          <td>{inr(row.price)}</td><td className={(row.change ?? 0) >= 0 ? "positive" : "negative"}>{pct(row.change)}</td>
          <td>{number(row.volume)}</td><td>{indiaDate(row.as_of)}<small className="muted"> · {row.classification}</small></td></tr>)}</tbody></table></div>}
  </section>;
}

export function LiveDashboard({ mode, beginner, openMarket, switchToDemo, selectUpstox }: {
  mode: string; beginner: boolean; openMarket: (symbol: string) => void; switchToDemo: () => void; selectUpstox: () => void;
}) {
  const query = useLiveMarket(mode);
  const data = query.data;
  const daily = data?.daily;
  return <>
    <PageHeading title="Live Market" subtitle="See index levels, market movers, and research from the latest completed trading session."
      action={<Link className="button secondary" href="/terminal/market-data">Market Data Settings</Link>} />
    <Load pending={query.isPending} error={query.error} />
    {data && <>
      <section className="panel inset stack"><div className="choice-row">
        <span className="pill">{data.data_status}</span>
        <span className="pill">{data.market_status === "Unknown" ? "Market status unavailable" : data.market_status}</span>
        {mode === "upstox" && <span className="small muted">{data.feed_connected ? "Stream connected" : "Stream disconnected"}</span>}
      </div>
        <p className="muted">Observation date {indiaDate(data.observed_through)} · Feed timestamp {indiaDate(data.feed_as_of)} · Calendar checked {indiaDate(data.calendar_as_of)}</p>
        {data.holiday && <p>{data.holiday}</p>}
        {mode === "synthetic" && <p>These prices come from a synthetic dataset for practice.</p>}
        {mode === "historical" && <p>These are completed historical observations from authorized files.</p>}
        {mode === "upstox" && !data.authorized && <p>Configure the owner account and read-only Analytics Token in Market Data Settings.</p>}
        {mode === "upstox" && data.authorized && !data.feed_connected && <p>Check worker status, exchange hours, and token permissions. Any cached prices retain their original timestamps.</p>}
        <div className="choice-row">{mode !== "synthetic" && <button className="button secondary" onClick={switchToDemo}>Use demo data</button>}
          {mode !== "upstox" && data.authorized && <button className="button secondary" onClick={selectUpstox}>Use private Upstox</button>}</div>
      </section>
      <div className="metric-grid top-gap">{data.benchmarks.map(item => <article className="panel metric" key={item.symbol}>
        <div><span>{item.name}</span></div>
        {item.quote ? <><strong>{inr(item.quote.price)}</strong><small>{pct(item.quote.change)} · {item.quote.classification}</small><small>{indiaDate(item.quote.as_of)} · {item.quote.source}</small></> :
          <small className="muted">No observation from this source</small>}
      </article>)}</div>
      <p className="muted small top-gap">Movers and equal-weight sector returns cover {data.coverage} observed equities. Coverage varies by feed and timestamp.</p>
      <div className="dashboard-grid form-grid"><Movers title="Top gainers" rows={data.gainers} openMarket={openMarket} /><Movers title="Top losers" rows={data.losers} openMarket={openMarket} /></div>
      <div className="dashboard-grid form-grid top-gap">
        <section className="panel inset"><h2>Sector performance</h2>{data.sectors.length ? <dl className="stats-list">
          {data.sectors.map(row => <div key={row.name}><dt>{row.name} · {row.count}</dt><dd>{pct(row.change)}</dd></div>)}
        </dl> : <p className="muted">Sector returns are unavailable for the selected source.</p>}</section>
        <section className="panel inset"><h2>Market news</h2>
          {data.news_refreshed && <p className="muted small">Checked {indiaDate(new Date(data.news_refreshed * 1000).toISOString())}</p>}
          {data.news.length ? <ul>{data.news.map(item => <li key={item.url}><a className="text-link" href={item.url} target="_blank" rel="noreferrer">{item.title}</a> <small className="muted">{indiaDate(item.as_of)}</small></li>)}</ul> :
            <p className="muted">No authorized headlines available for this source.</p>}
        </section>
      </div>
      <section className="panel inset top-gap"><div className="block-heading"><div><h2>Daily market outlook</h2>
        <p>{daily ? `Session ${daily.as_of} · ${daily.research.length} of ${daily.expected} research instruments` : "Awaiting a completed, authorized research session."}</p></div>
        <Link className="button secondary" href="/terminal/scanner">Open opportunity scanner</Link>
      </div>
        {daily && <><dl className="stats-list">{["Bullish", "Bearish", "Sideways"].map(regime => <div key={regime}><dt>{regime} observed trend</dt>
          <dd>{daily.research.filter(item => item.regime === regime).length}</dd></div>)}</dl>
          <p className="muted small">{beginner ? "These trends describe completed prices. A rule match gives you a setup to study in the simulator." : "Completed-session trend classifications and strategy-rule matches are descriptive research. Forward-validated probabilities are withheld."}</p>
          {daily.research.filter(item => item.rules.length).map(item => <details key={item.symbol}><summary>{item.symbol} · {item.rules.map(rule => rule.replaceAll("_", " ")).join(", ")}</summary>
            {item.hypothetical && <dl className="stats-list">{[
              ["Entry", inr(item.hypothetical.entry)], ["Target", inr(item.hypothetical.target)], ["Stop", inr(item.hypothetical.stop)],
              ["Assumed round-trip costs", inr(item.hypothetical.costs)], ["Net reward to risk", item.hypothetical.reward_to_risk ? `${Number(item.hypothetical.reward_to_risk).toFixed(2)} to 1` : "—"],
              ["Virtual shares", number(item.hypothetical.quantity)], ["Potential profit", inr(item.hypothetical.potential_profit)], ["Planned loss", inr(item.hypothetical.planned_loss)],
            ].map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>}
            <p className="muted small">Illustrative long plan with ₹1,00,000 virtual capital, 1% risk budget and volatility-based levels. Gaps and slippage can increase losses.</p>
            <button className="button secondary" type="button" onClick={() => openMarket(item.symbol)}>View market research</button>
          </details>)}</>}
      </section>
      <section className="panel inset top-gap"><h2>Prediction monitoring</h2>
        <p>Insufficient predictive evidence</p>
        <p className="muted">Qualified experiments are recorded before their forecast windows begin. Accuracy appears only when completed sessions establish the outcomes.</p>
        {!beginner && daily?.research.length ? <details><summary>Latest model checks</summary><div className="table-scroll"><table><thead><tr>
          <th>Instrument</th><th>Model</th><th>Holdout samples</th><th>Log loss</th><th>Baseline loss</th><th>Drift</th><th>Evidence</th>
        </tr></thead><tbody>{daily.research.map(item => <tr key={item.symbol}><td>{item.symbol}</td><td>{item.model.algorithm}</td><td>{number(item.model.holdout_samples)}</td>
          <td>{number(item.model.log_loss)}</td><td>{number(item.model.baseline_log_loss)}</td><td>{item.model.drift == null ? "—" : item.model.drift ? "Flagged" : "Clear"}</td>
          <td>{item.model.reason}</td></tr>)}</tbody></table></div></details> : null}
        {data.forecast_accuracy.length ? <div className="table-scroll"><table><thead><tr>
          <th>Model</th><th>Horizon</th><th>Pending</th><th>Scored</th><th>Accuracy</th><th>Brier</th><th>Log loss</th><th>Scored through</th>
        </tr></thead><tbody>{data.forecast_accuracy.map(row => <tr key={`${row.algorithm}-${row.horizon}`}>
          <td>{row.algorithm}</td><td>{row.horizon} sessions</td><td>{row.pending}</td><td>{row.resolved}</td><td>{pct(row.accuracy)}</td>
          <td>{number(row.brier)}</td><td>{number(row.log_loss)}</td><td>{row.scored_through ?? "—"}</td>
        </tr>)}</tbody></table></div> : <p className="muted">No prospective prediction results available.</p>}
      </section>
    </>}
  </>;
}

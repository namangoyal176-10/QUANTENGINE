"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { api, inr, number, pct, type Headline } from "./api";
import { Load, PageHeading } from "./market";

type MarketQuote = { symbol: string; name: string; price: number; change: number | null; volume: number | null; as_of: string; classification: string; source: string; session?: string;
  previous_close?: number; points?: number; open?: number; high?: number; low?: number;
  sparkline?: { as_of: string; value: number }[];
};
type News = Headline & { publisher?: string; domain?: string; summary?: string; category?: string; sentiment?: string;
  companies?: string[]; sectors?: string[]; evidence?: string[]; relevance?: string };
type Plan = { entry: string; target: string; stop: string; costs: string; reward_to_risk: string | null; quantity: number; planned_loss: string; potential_profit: string };
type DailyItem = {
  symbol: string; regime: string; volatility?: number; rules: string[]; hypothetical: Plan | null;
  model: { status: string; reason: string; algorithm: string; holdout_samples: number | null; log_loss: number | null; baseline_log_loss: number | null; drift: boolean | null };
};
export type LiveMarket = {
  data_status: string; market_status: string; feed_connected: boolean; feed_as_of: string | null;
  latest_quote_at: string | null; calendar_as_of: string | null; holiday: string | null;
  authorized: boolean; observed_through: string | null; coverage: number; membership_lists: string[];
  benchmarks: { symbol: string; name: string; quote: MarketQuote | null }[];
  gainers: MarketQuote[]; losers: MarketQuote[]; sectors: { name: string; change: number; count: number }[];
  news: News[]; news_refreshed?: number; news_archived?: boolean; news_failed: boolean; snapshot_failed: boolean;
  universe: string; catalogue_counts: Record<string, number>;
  breadth: { advancing: number; declining: number; unchanged: number };
  active: MarketQuote[]; heatmap: MarketQuote[]; watchlist: { symbol: string; quote: MarketQuote | null }[];
  events: { date: string; name: string; kind: string; source: string; symbol: string | null }[];
  daily: { as_of: string; generated_at?: string; expected: number; research: DailyItem[]; alerts: { symbol: string; message: string }[] } | null;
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

function IndexCard({ item, openMarket }: { item: LiveMarket["benchmarks"][number]; openMarket: (symbol: string) => void }) {
  const quote = item.quote;
  const official = item.symbol === "SENSEX" ? "https://www.bseindices.com/indices-details/code/16"
    : item.symbol === "NIFTY50" ? "https://www.niftyindices.com/indices/equity/broad-based-indices/nifty--50" : null;
  const points = quote?.sparkline ?? [];
  const values = points.map(point => point.value);
  const min = Math.min(...values);
  const span = Math.max(...values) - min || 1;
  const series = values.map((value, index) => `${index * 130 / Math.max(1, values.length - 1)},${30 - (value - min) * 26 / span}`).join(" ");
  return <article className="panel index-card">
    {quote ? <button className="index-card-link" type="button" onClick={() => openMarket(item.symbol)} aria-label={`Open ${item.name} chart`}>
      <span className="index-heading"><b>{item.name}</b><small>{quote.session ?? quote.classification}</small></span>
      <strong className="index-value">{number(quote.price)}</strong>
      <span className={(quote.change ?? 0) >= 0 ? "positive" : "negative"}>{number(quote.points)} pts · {pct(quote.change)}</span>
      {values.length > 1 ? <svg aria-label={`${item.name} intraday sparkline`} role="img" viewBox="0 0 130 34" preserveAspectRatio="none">
        <polyline points={series} fill="none" stroke="currentColor" strokeWidth="1.6" vectorEffect="non-scaling-stroke" />
      </svg> : <span className="muted small">Intraday series unavailable</span>}
      <span className="index-fields"><span>Previous {number(quote.previous_close)}</span><span>Open {number(quote.open)}</span>
        <span>High {number(quote.high)}</span><span>Low {number(quote.low)}</span></span>
      <small className="muted">{quote.classification} · {indiaDate(quote.as_of)}</small><small className="muted">{quote.source}</small>
    </button> : <div className="index-card-link"><b>{item.name}</b><span className="muted small">Unavailable from this source</span></div>}
    {official && <a className="text-link small index-official" href={official} target="_blank" rel="noreferrer">Official {item.name} page</a>}
  </article>;
}

function NewsPanel({ data }: { data: LiveMarket }) {
  const [text, setText] = useState("");
  const [category, setCategory] = useState("");
  const [limit, setLimit] = useState(8);
  const topics = [...new Set(data.news.flatMap(item => item.category ? [item.category] : []))].sort();
  const rows = data.news.filter(item => (!category || item.category === category) &&
    [item.title, item.summary, item.publisher, ...item.companies ?? [], ...item.sectors ?? []].join(" ").toLowerCase().includes(text.trim().toLowerCase()));
  return <section className="panel inset top-gap"><h2>Market news</h2>
    {data.news_refreshed && <p className="muted small">Checked {indiaDate(new Date(data.news_refreshed * 1000).toISOString())}</p>}
    {data.news_failed && <p className="muted">News refresh failed. Visit the <a className="text-link" href="https://www.rbi.org.in/Scripts/FS_PressRelease.aspx">RBI press releases</a> for official announcements.</p>}
    {data.news_archived && <p className="muted small">Archived RBI releases. Publication dates are shown with each item.</p>}
    {data.news.length > 0 && <div className="choice-row top-gap">
      <label>Search news<input type="search" value={text} onChange={event => { setText(event.target.value); setLimit(8); }} /></label>
      <label>News category<select value={category} onChange={event => { setCategory(event.target.value); setLimit(8); }}>
        <option value="">All categories</option>{topics.map(topic => <option key={topic}>{topic}</option>)}</select></label>
    </div>}
    {rows.length ? <ul className="news-results">{rows.slice(0, limit).map(item => <li key={item.url}>
      <a className="text-link" href={item.url} target="_blank" rel="noreferrer">{item.title}</a>
      <p className="muted small">{item.publisher ?? (item.domain ? `Publisher not supplied · ${item.domain}` : item.source)} · {indiaDate(item.as_of)}
        {item.category && ` · ${item.category}`}</p>
      {!!item.companies?.length && <p className="small">{item.companies.join(", ")} {item.sectors?.length ? `· ${item.sectors.join(", ")}` : ""}</p>}
      {item.summary && <p>{item.summary}</p>}
      {item.sentiment && <details><summary>Research interpretation · {item.sentiment}</summary>
        <p className="muted small">{item.relevance} {item.evidence?.length ? `Text cues: ${item.evidence.join(", ")}.` : ""}</p>
        <p className="muted small">Rules classify language in the headline and summary. Classification is not a forecast or trade signal.</p></details>}
    </li>)}</ul> : <p className="muted">{data.news.length ? "No headlines match the filters." : "No authorized headlines available for this source."}</p>}
    {rows.length > limit && <button className="button secondary" type="button" onClick={() => setLimit(value => value + 8)}>Show more headlines</button>}
  </section>;
}

export function LiveDashboard({ mode, beginner, guest, openMarket, switchToDemo, selectUpstox }: {
  mode: string; beginner: boolean; guest?: boolean; openMarket: (symbol: string) => void; switchToDemo: () => void; selectUpstox: () => void;
}) {
  const query = useLiveMarket(mode);
  const data = query.data;
  const daily = data?.daily;
  return <>
    <PageHeading title="Live Market" subtitle={guest ? "Simulated prices for practice, alongside official RBI releases." : "See index levels, market movers, and research from the latest completed trading session."}
      action={guest ? undefined : <Link className="button secondary" href="/terminal/market-data">Market Data Settings</Link>} />
    <Load pending={query.isPending} error={query.error} />
    {data && <>
      <section className="panel inset stack" aria-label="Market data status"><div className="choice-row">
        <span className="pill">{data.data_status}</span>
        <span className="pill">{data.market_status === "Unknown" ? "Market status unavailable" : data.market_status}</span>
        {mode === "upstox" && <span className="small muted">{data.feed_connected ? "Stream connected" : "Stream disconnected"}</span>}
      </div>
        <p className="muted">Observation date {indiaDate(data.observed_through)} · Latest quote {indiaDate(data.latest_quote_at)} · Feed timestamp {indiaDate(data.feed_as_of)} · Calendar checked {indiaDate(data.calendar_as_of)}</p>
        {data.holiday && <p>{data.holiday}</p>}
        {mode === "synthetic" && <p>These prices come from a synthetic dataset for practice.</p>}
        {mode === "historical" && <p>These are completed historical observations from authorized files.</p>}
        {mode === "upstox" && !data.authorized && <p>Configure the owner account and read-only Analytics Token in Market Data Settings.</p>}
        {mode === "upstox" && data.authorized && !data.feed_connected && <p>{data.market_status === "Market Closed"
          ? "The exchange is closed. The dashboard shows the latest available observations."
          : "The stream is disconnected. Check the worker status or token permissions."}</p>}
        <div className="choice-row">{mode !== "synthetic" && <button className="button secondary" onClick={switchToDemo}>Use demo data</button>}
          {mode !== "upstox" && data.authorized && <button className="button secondary" onClick={selectUpstox}>Use private Upstox</button>}</div>
      </section>
      {data.snapshot_failed && <p className="error" role="status">Upstox quote refresh failed. Displaying available cached observations.</p>}
      <section className="top-gap"><h2>Major Indian indices</h2>
        <div className="index-grid top-gap">{data.benchmarks.map(item => <IndexCard key={item.symbol} item={item} openMarket={openMarket} />)}</div>
      </section>
      <p className="muted small top-gap">Movers and equal-weight sector returns cover {data.coverage} observed equities. {data.universe}. Listings include {data.catalogue_counts.NSE ?? 0} NSE and {data.catalogue_counts.BSE ?? 0} BSE cash-equity instruments with metadata. Listing does not establish price coverage.</p>
      <section className="panel inset top-gap"><h2>Market breadth</h2><p>{data.breadth.advancing} advancing · {data.breadth.declining} declining · {data.breadth.unchanged} unchanged</p></section>
      <section className="panel inset top-gap"><h2>Market heatmap</h2><p className="small muted">Largest absolute moves in the observed sample.</p>
        <div className="market-heatmap">{data.heatmap.map(item => <button type="button" key={item.symbol}
          className={(item.change ?? 0) >= 0 ? "positive" : "negative"} onClick={() => openMarket(item.symbol)}><b>{item.symbol}</b><span>{pct(item.change)}</span></button>)}</div>
      </section>
      <div className="dashboard-grid form-grid top-gap"><Movers title="Top gainers" rows={data.gainers} openMarket={openMarket} /><Movers title="Top losers" rows={data.losers} openMarket={openMarket} /></div>
      <div className="dashboard-grid form-grid top-gap"><Movers title="Most active by estimated traded value" rows={data.active} openMarket={openMarket} />
        <section className="panel inset"><h2>Watchlist</h2>
          {data.watchlist.length ? <ul className="stack">{data.watchlist.map(item => <li key={item.symbol}><button type="button" className="text-link" onClick={() => openMarket(item.symbol)}>{item.symbol}</button>
            <span className="small muted"> · {item.quote ? inr(item.quote.price) : "No current observation"}</span></li>)}</ul> : <p className="muted">Add symbols to your watchlist from Market Analysis.</p>}
        </section></div>
      <div className="dashboard-grid form-grid top-gap">
        <section className="panel inset"><h2>Sector performance</h2>{data.sectors.length ? <dl className="stats-list">
          {data.sectors.map(row => <div key={row.name}><dt>{row.name} · {row.count}</dt><dd>{pct(row.change)}</dd></div>)}
        </dl> : <p className="muted">Sector returns are unavailable for the selected source.</p>}</section>
        <section className="panel inset"><h2>Upcoming market events</h2>
          {data.events.length ? <ul>{data.events.slice(0, 12).map(item => <li key={`${item.date}-${item.name}-${item.symbol}`}>
            <p>{item.date} · {item.symbol && `${item.symbol} · `}{item.name}</p><small className="muted">{item.source}</small></li>)}</ul>
            : <p className="muted">No upcoming exchange or company events available for this source.</p>}
        </section>
      </div>
      <NewsPanel data={data} />
      <section className="panel inset top-gap"><div className="block-heading"><div><h2>Daily market outlook</h2>
        <p>{daily ? `Session ${daily.as_of} · ${daily.research.length} of ${daily.expected} research instruments · Generated ${indiaDate(daily.generated_at)}` : "Awaiting a completed, authorized research session."}</p></div>
        <Link className="button secondary" href="/terminal/scanner">Open opportunity scanner</Link>
      </div>
        {daily && <>
          <p className="muted">Completed-session trends describe observed prices. The breadth and sector panels show the quote sample and may reflect a newer session.</p>
          <dl className="stats-list">{daily.research.filter(item => ["NIFTY50", "SENSEX", "NIFTYBANK"].includes(item.symbol)).map(item =>
            <div key={item.symbol}><dt>{item.symbol}</dt><dd>{item.regime} · 20-session annualized volatility {pct(item.volatility)}</dd></div>)}</dl>
          <p className="muted small">Avoid drawing trade conclusions when data is stale, breadth is thin, index trends disagree, or a major announcement is pending. Strategy-rule matches below remain research candidates pending independent forward validation.</p>
          <dl className="stats-list">{["Bullish", "Bearish", "Sideways"].map(regime => <div key={regime}><dt>{regime} observed trend</dt>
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

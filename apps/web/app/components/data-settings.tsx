"use client";

import { useDeferredValue, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";

import { api, type DataSource } from "./api";
import { Load, PageHeading } from "./market";
import { useLiveMarket } from "./live-market-query";

type Quality = { observations: number; first_session: string; last_session: string; age_days: number;
  stale: boolean; weekday_gaps_including_holidays: number; zero_volume_sessions: number; large_close_moves: number };
type Import = { symbol: string; source: string; synced_at: number; version: string; quality: Quality };
export type Instrument = { symbol: string; name: string; sector: string; exchange: string; kind: string; index_memberships?: string[] | null;
  coverage: { demo: boolean; imported_as_of: string | null; server_csv_detected: boolean; upstox: string } };
export type Catalogue = { items: Instrument[]; total: number; offset: number; sectors: string[] };
type Status = { demo_count: number; catalogue_count: number; catalogue_synced_at: number | null; upstox: boolean;
  csv_enabled: boolean; server_csv_files: number; imports: Import[]; timeframes: Record<string, string[]>;
  checks: Record<string, { last_success: number | null; error: string | null }> };
type ProviderResult = { ok: boolean; data: DataSource | null; error: string | null };

function time(value: number | null | undefined) {
  return value ? new Date(value * 1000).toLocaleString() : "—";
}

export function Coverage({ instrument }: { instrument: Instrument }) {
  const { coverage } = instrument;
  return <span className="small muted">
    {[coverage.imported_as_of && `CSV through ${coverage.imported_as_of}`, coverage.demo && "Synthetic demo",
      coverage.server_csv_detected && "Server file detected", coverage.upstox === "available to request" && "Upstox on request"]
      .filter(Boolean).join(" · ") || "No verified price series"}
  </span>;
}

export function DataSettings({ symbol, setSymbol, mode, setMode, openMarket, workspaceId }: {
  symbol: string; setSymbol: (value: string) => void; mode: string; setMode: (value: string) => void;
  openMarket: (symbol: string) => void; workspaceId: string | null;
}) {
  const client = useQueryClient();
  const status = useQuery({ queryKey: ["market-data-status"], queryFn: () => api<Status>("/market-data/status") });
  const [query, setQuery] = useState("");
  const search = useDeferredValue(query);
  const [sector, setSector] = useState("");
  const [exchange, setExchange] = useState("");
  const [index, setIndex] = useState("");
  const worker = useLiveMarket("upstox", Boolean(status.data?.upstox));
  const [offset, setOffset] = useState(0);
  const [source, setSource] = useState("");
  const [file, setFile] = useState<File>();
  const [authorized, setAuthorized] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState<Error | null>(null);
  const [result, setResult] = useState<ProviderResult>();
  const catalogue = useQuery({ queryKey: ["catalogue", "settings", search, sector, index, exchange, offset],
    queryFn: () => api<Catalogue>(`/market-data/catalogue?${new URLSearchParams({ q: search, sector, index, exchange, offset: String(offset), limit: "20" })}`) });
  async function perform(operation: () => Promise<void>) {
    setBusy(true); setError(null); setMessage("");
    try { await operation(); }
    catch (failure) { setError(failure as Error); }
    finally { setBusy(false); await status.refetch(); }
  }
  function test(refresh: boolean) {
    void perform(async () => {
      const next = await api<ProviderResult>(`/market-data/test?${new URLSearchParams({ provider: mode, symbol, refresh: String(refresh) })}`, "POST");
      setResult(next);
      if (next.ok) {
        setMessage(`Connection verified for ${symbol}.`);
        await client.invalidateQueries({ queryKey: ["stock"] });
      }
    });
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) return;
    void perform(async () => {
      if (file.size > 2_000_000) throw new Error("CSV files must be 2 MB or smaller.");
      const item = await api<Import>("/market-data/imports", "POST", { symbol, source, content: await file.text(), authorized });
      setResult(undefined);
      setMessage(`Imported ${item.quality.observations} daily candles for ${item.symbol} through ${item.quality.last_session}.`);
      await Promise.all([client.invalidateQueries({ queryKey: ["catalogue"] }), client.invalidateQueries({ queryKey: ["stock"] }),
        client.invalidateQueries({ queryKey: ["markets"] }), client.invalidateQueries({ queryKey: ["scan"] })]);
    });
  }
  return <>
    <PageHeading title="Market Data Settings" subtitle="Choose a research feed, validate daily historical files, and check instrument coverage." />
    <Load pending={status.isPending} error={status.error} />
    <div className="dashboard-grid form-grid">
      <section className="panel inset stack"><div><h2>Providers</h2><p className="muted">Test the selected feed for a specific instrument. Provider credentials stay in the backend environment.</p></div>
        <div className="form-fields"><label>Data provider<select value={mode} onChange={event => { setMode(event.target.value); setResult(undefined); }}>
          <option value="synthetic">Synthetic demonstration</option><option value="historical">Authorized historical CSV</option><option value="upstox">Private Upstox</option>
        </select></label><label>Test symbol<input value={symbol} maxLength={20} onChange={event => setSymbol(event.target.value.toUpperCase())} /></label></div>
        <div className="choice-row"><button className="button secondary" disabled={busy || !symbol} onClick={() => test(false)}>Test connection</button>
          <button className="button secondary" disabled={busy || !symbol} onClick={() => test(true)}>Refresh market data</button>
          <button className="button secondary" onClick={() => { setMode("synthetic"); if (!["NIFTY50","RELIANCE","INFY","TCS","HDFCBANK","ICICIBANK","SBIN","ITC","TMPV","TMCV","BHARTIARTL"].includes(symbol)) setSymbol("RELIANCE"); setResult(undefined); }}>Switch to demo data</button></div>
        {result?.data && <p>{result.data.source} · Latest completed observation {result.data.as_of}</p>}
        {result?.error && <p className="error" role="alert">{result.error}</p>}
        {status.data && <dl className="stats-list">
          <div><dt>Demo instruments</dt><dd>{status.data.demo_count}</dd></div>
          <div><dt>Private CSV imports</dt><dd>{status.data.imports.length}</dd></div>
          <div><dt>Server CSV files detected</dt><dd>{status.data.server_csv_files}</dd></div>
          <div><dt>Private Upstox</dt><dd>{status.data.upstox ? "Configured for this workspace" : "Unavailable to this workspace"}</dd></div>
          <div><dt>Last successful provider test</dt><dd>{time(status.data.checks[mode]?.last_success)}</dd></div>
          <div><dt>Available timeframes</dt><dd>{status.data.timeframes[mode]?.join(", ") || "—"}</dd></div>
        </dl>}
        {status.data?.checks[mode]?.error && !result && <p className="muted small">{status.data.checks[mode].error}</p>}
        <details open={mode === "upstox"}><summary>Configure private Upstox</summary>
          <ol>
            <li>Sign in to <a className="text-link" href="https://account.upstox.com/developer/apps" target="_blank" rel="noreferrer">Upstox Developer Apps</a>, open Analytics, and generate a read-only Analytics Token.</li>
            <li>Set <code>QUANTENGINE_UPSTOX_ACCESS_TOKEN</code> in the backend and worker secret environment. Set <code>QUANTENGINE_UPSTOX_OWNER_ID</code> to your registered workspace ID.</li>
            <li>Restart the API and the market worker. Choose Private Upstox and test historical REST access. Check WebSocket status during an exchange session.</li>
          </ol>
          {workspaceId && <p>Your workspace ID <code>{workspaceId}</code></p>}
          <p className="muted small">Store the token in the local server’s untracked .env file or your host’s secret manager. The Analytics Token flow requires no client ID, client secret or callback URL.</p>
          {worker.data && <dl className="stats-list"><div><dt>WebSocket worker</dt><dd>{worker.data.feed_connected ? "Connected" : "Disconnected"}</dd></div>
            <div><dt>Last provider frame</dt><dd>{worker.data.feed_as_of ? time(Date.parse(worker.data.feed_as_of) / 1000) : "—"}</dd></div>
            <div><dt>Index membership lists loaded by the worker</dt><dd>{worker.data.membership_lists.join(", ") || "None available"}</dd></div></dl>}
          <a className="text-link" href="https://github.com/namangoyal176-10/QUANTENGINE#continuous-private-market-intelligence" target="_blank" rel="noreferrer">Open worker setup guide</a>
        </details>
      </section>
      <section className="panel inset stack"><div><h2>Import historical OHLCV</h2><p className="muted">Upload one authorized daily CSV per symbol, ordered oldest first. The import replaces that symbol’s previous private file only after validation succeeds.</p></div>
        <a className="text-link" href="/api/market-data/template" download>Download CSV template</a>
        {status.data?.csv_enabled ? <form className="stack" onSubmit={submit}>
          <label>Import symbol<input required value={symbol} maxLength={20} onChange={event => setSymbol(event.target.value.toUpperCase())} /></label>
          <label>Historical data source<input required minLength={3} maxLength={160} value={source} onChange={event => setSource(event.target.value)} placeholder="Licensed source or export name" /></label>
          <label>OHLCV CSV file<input required type="file" accept=".csv,text/csv" onChange={event => setFile(event.target.files?.[0])} /></label>
          <label className="checkbox"><input type="checkbox" checked={authorized} onChange={event => setAuthorized(event.target.checked)} />I am authorized to use this dataset here</label>
          <button className="button primary" disabled={busy || !authorized || !file}>Validate and import CSV</button>
        </form> : <p className="muted">Sign in with a registered account to keep imported datasets private.</p>}
        <div className="choice-row"><button className="button secondary" onClick={() => { setMode("historical"); openMarket(symbol); }}>Open historical chart</button></div>
        {message && <p className="positive" role="status">{message}</p>}<Load error={error} />
      </section>
    </div>
    {!!status.data?.imports.length && <section className="panel inset top-gap"><h2>Data quality</h2>
      {status.data.imports.map(item => <details key={item.symbol}><summary>{item.symbol} · {item.quality.observations} sessions · {item.quality.last_session}{item.quality.stale ? " · stale" : ""}</summary>
        <dl className="stats-list"><div><dt>Source</dt><dd>{item.source}</dd></div><div><dt>Last successful import</dt><dd>{time(item.synced_at)}</dd></div>
          <div><dt>Coverage</dt><dd>{item.quality.first_session} through {item.quality.last_session}</dd></div>
          <div><dt>Missing weekdays, including exchange holidays</dt><dd>{item.quality.weekday_gaps_including_holidays}</dd></div>
          <div><dt>Zero-volume sessions</dt><dd>{item.quality.zero_volume_sessions}</dd></div>
          <div><dt>Close moves over 18%, review for corporate actions</dt><dd>{item.quality.large_close_moves}</dd></div></dl></details>)}
    </section>}
    <section className="panel inset top-gap"><div className="block-heading"><div><h2>NSE and BSE instrument catalogue</h2>
      <p>{status.data?.catalogue_count ?? "—"} instruments · Last refresh {time(status.data?.catalogue_synced_at)}</p></div>
      <button className="button secondary" disabled={busy || !status.data?.csv_enabled} onClick={() => void perform(async () => {
        const refreshed = await api<{ instruments: number }>("/market-data/catalogue/refresh", "POST");
        setMessage(`Refreshed ${refreshed.instruments} NSE instruments.`); await client.invalidateQueries({ queryKey: ["catalogue"] });
      })}>Refresh instrument master</button></div>
      <div className="controls"><label>Exchange<select value={exchange} onChange={event => { setExchange(event.target.value); setOffset(0); }}><option value="">All exchanges</option><option>NSE</option><option>BSE</option></select></label><label>Find company or symbol<input value={query} onChange={event => { setQuery(event.target.value); setOffset(0); }} /></label>
        <label>Sector<select value={sector} onChange={event => { setSector(event.target.value); setOffset(0); }}><option value="">All sectors</option>
          {catalogue.data?.sectors.map(item => <option key={item}>{item}</option>)}</select></label>
        <label>Index membership<select value={index} onChange={event => { setIndex(event.target.value); setOffset(0); }}>
          <option value="">All instruments</option><option value="NIFTY50">Nifty 50</option><option value="NIFTY100">Nifty 100</option><option value="NIFTY500">Nifty 500</option>
        </select></label></div>
      <Load pending={catalogue.isPending} error={catalogue.error} />
      {catalogue.data && <><div className="table-scroll"><table><thead><tr><th>Company</th><th>Sector</th><th>Exchange</th><th>Data coverage</th></tr></thead>
        <tbody>{catalogue.data.items.map(item => <tr key={item.symbol}><td><button type="button" className="table-symbol" onClick={() => setSymbol(item.symbol)}>{item.symbol}<small>{item.name}</small></button>{!!item.index_memberships?.length && <small className="muted">{item.index_memberships.join(" · ")}</small>}</td><td>{item.sector}</td><td>{item.exchange}</td><td><Coverage instrument={item} /></td></tr>)}</tbody></table></div>
        <div className="chart-footer"><span>{catalogue.data.total} matches{index && !catalogue.data.total ? " · No verified members for this filter" : ""}</span><div className="segments"><button disabled={!offset} onClick={() => setOffset(current => current - 20)}>Previous</button>
          <button disabled={offset + 20 >= catalogue.data.total} onClick={() => setOffset(current => current + 20)}>Next</button></div></div></>}
      {!workspaceId && <Link className="text-link" href="/register">Create an account for private imports</Link>}
    </section>
  </>;
}

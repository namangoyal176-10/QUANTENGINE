"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, ArrowDownRight, ArrowRight, ArrowUpRight, BookOpen, CandlestickChart, Coins, Star, Target } from "lucide-react";
import { api, inr, number, pct, type Quote, type Stock, type Wallet } from "./api";
import { MarketChart } from "./chart";

type Universe = { instruments: Quote[]; unavailable: { symbol: string; reason: string }[]; kind: string };
export const symbols = ["RELIANCE", "INFY", "TCS", "HDFCBANK", "ICICIBANK", "BHARTIARTL", "NIFTY50"];

export function SymbolSelect({ symbol, setSymbol, tradable = false }: { symbol: string; setSymbol: (value: string) => void; tradable?: boolean }) {
  return <label>Instrument<select value={symbol} onChange={event => setSymbol(event.target.value)}>
    {symbols.filter(item => !tradable || item !== "NIFTY50").map(item => <option key={item}>{item}</option>)}</select></label>;
}

export function PageHeading({ title, subtitle, action }: { title: string; subtitle: string; action?: React.ReactNode }) {
  return <div className="page-heading"><div><h1>{title}</h1><p>{subtitle}</p></div>{action}</div>;
}
export function Load({ pending, error }: { pending?: boolean; error?: Error | null }) {
  if (error) return <p className="error inset" role="alert">{error.message}</p>;
  if (pending) return <div className="skeleton" style={{ height: 115 }} aria-label="Loading" />;
  return null;
}
function Change({ change }: { change: number }) {
  return <span className={change < 0 ? "negative movement" : "positive movement"}>{change < 0 ? <ArrowDownRight size={15} /> : <ArrowUpRight size={15} />}{pct(change)}</span>;
}

export function Dashboard({ name, mode, openMarket }: { name: string; mode: string; openMarket: (symbol: string) => void }) {
  const quotes = useQuery({ queryKey: ["markets", mode], queryFn: () => api<Universe>(`/markets?mode=${mode}`) });
  const watch = useQuery({ queryKey: ["watchlist"], queryFn: () => api<string[]>("/watchlist") });
  const wallet = useQuery({ queryKey: ["paper"], queryFn: () => api<Wallet>("/paper") });
  const academy = useQuery({ queryKey: ["academy"], queryFn: () => api<{ lessons: unknown[]; progress: Record<string, { passed: boolean }> }>("/academy") });
  const benchmark = quotes.data?.instruments.find(item => item.symbol === "NIFTY50");
  const [filter, setFilter] = useState("all");
  const markets = quotes.data?.instruments.filter(item => item.symbol !== "NIFTY50") ?? [];
  const list = filter === "watchlist" ? markets.filter(item => watch.data?.includes(item.symbol))
    : filter === "breakouts" ? markets.filter(item => item.breakout) : markets;
  const progress = Object.values(academy.data?.progress ?? {}).filter(item => item.passed).length;
  return <>
    <PageHeading title={`Welcome, ${name}`} subtitle="Your market research and virtual portfolio at a glance."
      action={<Link className="button primary" href="/terminal/pretrade"><Target size={17} /> Analyze before trading</Link>} />
    <div className="metric-grid">
      <article className="panel metric"><div><span>Nifty 50</span><CandlestickChart size={17} /></div><strong>{inr(benchmark?.close)}</strong>{benchmark ? <Change change={benchmark.change} /> : <small>Benchmark unavailable</small>}</article>
      <article className="panel metric"><div><span>Virtual portfolio</span><Activity size={17} /></div><strong>{inr(wallet.data?.equity)}</strong><small>Synthetic close valuation</small></article>
      <article className="panel metric"><div><span>Available cash</span><Coins size={17} /></div><strong>{inr(wallet.data?.cash)}</strong><small>Paper trading balance</small></article>
      <article className="panel metric"><div><span>Academy progress</span><BookOpen size={17} /></div><strong>{progress}<small> / {academy.data?.lessons.length ?? "—"}</small></strong><small>Lessons passed</small></article>
    </div>
    <div className="dashboard-grid">
      <section className="panel"><div className="block-heading"><div><h2>Market overview</h2><p>Daily cash equity observations</p></div><div className="segments" aria-label="Market filters">
        {[["all", "All equities"], ["watchlist", "Watchlist"], ["breakouts", "Breakouts"]].map(([id, label]) => <button key={id} className={filter === id ? "selected" : ""} onClick={() => setFilter(id)}>{label}</button>)}</div></div>
        <Load pending={quotes.isPending} error={quotes.error} />
        {quotes.data && list.length === 0 && <p className="inset muted">{quotes.data.unavailable.length ? quotes.data.unavailable[0].reason : "No instruments match this filter."}</p>}
        {list.length > 0 && <div className="table-scroll"><table><thead><tr><th scope="col">Instrument</th><th scope="col">Close</th><th scope="col">Daily change</th><th scope="col">Regime</th></tr></thead><tbody>
          {list.map(item => <tr key={item.symbol}><td><button className="table-symbol" onClick={() => openMarket(item.symbol)}>{item.symbol}<small>{item.name}</small></button></td><td>{inr(item.close)}</td><td><Change change={item.change} /></td><td><span className="pill">{item.regime}</span></td></tr>)}
        </tbody></table></div>}
        <div className="chart-footer"><span>{mode === "synthetic" ? "Synthetic demo dataset" : "Authorized historical data"}</span><span>{benchmark?.data.as_of ?? "Daily"}</span></div>
      </section>
      <div className="stack">
        <section className="panel inset"><h2>Market heatmap</h2><p className="muted small">Daily movement across available equities</p><div className="heatmap">{markets.map(item => <button key={item.symbol} onClick={() => openMarket(item.symbol)} data-negative={item.change < 0}
          style={{ opacity: Math.min(1, 0.73 + Math.abs(item.change) * 8) }}><strong>{item.symbol}</strong><span>{pct(item.change)}</span></button>)}</div></section>
        <section className="panel inset next-step"><Target size={22} /><h2>Before your next trade</h2><p>Inspect the planned loss, transaction costs and evidence behind a hypothetical position.</p><Link href="/terminal/pretrade" className="text-link">Open pre-trade research <ArrowRight size={15} /></Link></section>
      </div>
    </div>
  </>;
}

const indicatorNames = {
  regime: "Trend regime", rsi14: "RSI (14)", atr14: "ATR (14)", relative_volume: "Relative volume",
  sma20: "SMA (20)", ema12: "EMA (12)", ema26: "EMA (26)", macd_line: "MACD line",
  bollinger_upper: "Bollinger upper", bollinger_lower: "Bollinger lower", support: "Prior 20-session support",
  resistance: "Prior 20-session resistance", volatility: "Annualized volatility", volatility_regime: "Volatility regime",
  rolling_vwap_proxy: "20-session VWAP proxy", relative_strength_20: "Relative strength vs Nifty",
  liquidity_proxy: "Average daily traded value proxy", breakout: "Close above prior resistance",
};

export function Market({ symbol, setSymbol, mode, beginner }: { symbol: string; setSymbol: (value: string) => void; mode: string; beginner: boolean }) {
  const [limit, setLimit] = useState(120);
  const [error, setError] = useState("");
  const client = useQueryClient();
  const result = useQuery({ queryKey: ["stock", symbol, mode, limit], queryFn: () => api<Stock>(`/stocks/${symbol}?mode=${mode}&limit=${limit}`) });
  const watch = useQuery({ queryKey: ["watchlist"], queryFn: () => api<string[]>("/watchlist") });
  const watched = watch.data?.includes(symbol) ?? false;
  const stock = result.data;
  async function toggleWatch() {
    setError("");
    try { client.setQueryData(["watchlist"], await api(`/watchlist/${symbol}`, "PUT", { watched: !watched })); }
    catch (error) { setError((error as Error).message); }
  }
  return <><PageHeading title="Market research" subtitle="Inspect the price history and quantitative context for an instrument."
    action={<Link className="button primary" href="/terminal/pretrade" onClick={() => window.sessionStorage.setItem("qe_selected_symbol", symbol)}><Target size={17} /> Pre-trade research</Link>} />
    <div className="panel controls"><SymbolSelect symbol={symbol} setSymbol={setSymbol} /><button className="button secondary" onClick={toggleWatch}><Star size={16} fill={watched ? "currentColor" : "none"} />{watched ? "Remove from watchlist" : "Add to watchlist"}</button></div>
    {error && <p className="error" role="alert">{error}</p>}<Load pending={result.isPending} error={result.error} />
    {stock && <div className="dashboard-grid"><section className="panel">
      <div className="block-heading"><div><h2>{stock.name}</h2><p>{stock.symbol} · {stock.sector}</p></div>
        <div className="segments" aria-label="Candle range">{[20, 60, 120, 250].map(item => <button className={limit === item ? "selected" : ""} key={item} onClick={() => setLimit(item)}>{item}D</button>)}</div></div>
      <div className="quote-line"><div><strong>{inr(stock.close)}</strong><Change change={stock.change} /></div><span className="pill">{stock.data.kind}</span></div>
      <MarketChart candles={stock.candles} /><div className="chart-footer"><span>{stock.data.source}</span><span>As of {stock.data.as_of}</span></div>
    </section><section className="panel inset"><h2>{beginner ? "Chart signals" : "Technical indicators"}</h2>
      {beginner && <p className="muted small">Relative volume compares the latest session with its recent average. RSI describes recent price momentum.</p>}
      <dl className="stats-list">{Object.entries(indicatorNames).slice(0, beginner ? 6 : undefined).map(([key, label]) => {
        const value = stock.technical[key];
        return <div key={key}><dt>{label}</dt><dd>{typeof value === "number" ? (["volatility", "relative_strength_20"].includes(key) ? pct(value) : number(value)) : typeof value === "boolean" ? (value ? "Yes" : "No") : value ?? "—"}</dd></div>;
      })}</dl><p className="muted small">Company fundamentals, news and sentiment are unavailable from this data source.</p></section></div>}
  </>;
}

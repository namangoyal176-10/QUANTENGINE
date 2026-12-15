"use client";

import { useDeferredValue, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, ArrowDownRight, ArrowRight, ArrowUpRight, BookOpen, Calculator, CandlestickChart, Coins, FlaskConical, Star, Target } from "lucide-react";
import { api, inr, number, pct, type Headline, type Quote, type Stock, type Wallet } from "./api";
import { MarketChart } from "./chart";
import type { Catalogue } from "./data-settings";

type Universe = { instruments: Quote[]; unavailable: { symbol: string; reason: string }[]; kind: string };


export function SymbolSelect({ symbol, setSymbol, tradable = false, mode = "synthetic", label = "Instrument" }: {
  symbol: string; setSymbol: (value: string) => void; tradable?: boolean; mode?: string; label?: string;
}) {
  const [query, setQuery] = useState("");
  const effectiveQuery = useDeferredValue(query);
  const demoOnly = mode === "synthetic";
  const instruments = useQuery({ queryKey: ["catalogue", "select", demoOnly, effectiveQuery],
    queryFn: () => api<Catalogue>(`/market-data/catalogue?q=${encodeURIComponent(effectiveQuery)}&demo_only=${demoOnly}&limit=40`) });
  const list = instruments.data?.items.filter(item => !tradable || item.kind === "equity") ?? [];
  const visibleSymbol = tradable && symbol === "NIFTY50" ? "RELIANCE" : symbol;
  return <div className="stack" style={{ gap: 6 }}>
    {!demoOnly && <label>Search company<input value={query} placeholder="Name, NSE or BSE symbol" onChange={event => setQuery(event.target.value)} /></label>}
    <label>{label}<select value={visibleSymbol} onChange={event => setSymbol(event.target.value)}>
      {!list.some(item => item.symbol === visibleSymbol) && <option value={visibleSymbol}>{visibleSymbol || "Choose an instrument"}</option>}
      {list.map(item => <option key={item.symbol} value={item.symbol}>{item.symbol} · {item.name}</option>)}</select></label>
    {instruments.error && <span className="error">{instruments.error.message}</span>}
    {query && instruments.data?.items.length === 0 && <span className="muted small">No matching instruments.</span>}
  </div>;
}

export function MarketDataRecovery({ error, switchToDemo, retry }: { error: string; switchToDemo: () => void; retry?: () => void }) {
  return <section className="panel inset top-gap"><h2>Market data unavailable</h2><p className="error" role="alert">{error}</p>
    <div className="choice-row"><Link className="button primary" href="/terminal/market-data">Open Market Data Settings</Link>
      <button className="button secondary" onClick={switchToDemo}>Switch to demo data</button>{retry && <button type="button" className="button secondary" onClick={retry}>Retry market data</button>}</div>
  </section>;
}

export function PageHeading({ title, subtitle, action }: { title: string; subtitle: string; action?: React.ReactNode }) {
  return <div className="page-heading"><div><h1>{title}</h1><p>{subtitle}</p></div>{action}</div>;
}
export function Load({ pending, error, retry }: { pending?: boolean; error?: Error | null; retry?: () => void }) {
  if (error) return <div className="inset stack"><p className="error" role="alert">{error.message}</p>
    {retry && <button type="button" className="button secondary" onClick={retry}>Retry</button>}</div>;
  if (pending) return <div className="skeleton" style={{ height: 115 }} aria-label="Loading" />;
  return null;
}
function Change({ change }: { change: number }) {
  return <span className={change < 0 ? "negative movement" : "positive movement"}>{change < 0 ? <ArrowDownRight size={15} /> : <ArrowUpRight size={15} />}{pct(change)}</span>;
}

export function Dashboard({ name, mode, openMarket, switchToDemo }: { name: string; mode?: string; openMarket: (symbol: string) => void; switchToDemo: () => void }) {
  const quotes = useQuery({ queryKey: ["markets", mode], enabled: Boolean(mode), queryFn: () => api<Universe>(`/markets?mode=${mode}`) });
  const [filter, setFilter] = useState("all");
  const watch = useQuery({ queryKey: ["watchlist"], enabled: filter === "watchlist", queryFn: () => api<string[]>("/watchlist") });
  const wallet = useQuery({ queryKey: ["paper"], queryFn: () => api<Wallet>("/paper") });
  const academy = useQuery({ queryKey: ["academy"], queryFn: () => api<{ lessons: unknown[]; progress: Record<string, { passed: boolean }> }>("/academy") });
  const news = useQuery({ queryKey: ["news", "RELIANCE"], enabled: mode === "upstox",
    queryFn: () => api<Headline[]>("/market-news/RELIANCE") });
  const [range, setRange] = useState(60);
  const benchmarkChart = useQuery({ queryKey: ["stock", "NIFTY50", mode, range], enabled: Boolean(mode),
    queryFn: () => api<Stock>(`/stocks/NIFTY50?mode=${mode}&limit=${range}`) });
  const benchmark = quotes.data?.instruments.find(item => item.symbol === "NIFTY50");
  const markets = quotes.data?.instruments.filter(item => item.symbol !== "NIFTY50") ?? [];
  const list = filter === "watchlist" ? markets.filter(item => watch.data?.includes(item.symbol))
    : filter === "breakouts" ? markets.filter(item => item.breakout) : markets;
  const progress = Object.values(academy.data?.progress ?? {}).filter(item => item.passed).length;
  return <>
    <span className="pill dashboard-mode">Professional dashboard</span>
    <PageHeading title={`Welcome, ${name}`} subtitle="Your market research and virtual portfolio at a glance."
      action={<Link className="button primary" href="/terminal/pretrade"><Target size={17} /> Analyze before trading</Link>} />
    <div className="metric-grid">
      <article className="panel metric"><div><span>Nifty 50</span><CandlestickChart size={17} /></div><strong>{inr(benchmark?.close)}</strong>{benchmark ? <Change change={benchmark.change} /> : <small>Benchmark unavailable</small>}</article>
      <article className="panel metric"><div><span>Virtual portfolio</span><Activity size={17} /></div><strong>{inr(wallet.data?.equity)}</strong><small>Synthetic close valuation</small></article>
      <article className="panel metric"><div><span>Available cash</span><Coins size={17} /></div><strong>{inr(wallet.data?.available_cash)}</strong><small>Paper trading balance</small></article>
      <article className="panel metric"><div><span>Academy progress</span><BookOpen size={17} /></div><strong>{progress}<small> / {academy.data?.lessons.length ?? "—"}</small></strong><small>Lessons passed</small></article>
    </div>
    <Load error={wallet.error} retry={() => void wallet.refetch()} />
    <Load error={academy.error} retry={() => void academy.refetch()} />
    <section className="professional-tools" aria-label="Quantitative research tools">
      <Link className="panel professional-tool" href="/terminal/strategies"><FlaskConical size={20} /><span><strong>Strategy Truth Engine</strong><small>Review holdout results, trade counts and costs.</small></span><ArrowRight size={16} /></Link>
      <Link className="panel professional-tool" href="/terminal/planner"><Calculator size={20} /><span><strong>Financial Calculation Auditor</strong><small>Trace position size, costs and expectancy.</small></span><ArrowRight size={16} /></Link>
      <Link className="panel professional-tool" href="/terminal/prediction"><Activity size={20} /><span><strong>Prediction performance</strong><small>Compare calibration and measured model results.</small></span><ArrowRight size={16} /></Link>
    </section>
    <section className="panel" style={{ marginBottom: 16 }}><div className="block-heading"><div><h2>Nifty 50 chart</h2><p>{benchmarkChart.data?.data.source ?? "Daily OHLCV"}</p></div>
      <div className="segments" aria-label="Dashboard chart range">{[20, 60, 120].map(item => <button key={item} className={range === item ? "selected" : ""} onClick={() => setRange(item)}>{item}D</button>)}</div></div>
      <Load pending={benchmarkChart.isLoading} />
      {benchmarkChart.error && <MarketDataRecovery error={benchmarkChart.error.message} retry={() => void benchmarkChart.refetch()} switchToDemo={switchToDemo} />}
      {benchmarkChart.data && <MarketChart candles={benchmarkChart.data.candles} height={245} />}
    </section>
    <div className="dashboard-grid">
      <section className="panel"><div className="block-heading"><div><h2>Market overview</h2><p>Daily cash equity observations</p></div><div className="segments" aria-label="Market filters">
        {[["all", "All equities"], ["watchlist", "Watchlist"], ["breakouts", "Breakouts"]].map(([id, label]) => <button key={id} className={filter === id ? "selected" : ""} onClick={() => setFilter(id)}>{label}</button>)}</div></div>
        <Load pending={quotes.isLoading} error={quotes.error} retry={() => void quotes.refetch()} />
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
    <div className="dashboard-grid form-grid top-gap">
      <section className="panel inset"><h2>Portfolio and recent fills</h2>
        <p>Realized {inr(wallet.data?.realized)} · Unrealized {inr(wallet.data?.unrealized)}</p>
        <p className="muted">{wallet.data?.holdings.length ? wallet.data.holdings.map(item => `${item.symbol} × ${item.shares}`).join(" · ") : "No holdings yet."}</p>
        {wallet.data?.fills.slice(0, 4).map(item => <p key={item.key}>{item.side === "buy" ? "Bought" : "Sold"} {item.shares} {item.symbol} at {inr(item.price)}</p>)}
        <Link className="text-link" href="/terminal/paper">Open paper wallet <ArrowRight size={15} /></Link>
      </section>
      <section className="panel inset"><h2>Research opportunities</h2>
        <p>{markets.filter(item => item.breakout).length} breakouts in the selected data. Independent validation is required before recommending a strategy.</p>
        {mode === "upstox" ? <><h3>Latest Reliance headlines</h3><Load pending={news.isPending} error={news.error} retry={() => void news.refetch()} />
          {news.data?.slice(0, 3).map(item => <p key={item.url}><a className="text-link" href={item.url} target="_blank" rel="noreferrer">{item.title}</a></p>)}
          {news.data?.length === 0 && <p className="muted small">No recent provider stories.</p>}</> : <p className="muted small">A market news feed is unavailable for this data source.</p>}
        <Link className="text-link" href="/terminal/scanner">Open scanner <ArrowRight size={15} /></Link>
        <br /><Link className="text-link" href="/terminal/strategies">Compare research strategies <ArrowRight size={15} /></Link>
      </section>
    </div>
  </>;
}

const indicatorNames = {
  regime: "Trend regime", rsi14: "RSI (14)", atr14: "ATR (14)", relative_volume: "Relative volume",
  sma20: "SMA (20)", ema12: "EMA (12)", ema26: "EMA (26)", macd_line: "MACD line",
  bollinger_upper: "Bollinger upper", bollinger_lower: "Bollinger lower", support: "Prior 20-session support",
  resistance: "Prior 20-session resistance", volatility: "Annualized volatility", volatility_regime: "Volatility regime",
  rolling_vwap_proxy: "20-session VWAP proxy", relative_strength_20: "Relative strength vs Nifty",
  adx14: "ADX (14)", stochastic_k: "Stochastic %K", stochastic_d: "Stochastic %D",
  macd_signal: "MACD signal", macd_histogram: "MACD histogram", liquidity_regime: "Liquidity regime",
  momentum_20: "20-session momentum", sector_relative_strength_20: "20-session relative return vs sector", sector_benchmark: "Sector benchmark",
  liquidity_proxy: "Average daily traded value proxy", breakout: "Close above prior resistance",
};

export function Market({ symbol, setSymbol, mode, beginner, switchToDemo }: { symbol: string; setSymbol: (value: string) => void; mode: string; beginner: boolean; switchToDemo: () => void }) {
  const [limit, setLimit] = useState(120);
  const [comparison, setComparison] = useState("");
  const [chartPeriod, setPeriod] = useState("daily");
  const period = mode !== "upstox" && ["15m", "1h"].includes(chartPeriod) ? "daily" : chartPeriod;
  const [error, setError] = useState("");
  const client = useQueryClient();
  const result = useQuery({ queryKey: ["stock", symbol, mode, limit, period], refetchInterval: mode === "upstox" && period === "daily" ? 15000 : false, queryFn: () => api<Stock>(`/stocks/${encodeURIComponent(symbol)}?mode=${mode}&limit=${limit}&period=${period}`) });
  const watch = useQuery({ queryKey: ["watchlist"], queryFn: () => api<string[]>("/watchlist") });
  const watched = watch.data?.includes(symbol) ?? false;
  const quote = useQuery({ queryKey: ["broker-quote", symbol], enabled: mode === "upstox", refetchInterval: mode === "upstox" ? 15000 : false,
    queryFn: () => api<{ price: number; as_of: string; volume?: number | null; source: string; classification?: string }>(`/stocks/${encodeURIComponent(symbol)}/quote`) });
  const [showEvents, setShowEvents] = useState(false);
  const events = useQuery({ queryKey: ["market-events", symbol], enabled: mode === "upstox" && showEvents,
    queryFn: () => api<{ actions: { name: string; date: string; ratio: string | null }[] | null;
      holidays: { date: string; description: string }[] | null; errors: string[] }>(`/market-data/events/${encodeURIComponent(symbol)}`) });
  const stock = result.data;
  const compare = useQuery({ queryKey: ["compare-instrument", comparison, mode], enabled: Boolean(comparison && comparison !== symbol),
    queryFn: () => api<Stock>(`/stocks/${encodeURIComponent(comparison)}?mode=${mode}&limit=20`) });
  async function toggleWatch() {
    setError("");
    try { client.setQueryData(["watchlist"], await api(`/watchlist/${symbol}`, "PUT", { watched: !watched })); }
    catch (error) { setError((error as Error).message); }
  }
  return <><PageHeading title="Market research" subtitle="Inspect the price history and quantitative context for an instrument."
    action={<Link className="button primary" href="/terminal/pretrade" onClick={() => window.sessionStorage.setItem("qe_selected_symbol", symbol)}><Target size={17} /> Pre-trade research</Link>} />
    <div className="panel controls"><SymbolSelect symbol={symbol} setSymbol={setSymbol} mode={mode} />
      <label>Candle timeframe<select value={period} onChange={event => setPeriod(event.target.value)}><option value="daily">Daily</option><option value="weekly">Weekly</option><option value="monthly">Monthly</option>{mode === "upstox" && <><option value="15m">15 minutes</option><option value="1h">1 hour</option></>}</select></label>
      <button className="button secondary" onClick={toggleWatch}><Star size={16} fill={watched ? "currentColor" : "none"} />{watched ? "Remove from watchlist" : "Add to watchlist"}</button></div>
    {mode === "upstox" && <section className="panel inset top-gap"><h2>Latest provider quote</h2><Load pending={quote.isPending} error={quote.error} />
      {quote.data && <p>{inr(quote.data.price)} · Last trade {new Date(quote.data.as_of).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", timeZoneName: "short" })} · {quote.data.source} · {quote.data.classification ?? "provider snapshot"}{quote.data.volume != null && ` · Session volume ${number(quote.data.volume)}`}</p>}
      <button className="button secondary" onClick={() => void quote.refetch()}>Refresh quote</button></section>}
    {mode === "upstox" && <section className="panel inset top-gap"><button className="button secondary" onClick={() => setShowEvents(value => !value)}>{showEvents ? "Hide" : "Show"} corporate actions and holidays</button>
      {showEvents && <><Load pending={events.isPending} error={events.error} />{events.data?.errors.map(item => <p className="muted" key={item}>{item}</p>)}
        <dl className="stats-list">{events.data?.actions?.slice(0, 8).map((event, index) => <div key={index}><dt>{event.name}</dt><dd>{event.date} {event.ratio}</dd></div>)}</dl>
        <details><summary>Provider holiday calendar</summary><dl className="stats-list">{events.data?.holidays?.map((day, index) => <div key={index}><dt>{day.description}</dt><dd>{day.date}</dd></div>)}</dl></details>
        <p className="muted small">Provider events are context. They do not automatically adjust the price series.</p></>}</section>}
    {error && <p className="error" role="alert">{error}</p>}<Load pending={result.isPending} />{result.error && <MarketDataRecovery error={result.error.message} retry={() => void result.refetch()} switchToDemo={switchToDemo} />}
    {stock && <div className="dashboard-grid"><section className="panel">
      <div className="block-heading"><div><h2>{stock.name}</h2><p>{stock.symbol} · {stock.sector} · {stock.data.freshness}</p></div>
        <div className="segments" aria-label="Candle range">{[20, 60, 120, 250].map(item => <button className={limit === item ? "selected" : ""} key={item} onClick={() => setLimit(item)}>{item}{period === "daily" ? "D" : period === "weekly" ? "W" : period === "monthly" ? "M" : " bars"}</button>)}</div></div>
      <div className="quote-line"><div><strong>{inr(stock.close)}</strong><Change change={stock.change} /></div><span className="pill">{stock.data.kind}</span></div>
      <MarketChart candles={stock.candles} simple={beginner} label={beginner ? `${period === "daily" ? "Daily" : period} candlestick chart` : period === "daily" ? undefined : `${period} candlestick and volume chart`} />
      {stock.partial_candle && <p className="inset muted small">The latest daily candle and indicators are provisional · {stock.partial_candle.classification} · {new Date(stock.partial_candle.as_of).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", timeZoneName: "short" })}</p>}
      {period !== "daily" && <p className="inset muted small">The latest chart bucket may be partial. Technical indicators use completed daily candles.</p>}<div className="chart-footer"><span>{stock.data.source}</span><span>As of {stock.data.as_of}</span></div>
    </section><section className="panel inset"><h2>{beginner ? "Chart signals" : "Technical indicators"}</h2>
      {beginner && <p className="muted small">Each candle shows where a session opened and closed, and the highest and lowest prices it reached. RSI measures price momentum. ATR estimates a typical day’s range. Relative volume compares shares traded with their recent average.</p>}
      <dl className="stats-list">{Object.entries(indicatorNames).slice(0, beginner ? 6 : undefined).map(([key, label]) => {
        const value = stock.technical[key];
        return <div key={key}><dt>{label}</dt><dd>{typeof value === "number" ? (["volatility", "relative_strength_20", "sector_relative_strength_20", "momentum_20"].includes(key) ? pct(value) : number(value)) : typeof value === "boolean" ? (value ? "Yes" : "No") : value ?? "—"}</dd></div>;
      })}</dl>
      {stock.practice_signal && <div className="top-gap"><h3>Simulated rule signal · {stock.practice_signal.direction}</h3>
        <p className="muted small">{stock.practice_signal.reason} This educational rule uses simulated prices.</p></div>}
      <h3>Historical close-to-close returns</h3><dl className="stats-list">{Object.entries(stock.returns ?? {}).map(([days, value]) => <div key={days}><dt>{days} sessions</dt><dd>{pct(value)}</dd></div>)}</dl>
      <p className="muted small">When the source provides fundamentals or news, open Pre-trade research to include the available evidence in the report.</p></section></div>}
    {stock && <section className="panel inset top-gap stack"><h2>Compare instruments</h2>
      <SymbolSelect symbol={comparison} setSymbol={setComparison} mode={mode} label="Comparison instrument" />
      {comparison && <button type="button" className="button secondary" onClick={() => setComparison("")}>Clear comparison</button>}
      {comparison === symbol && <p className="muted">Choose a different instrument to compare.</p>}
      {comparison && comparison !== symbol && <Load pending={compare.isPending} error={compare.error} />}
      {compare.data && comparison !== symbol && <><p className="small muted">Close-to-close returns over each instrument’s completed daily observations, before fees.</p>
        <div className="table-scroll"><table><thead><tr><th>Instrument</th><th>Source date</th><th>5 sessions</th><th>20 sessions</th><th>60 sessions</th></tr></thead>
          <tbody>{[stock, compare.data].map(item => <tr key={item.symbol}><th scope="row">{item.symbol}</th><td>{item.data.as_of}</td>
            {[5, 20, 60].map(n => <td key={n}>{pct(item.returns?.[String(n)])}</td>)}</tr>)}</tbody></table></div>
        {stock.data.as_of !== compare.data.data.as_of && <p className="small muted">The source dates differ. Relative returns may reflect different market sessions.</p>}
      </>}
    </section>}
  </>;
}

type Scan = { candidates: (Quote & { reasons: string[]; liquidity: number | null; horizon_risk: number | null })[]; unavailable: Universe["unavailable"]; validation: string };
const conditions = { all: "All equities", breakout: "Breakout", momentum: "Momentum", "unusual-volume": "Unusual volume",
  downtrend: "Downtrend", exit: "Potential long invalidation", "high-volatility": "High volatility", reversal: "Trend reversal",
  "relative-strength": "Relative strength", validated: "Validated strategies" };
export function Scanner({ mode, openMarket }: { mode: string; openMarket: (symbol: string) => void }) {
  const [condition, setCondition] = useState("all");
  const [sector, setSector] = useState("");
  const [order, setOrder] = useState("change");
  const [horizon, setHorizon] = useState("5");
  const [regime, setRegime] = useState("all");
  const [liquidity, setLiquidity] = useState("0");
  const [risk, setRisk] = useState("100");
  const [watchedOnly, setWatchedOnly] = useState(false);
  const [company, setCompany] = useState("");
  const matched = useDeferredValue(company);
  const watch = useQuery({ queryKey: ["watchlist"], queryFn: () => api<string[]>("/watchlist") });
  const scan = useQuery({ queryKey: ["scan", mode, condition, sector, order, horizon, regime, liquidity, risk, matched],
    queryFn: () => api<Scan>(`/scanner?${new URLSearchParams({ mode, condition, sector, order_by: order, horizon, regime, min_liquidity: liquidity, max_risk: risk, company: matched })}`) });
  const candidates = scan.data?.candidates.filter(item => !watchedOnly || watch.data?.includes(item.symbol)) ?? [];
  return <><PageHeading title="Opportunity scanner" subtitle={mode === "upstox" ? "Scan the demo symbol universe and your watchlist using private provider data, or enter an exact catalogue symbol." : "Filter observed price, trend and volume conditions across available price histories."} />
    <div className="panel controls">
      <label>Company symbol<input value={company} maxLength={20} onChange={event => setCompany(event.target.value)} /></label>
      <label>Condition<select value={condition} onChange={event => setCondition(event.target.value)}>{Object.entries(conditions).map(([key,label]) => <option value={key} key={key}>{label}</option>)}</select></label>
      <label>Sector<select value={sector} onChange={event => setSector(event.target.value)}><option value="">All sectors</option>{["Automotive","Banking","Consumer staples","Energy","Technology","Telecom"].map(item => <option key={item}>{item}</option>)}</select></label>
      <label>Sort by<select value={order} onChange={event => setOrder(event.target.value)}><option value="change">Daily change</option><option value="relative_volume">Relative volume</option><option value="volatility">Volatility</option><option value="symbol">Symbol</option></select></label>
      <label>Risk horizon<select value={horizon} onChange={event => setHorizon(event.target.value)}>{["1","5","20"].map(item => <option key={item} value={item}>{item} sessions</option>)}</select></label>
      <label>Market regime<select value={regime} onChange={event => setRegime(event.target.value)}><option value="all">Any regime</option>{["Bullish","Bearish","Sideways"].map(item => <option key={item}>{item}</option>)}</select></label>
      <label>Minimum traded value<select value={liquidity} onChange={event => setLiquidity(event.target.value)}><option value="0">Any liquidity</option><option value="10000000">₹1 crore / day</option><option value="100000000">₹10 crore / day</option><option value="500000000">₹50 crore / day</option></select></label>
      <label>Max horizon volatility<select value={risk} onChange={event => setRisk(event.target.value)}><option value="100">Any level</option><option value="2">2%</option><option value="5">5%</option><option value="10">10%</option></select></label>
      <label className="checkbox"><input type="checkbox" checked={watchedOnly} onChange={event => setWatchedOnly(event.target.checked)} /> My watchlist only</label>
    </div>
    <section className="panel"><div className="block-heading"><div><h2>Research observations</h2><p>{scan.data?.validation ?? "Causal daily data"}</p></div><span className="pill">{mode}</span></div>
      <Load pending={scan.isPending} error={scan.error} />
      {scan.data && (candidates.length ? <div className="table-scroll"><table><thead><tr>{["Symbol","Close","Daily change","Regime","Relative volume","Horizon volatility","Traded value proxy","Why it appears","As of"].map(heading => <th key={heading}>{heading}</th>)}</tr></thead>
        <tbody>{candidates.map(item => <tr key={item.symbol}><td><button className="table-symbol" onClick={() => openMarket(item.symbol)}>{item.symbol}<small>{item.name}</small></button></td>
          <td>{inr(item.close)}</td><td><Change change={item.change} /></td><td>{item.regime}</td><td>{number(item.relative_volume)}</td><td>{pct(item.horizon_risk)}</td><td>{inr(item.liquidity)}</td><td>{item.reasons.join(" · ")}</td><td>{item.data.as_of}</td></tr>)}</tbody></table></div>
        : <p className="inset muted">{scan.data.unavailable.length ? scan.data.unavailable[0].reason : "No equities match these conditions."}</p>)}
    </section>
  </>;
}

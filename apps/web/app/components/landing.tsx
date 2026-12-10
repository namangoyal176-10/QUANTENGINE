"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDownRight, ArrowRight, BookOpen, CandlestickChart, FlaskConical, Layers3, ShieldCheck, Target, Wallet } from "lucide-react";
import { api, ApiError, inr, pct, type Session, type Stock } from "./api";
import { MarketChart } from "./chart";
import { Brand } from "./brand";
import { authPath, dashboardPath, type WorkspaceMode } from "./navigation";

export function DemoButton({ label = "Explore demo", destination = "/terminal", mode, secondary = false }: { label?: string; destination?: string; mode?: WorkspaceMode; secondary?: boolean }) {
  const router = useRouter();
  const client = useQueryClient();
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  async function open() {
    setStatus(""); setBusy(true);
    try {
      const session = await api<Session>("/auth/demo", "POST", mode ? { mode } : undefined);
      window.sessionStorage.setItem("qe_research_mode", "synthetic");
      window.sessionStorage.setItem("qe_selected_symbol", "RELIANCE");
      client.clear();
      client.setQueryData(["session"], session);
      router.push(destination);
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) router.push(destination);
      else setStatus(error instanceof Error ? error.message : "Demo could not open");
    } finally { setBusy(false); }
  }
  return <div><button className={`button ${secondary ? "secondary" : "primary"}`} disabled={busy} aria-busy={busy} onClick={open}>{busy ? "Opening…" : label}<ArrowRight size={17} /></button>
    {status && <p role="alert" className="error">{status}</p>}</div>;
}

function ModeCard({ mode }: { mode: WorkspaceMode }) {
  const router = useRouter();
  const client = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const beginner = mode === "beginner";
  const title = beginner ? "Beginner Mode" : "Professional Mode";
  const action = beginner ? "Start Learning" : "Open Trading Terminal";
  const destination = dashboardPath(mode);
  const Icon = beginner ? BookOpen : CandlestickChart;

  async function choose() {
    setBusy(true); setError("");
    try {
      const session = await api<Session>("/auth/mode", "PUT", { mode });
      client.setQueryData(["session"], session);
      router.push(destination);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) router.push(authPath("register", destination, mode));
      else setError(failure instanceof Error ? failure.message : "Unable to open the workspace.");
    } finally {
      setBusy(false);
    }
  }

  return <article className="panel mode-card">
    <button type="button" className="feature mode-card-main" aria-label={action} aria-busy={busy} disabled={busy} onClick={choose}>
      <Icon size={23} aria-hidden="true" />
      <span className="mode-card-title">{title}</span>
      <span className="mode-card-copy">{beginner
        ? "Follow a learning roadmap, read charts in everyday language and practice with a virtual wallet."
        : "Open quantitative research, model validation, portfolio analytics and strategy backtesting."}</span>
      <span className="button primary">{busy ? "Opening workspace…" : action}<ArrowRight size={17} /></span>
    </button>
    <div className="mode-card-guest">
      <DemoButton secondary mode={mode} destination={destination} label={beginner ? "Try Beginner Demo" : "Try Professional Demo"} />
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  </article>;
}

const capabilities = [
  { icon: CandlestickChart, title: "Market intelligence", section: "markets", action: "Open Market Analysis", body: "Explore candle history, market regimes and technical indicators with the source in view." },
  { icon: Target, title: "Pre-trade intelligence", section: "pretrade", action: "Analyze a Trade", body: "Test your entry, stop, costs and position size before you commit to a hypothetical decision." },
  { icon: FlaskConical, title: "Strategy verification", section: "strategies", action: "Compare Strategies", body: "Compare rules against a chronological holdout and see where evidence falls short." },
  { icon: BookOpen, title: "Trading Academy", section: "academy", action: "Browse Lessons", body: "Build market fluency through short lessons, exercises and scored quizzes." },
  { icon: Wallet, title: "Paper trading", section: "paper", action: "Open Paper Trading", body: "Practice with ₹1,00,000 in virtual cash and reconcile every simulated fill." },
  { icon: Layers3, title: "Model evaluation", section: "prediction", action: "Review Models", body: "Inspect calibration, Brier scores and baseline comparisons by forecast horizon." },
];

export function Landing() {
  const [range, setRange] = useState(60);
  const query = useQuery({ queryKey: ["landing", range], queryFn: () => api<Stock>(`/stocks/NIFTY50?limit=${range}`) });
  const stock = query.data;
  return <main>
    <header className="public-header"><div className="public-nav"><Brand />
      <nav aria-label="Main"><a href="#features">Platform</a><Link href="/methodology">Methodology</Link></nav>
      <div className="nav-actions"><Link className="text-link" href="/login">Sign in</Link><Link className="button secondary" href="/register">Create account</Link></div>
    </div></header>
    <section className="hero">
      <div className="hero-copy"><div className="eyebrow"><span className="status-dot" /> Quantitative market research</div>
        <h1>Understand the market <em>before you enter it.</em></h1>
        <p>Research Indian equities, verify trading strategies and practice decisions in a single quantitative workspace.</p>
        <div className="hero-actions"><DemoButton /><a className="button quiet" href="#features">Explore the platform <ArrowDownRight size={17} /></a></div>
        <div className="hero-note"><ShieldCheck size={15} /> Education, research and simulated execution</div>
      </div>
      <div className="hero-visual panel">
        <div className="panel-header"><div className="instrument-mark"><CandlestickChart size={18} /></div><div><strong>Nifty 50</strong><div className="muted small">NSE benchmark · Daily candles</div></div><span className="pill">Synthetic data</span></div>
        <div className="quote-line"><div><strong>{inr(stock?.close)}</strong><span className={Number(stock?.change) < 0 ? "negative" : "positive"}>{pct(stock?.change)}</span></div>
          <div className="segments" aria-label="Chart range">{[20, 60, 120].map(size => <button key={size} className={range === size ? "selected" : ""} onClick={() => setRange(size)}>{size}D</button>)}</div>
        </div>
        {query.error && <p className="error inset" role="alert">{query.error.message}</p>}
        {query.isPending && <div className="skeleton" style={{ height: 285 }} />}
        {stock && <MarketChart candles={stock.candles} height={285} />}
        <div className="chart-footer"><span><span className="status-dot" /> Deterministic demo series</span><span>{stock?.data.as_of ?? "Daily OHLCV"}</span></div>
      </div>
    </section>
    <section className="feature-section" id="features"><div className="section-title"><p className="eyebrow">THE PLATFORM</p><h2>A workspace for the whole research process</h2></div>
      <div className="feature-grid">{capabilities.map(({ icon: Icon, title, body, section, action }) => <Link className="panel feature feature-link" key={title} href={`/terminal/${section}`}><Icon size={21} /><h3>{title}</h3><p>{body}</p><span className="feature-action">{action} <ArrowRight size={15} /></span></Link>)}</div>
    </section>
    <section className="feature-section mode-section" aria-label="Workspace modes"><ModeCard mode="beginner" /><ModeCard mode="professional" /></section>
    <footer className="footer"><Brand /><span>© 2026 QuantEngine AI</span><nav aria-label="Information"><Link href="/about">About</Link><Link href="/methodology">Methodology</Link><Link href="/privacy">Privacy</Link><Link href="/risk">Risk disclosures</Link></nav></footer>
  </main>;
}

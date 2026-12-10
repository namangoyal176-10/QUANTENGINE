"use client";

import { Activity, ArrowLeftRight, ArrowRight, Bell, BookOpen, CandlestickChart, ChevronDown, CircleHelp, Command, FlaskConical, LayoutDashboard, ListChecks, LogOut, Menu, MessageSquareText, PanelLeftClose, PlayCircle, Search, ScanLine, Settings, ShieldCheck, SlidersHorizontal, Target, Wallet, X, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, ApiError, type Session } from "./api";
import { Brand } from "./brand";
import { DemoButton } from "./landing";
import { DataSettings, type Catalogue } from "./data-settings";
import { Dashboard, Market, Scanner } from "./market";
import { Planner, Prediction, StrategyLab } from "./research";
import { Academy, Journal, Paper, Replay, SettingsPage } from "./workspace";
import { Exchange, Mentor, Optimizer, PortfolioRisk } from "./tools";

const nav: { label: string; items: [string, string, LucideIcon][] }[] = [
  { label: "Workspace", items: [
    ["overview", "Dashboard", LayoutDashboard], ["market-data", "Market Data Settings", Settings], ["markets", "Market Analysis", CandlestickChart], ["scanner", "Opportunity scanner", ScanLine], ["pretrade", "Pre-trade intelligence", Target], ["planner", "Trade planner", ListChecks],
  ] },
  { label: "Research", items: [
    ["strategies", "Trading Strategies", FlaskConical], ["optimization", "Strategy optimizer", SlidersHorizontal], ["backtesting", "Backtesting", Activity], ["prediction", "AI Predictions", Activity], ["academy", "Trading academy", BookOpen], ["mentor", "Trading mentor", MessageSquareText],
  ] },
  { label: "Simulation", items: [
    ["paper", "Paper trading", Wallet], ["replay", "Market replay", PlayCircle], ["exchange", "Synthetic exchange", ArrowLeftRight], ["risk", "Portfolio", ShieldCheck], ["journal", "Trading journal", BookOpen], ["settings", "Settings", Settings],
  ] },
];
const sections = nav.flatMap(group => group.items);
export const titleOf = (page: string) => sections.find(item => item[0] === page)?.[1] ?? "Overview";

export function Terminal({ page }: { page: string }) {
  const client = useQueryClient();
  const router = useRouter();
  const session = useQuery({ queryKey: ["session"], queryFn: () => api<Session>("/auth/me") });
  const integrations = useQuery({ queryKey: ["market-integrations"], enabled: Boolean(session.data && !session.data.demo),
    queryFn: () => api<{ upstox: boolean }>("/market-integrations") });
  const [symbol, setSymbol] = useState("RELIANCE");
  const [mode, setMode] = useState("synthetic");
  const [preferencesReady, setPreferencesReady] = useState(false);
  const [palette, setPalette] = useState(false);
  const [notice, setNotice] = useState(false);
  const [sidebar, setSidebar] = useState(false);
  const [compact, setCompact] = useState(false);
  const [search, setSearch] = useState("");
  const [logoutError, setLogoutError] = useState("");
  const instruments = useQuery({ queryKey: ["catalogue", "palette", search, mode], enabled: palette,
    queryFn: () => api<Catalogue>(`/market-data/catalogue?q=${encodeURIComponent(search)}&limit=20&demo_only=${mode === "synthetic"}`) });
  useEffect(() => {
    function keyboard(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault(); setPalette(open => !open);
      }
      if (event.key === "Escape") { setPalette(false); setNotice(false); setSidebar(false); }
    }
    window.addEventListener("keydown", keyboard);
    return () => window.removeEventListener("keydown", keyboard);
  }, []);
  function chooseSymbol(next: string) {
    setSymbol(next);
    window.sessionStorage.setItem("qe_selected_symbol", next);
  }
  function openMarket(next: string) {
    chooseSymbol(next);
    setPalette(false);
    if (page !== "pretrade" && page !== "planner") router.push("/terminal/markets");
  }
  useEffect(() => {
    const existing = window.sessionStorage.getItem("qe_selected_symbol");
    const rememberedMode = window.sessionStorage.getItem("qe_research_mode");
    queueMicrotask(() => {
      if (existing) setSymbol(existing);
      setPreferencesReady(true);
      if (rememberedMode && ["historical", "upstox", "synthetic"].includes(rememberedMode)) setMode(rememberedMode);
    });
  }, [page]);
  async function logOut() {
    setLogoutError("");
    try {
      await api("/auth/logout", "POST"); client.clear(); router.push("/");
    } catch (error) { setLogoutError(String(error instanceof Error ? error.message : error)); }
  }
  if (session.isPending || !preferencesReady) return <main className="auth-wrap"><Brand /><div className="panel auth-card"><h1>Opening workspace</h1><div className="skeleton" style={{ height: 90 }} /></div></main>;
  if (!session.data) return <main className="auth-wrap"><Brand /><div className="panel auth-card"><h1>{session.error instanceof ApiError && session.error.status === 401 ? "Open a workspace" : "Workspace unavailable"}</h1>
    <p className="muted">{session.error instanceof ApiError && session.error.status === 401 ? "Explore the demo or sign in to access your saved research and simulations." : session.error?.message}</p>
    <DemoButton destination={page === "overview" ? "/terminal" : `/terminal/${page}`} /><Link className="text-link" href="/login">Sign in <ArrowRight size={15} /></Link></div></main>;
  const user = session.data;
  const selected = user.profile.mode ?? "beginner";
  const name = user.profile.name ?? user.email?.split("@")[0] ?? "Analyst";
  const activeMode = mode;
  function chooseMode(next: string) { setMode(next); window.sessionStorage.setItem("qe_research_mode", next); }
  function switchToDemo() {
    chooseMode("synthetic");
    if (mode !== "synthetic") chooseSymbol("RELIANCE");
  }
  const research = { symbol, mode: activeMode };
  return <div className={`shell ${compact ? "compact" : ""}`}>
    {sidebar && <button className="mobile-overlay" aria-label="Close menu" onClick={() => setSidebar(false)} />}
    <aside inert={palette} className={`sidebar ${sidebar ? "shown" : ""}`}>
      <div className="sidebar-brand"><Brand /><button className="icon-button desktop-only" aria-label={compact ? "Expand menu" : "Collapse menu"} onClick={() => setCompact(value => !value)}><PanelLeftClose size={17} /></button></div>
      <div className="workspace-status"><span className="workspace-icon"><Activity size={16} /></span><div><strong>{user.demo ? "Demo workspace" : "Research workspace"}</strong><span>{selected === "beginner" ? "Beginner" : "Professional"} mode</span></div></div>
      <nav aria-label="Workspace">{nav.map(group => <div className="nav-group" key={group.label}><span className="nav-label">{group.label}</span>
        {group.items.map(([url, label, Icon]) => <Link key={url} href={url === "overview" ? "/terminal" : `/terminal/${url}`} title={label} aria-current={url === page ? "page" : undefined} onClick={() => setSidebar(false)}><Icon size={17} /><span>{label}</span></Link>)}</div>)}</nav>
      <div className="sidebar-foot"><Link href="/methodology"><CircleHelp size={17} /><span>Methodology</span></Link><button onClick={logOut}><LogOut size={17} /><span>Sign out</span></button>{logoutError && <p className="error" role="alert">{logoutError}</p>}</div>
    </aside>
    <div className="terminal" inert={palette}>
      <header className="terminal-top"><div className="breadcrumb"><button className="icon-button mobile-only" aria-label="Open menu" onClick={() => setSidebar(true)}><Menu size={20} /></button><span>Workspace</span><span>/</span><strong>{titleOf(page)}</strong></div>
        <div className="top-actions"><button className="search-control" aria-label="Search symbols" onClick={() => setPalette(true)}><Search size={16} /><span>Search symbols</span><kbd><Command size={11} /> K</kbd></button>
        <button className="icon-button" aria-label="Notifications" aria-expanded={notice} onClick={() => setNotice(value => !value)}><Bell size={18} /></button>
        <Link className="avatar" title="Account settings" aria-label="Account settings" href="/terminal/settings">{name.slice(0, 2).toUpperCase()}</Link></div>
      </header>
      {notice && <section className="panel notification"><div className="row"><h3>Notifications</h3><button className="icon-button" aria-label="Close notifications" onClick={() => setNotice(false)}><X size={17} /></button></div><p className="muted">Automated alerts are unavailable in this build. Paper fills appear in the trading journal.</p><Link href="/terminal/journal" className="text-link" onClick={() => setNotice(false)}>Open journal <ArrowRight size={14} /></Link></section>}
      <main className="terminal-main">
        <div className="context-bar"><span><span className="status-dot" /> {user.demo ? "ISOLATED DEMO" : "RESEARCH WORKSPACE"}</span><label>Research data <span className="select-icon"><select aria-label="Research data" value={activeMode} onChange={event => chooseMode(event.target.value)}><option value="synthetic">Synthetic demonstration</option><option value="historical">Authorized historical CSV</option><option value="upstox">Private Upstox{integrations.data?.upstox ? "" : " (setup required)"}</option></select><ChevronDown size={13} /></span></label></div>
        {page === "overview" && <Dashboard name={name} mode={activeMode} openMarket={openMarket} />}
        {page === "scanner" && <Scanner mode={activeMode} openMarket={openMarket} />}
        {page === "market-data" && <DataSettings {...research} setSymbol={chooseSymbol} setMode={chooseMode} openMarket={openMarket} workspaceId={user.workspace_id} />}
        {page === "markets" && <Market {...research} switchToDemo={switchToDemo} setSymbol={chooseSymbol} beginner={selected === "beginner"} />}
        {page === "pretrade" && <Planner {...research} setSymbol={chooseSymbol} pretrade />}
        {page === "planner" && <Planner {...research} setSymbol={chooseSymbol} />}
        {(page === "strategies" || page === "backtesting") && <StrategyLab {...research} setSymbol={chooseSymbol} />}
        {page === "prediction" && <Prediction {...research} setSymbol={chooseSymbol} />}
        {page === "academy" && <Academy />}
        {page === "paper" && <Paper symbol={symbol} setSymbol={chooseSymbol} />}
        {page === "replay" && <Replay symbol={symbol} setSymbol={chooseSymbol} />}
        {page === "journal" && <Journal />}
        {page === "exchange" && <Exchange />}
        {page === "optimization" && <Optimizer {...research} setSymbol={chooseSymbol} />}
        {page === "risk" && <PortfolioRisk />}
        {page === "mentor" && <Mentor />}
        {page === "settings" && <SettingsPage session={user} />}
        <footer className="terminal-footer"><span>QuantEngine AI · Research and simulation</span><Link href="/risk">Risk disclosures <ArrowRight size={13} /></Link></footer>
      </main>
    </div>
    {palette && <div className="modal-backdrop" onClick={() => setPalette(false)}><section className="panel palette" role="dialog" aria-modal="true" aria-label="Search symbols and pages" onClick={event => event.stopPropagation()}>
      <div className="palette-search"><Search size={20} /><input autoFocus placeholder="Search symbols or pages…" value={search} onChange={event => setSearch(event.target.value)} onKeyDown={event => { if (event.key === "Enter" && instruments.data?.items[0]) openMarket(instruments.data.items[0].symbol); }} /><button className="icon-button" aria-label="Close search" onClick={() => setPalette(false)}><X size={19} /></button></div>
      <div className="palette-items"><p className="nav-label">Instruments</p>{instruments.data?.items.map(item => <button key={item.symbol} onClick={() => openMarket(item.symbol)}><span><strong>{item.symbol}</strong> <small>{item.name}</small></span><ArrowRight size={15} /></button>)}{instruments.data?.items.length === 0 && <p className="muted inset">No matching symbols.</p>}
      <p className="nav-label">Pages</p>{sections.filter(([,label]) => label.toLowerCase().includes(search.toLowerCase())).map(([url, label, Icon]) => <Link key={url} href={`/terminal/${url}`} onClick={() => setPalette(false)}><span><Icon size={16} /> {label}</span><ArrowRight size={15} /></Link>)}</div>
    </section></div>}
  </div>;
}

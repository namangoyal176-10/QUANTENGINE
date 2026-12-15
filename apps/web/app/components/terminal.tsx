"use client";

import { Activity, ArrowLeftRight, ArrowRight, Bell, BookOpen, CandlestickChart, ChevronDown, CircleHelp, Command, FlaskConical, LayoutDashboard, ListChecks, LogOut, Menu, MessageSquareText, PanelLeftClose, PlayCircle, Search, ScanLine, Settings, ShieldCheck, SlidersHorizontal, Target, Wallet, X, type LucideIcon } from "lucide-react";
import Link from "next/link";
import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api, ApiError, type Session } from "./api";
import { dashboardPath, workspaceMode, type WorkspaceMode } from "./navigation";
import { Brand } from "./brand";
import { endBrowserSession } from "./session-boundary";
import type { Catalogue } from "./data-settings";
import { useLiveMarket } from "./live-market-query";
import { WorkspaceSkeleton } from "./workspace-skeleton";

const BeginnerDashboard = dynamic(() => import("./beginner").then(m => m.BeginnerDashboard), { loading: WorkspaceSkeleton });
const GettingStarted = dynamic(() => import("./beginner").then(m => m.GettingStarted), { loading: WorkspaceSkeleton });
const DataSettings = dynamic(() => import("./data-settings").then(m => m.DataSettings), { loading: WorkspaceSkeleton });
const Dashboard = dynamic(() => import("./market").then(m => m.Dashboard), { loading: WorkspaceSkeleton });
const Market = dynamic(() => import("./market").then(m => m.Market), { loading: WorkspaceSkeleton });
const Scanner = dynamic(() => import("./market").then(m => m.Scanner), { loading: WorkspaceSkeleton });
const LiveDashboard = dynamic(() => import("./live-market").then(m => m.LiveDashboard), { loading: WorkspaceSkeleton });
const Planner = dynamic(() => import("./research").then(m => m.Planner), { loading: WorkspaceSkeleton });
const Prediction = dynamic(() => import("./research").then(m => m.Prediction), { loading: WorkspaceSkeleton });
const StrategyLab = dynamic(() => import("./research").then(m => m.StrategyLab), { loading: WorkspaceSkeleton });
const Academy = dynamic(() => import("./workspace").then(m => m.Academy), { loading: WorkspaceSkeleton });
const Journal = dynamic(() => import("./workspace").then(m => m.Journal), { loading: WorkspaceSkeleton });
const Paper = dynamic(() => import("./workspace").then(m => m.Paper), { loading: WorkspaceSkeleton });
const Replay = dynamic(() => import("./workspace").then(m => m.Replay), { loading: WorkspaceSkeleton });
const SettingsPage = dynamic(() => import("./workspace").then(m => m.SettingsPage), { loading: WorkspaceSkeleton });
const Exchange = dynamic(() => import("./tools").then(m => m.Exchange), { loading: WorkspaceSkeleton });
const Mentor = dynamic(() => import("./tools").then(m => m.Mentor), { loading: WorkspaceSkeleton });
const Optimizer = dynamic(() => import("./tools").then(m => m.Optimizer), { loading: WorkspaceSkeleton });
const PortfolioRisk = dynamic(() => import("./tools").then(m => m.PortfolioRisk), { loading: WorkspaceSkeleton });

const professionalNav: { label: string; items: [string, string, LucideIcon][] }[] = [
  { label: "Workspace", items: [
    ["overview", "Dashboard", LayoutDashboard], ["live-market", "Live Market", Activity], ["market-data", "Market Data Settings", Settings], ["markets", "Market Analysis", CandlestickChart], ["scanner", "Opportunity scanner", ScanLine], ["pretrade", "Pre-trade intelligence", Target], ["planner", "Trade planner", ListChecks],
  ] },
  { label: "Research", items: [
    ["strategies", "Trading Strategies", FlaskConical], ["optimization", "Strategy optimizer", SlidersHorizontal], ["backtesting", "Backtesting", Activity], ["prediction", "AI Predictions", Activity], ["academy", "Trading academy", BookOpen], ["mentor", "Trading mentor", MessageSquareText],
  ] },
  { label: "Simulation", items: [
    ["paper", "Paper trading", Wallet], ["replay", "Market replay", PlayCircle], ["exchange", "Synthetic exchange", ArrowLeftRight], ["risk", "Portfolio", ShieldCheck], ["journal", "Trading journal", BookOpen], ["settings", "Settings", Settings],
  ] },
];
const beginnerNav: typeof professionalNav = [
  { label: "Learn", items: [
    ["overview", "Dashboard", LayoutDashboard], ["getting-started", "Getting started", CircleHelp],
    ["academy", "Trading academy", BookOpen], ["mentor", "Trading mentor", MessageSquareText],
  ] },
  { label: "Research and practice", items: [
    ["live-market", "Live Market", Activity], ["markets", "Market Analysis", CandlestickChart], ["pretrade", "Pre-trade intelligence", Target],
    ["planner", "Trade planner", ListChecks], ["paper", "Paper trading", Wallet],
    ["journal", "Trading journal", BookOpen], ["prediction", "Prediction basics", Activity],
  ] },
  { label: "Workspace", items: [
    ["market-data", "Market Data Settings", Settings], ["risk", "Portfolio", ShieldCheck],
    ["settings", "Settings", Settings],
  ] },
];

function WorkspaceModeSelect({ label, value, busy, update }: {
  label: string; value: WorkspaceMode; busy: boolean; update: (mode: WorkspaceMode) => void;
}) {
  return <select className="workspace-mode-select" aria-label={label} aria-busy={busy} disabled={busy} value={value}
    onChange={event => { const next = workspaceMode(event.target.value); if (next) update(next); }}>
    <option value="beginner">Beginner Mode</option><option value="professional">Professional Mode</option>
  </select>;
}

export function Terminal({ page, lesson, initialSession }: { page: string; lesson?: string; initialSession: Session }) {
  const client = useQueryClient();
  const router = useRouter();
  const session = useQuery({
    queryKey: ["session"], queryFn: () => api<Session>("/auth/me"), initialData: initialSession, enabled: false,
  });
  const requestedMode = workspaceMode(page);
  const activePage = requestedMode ? "overview" : page;
  const savedMode = workspaceMode(session.data?.profile.mode) ?? "beginner";
  const synchronizedRoute = useRef<WorkspaceMode | undefined>(undefined);
  const [modeError, setModeError] = useState("");
  const [modeBusy, setModeBusy] = useState(false);
  const [modeRetry, setModeRetry] = useState(0);
  useEffect(() => {
    if (!requestedMode) { synchronizedRoute.current = undefined; return; }
    if (!session.data || synchronizedRoute.current === requestedMode) return;
    synchronizedRoute.current = requestedMode;
    if (savedMode === requestedMode) return;
    void api<Session>("/auth/mode", "PUT", { mode: requestedMode })
      .then(account => { if (synchronizedRoute.current === requestedMode) client.setQueryData(["session"], account); })
      .catch(failure => { if (synchronizedRoute.current === requestedMode) setModeError((failure as Error).message); });
  }, [client, requestedMode, savedMode, session.data, modeRetry]);

  async function updateWorkspaceMode(next: WorkspaceMode) {
    if (modeBusy || next === savedMode) return;
    setModeBusy(true); setModeError("");
    try {
      const account = await api<Session>("/auth/mode", "PUT", { mode: next });
      client.setQueryData(["session"], account);
      setSidebar(false);
      router.push(dashboardPath(next));
    } catch (failure) {
      setModeError((failure as Error).message);
    } finally {
      setModeBusy(false);
    }
  }

  const integrations = useQuery({ queryKey: ["market-integrations"],
    queryFn: () => api<{ upstox: boolean; preferred: string }>("/market-integrations") });
  const [symbol, setSymbol] = useState("RELIANCE");
  const [mode, setMode] = useState<string | null>(null);
  const activeMode = mode ?? integrations.data?.preferred;
  const [logoutBusy, setLogoutBusy] = useState(false);
  const [palette, setPalette] = useState(false);
  const [notice, setNotice] = useState(false);
  const liveAlerts = useLiveMarket(activeMode ?? "upstox", notice && activeMode === "upstox");
  const [sidebar, setSidebar] = useState(false);
  const [compact, setCompact] = useState(false);
  const [search, setSearch] = useState("");
  const [logoutError, setLogoutError] = useState("");
  const instruments = useQuery({ queryKey: ["catalogue", "palette", search, activeMode], enabled: palette && Boolean(activeMode),
    queryFn: () => api<Catalogue>(`/market-data/catalogue?q=${encodeURIComponent(search)}&limit=20&demo_only=${activeMode === "synthetic"}`) });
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
    try { window.sessionStorage.setItem("qe_selected_symbol", next); } catch { /* Keep the selection in this tab. */ }
  }
  function openMarket(next: string) {
    chooseSymbol(next);
    setPalette(false);
    if (page !== "pretrade" && page !== "planner") router.push("/terminal/markets");
  }
  useEffect(() => {
    try {
      const storage = window.sessionStorage;
      const existing = storage.getItem("qe_selected_symbol");
      const rememberedMode = storage.getItem(`qe_source:${initialSession.workspace_id}`);
      queueMicrotask(() => {
        if (existing) setSymbol(existing);
        if (rememberedMode) setMode(rememberedMode);
      });
    } catch { /* Continue with the account preferences. */ }
  }, [initialSession.workspace_id]);
  async function logOut() {
    if (logoutBusy) return;
    setLogoutBusy(true);
    setLogoutError("");
    try {
      await api("/auth/logout", "POST"); client.clear(); endBrowserSession();
    } catch (error) {
      setLogoutError((error as Error).message);
      setLogoutBusy(false);
    }
  }
  const user = session.data ?? initialSession;
  useEffect(() => {
    if (integrations.error instanceof ApiError && integrations.error.status === 401) endBrowserSession();
  }, [integrations.error]);
  if (requestedMode && requestedMode !== savedMode) return <main className="auth-wrap"><Brand /><div className="panel auth-card">
    <h1>Opening {requestedMode} workspace</h1>
    {modeError ? <><p className="error" role="alert">{modeError}</p><button type="button" className="button secondary" onClick={() => {
      synchronizedRoute.current = undefined; setModeError(""); setModeRetry(value => value + 1);
    }}>Retry mode switch</button><Link className="text-link" href="/terminal">Return to your saved dashboard</Link></>
      : <div className="skeleton" style={{ height: 90 }} />}
  </div></main>;
  const selected = savedMode;
  const beginner = selected === "beginner";
  const nav = beginner ? beginnerNav : professionalNav;
  const sections = nav.flatMap(group => group.items);
  const pageTitle = sections.find(item => item[0] === activePage)?.[1]
    ?? professionalNav.flatMap(group => group.items).find(item => item[0] === activePage)?.[1]
    ?? "Workspace";
  const name = user.profile.name ?? user.email?.split("@")[0] ?? "Analyst";
  function chooseMode(next: string) {
    setMode(next);
    try {
      window.sessionStorage.setItem("qe_research_mode", next);
      window.sessionStorage.setItem(`qe_source:${initialSession.workspace_id}`, next);
    } catch { /* Keep the selection in this tab. */ }
    if (next === "upstox" && !integrations.data?.upstox) return;
    void api<{ preferred: string }>("/market-data/preference", "PUT", { source: next })
      .then(() => client.invalidateQueries({ queryKey: ["market-integrations"] }))
      .catch(() => { /* The current tab retains the selected source for retry. */ });
  }
  function switchToDemo() {
    chooseMode("synthetic");
    if (activeMode !== "synthetic") chooseSymbol("RELIANCE");
  }

  const needsSource = ["live-market", "scanner", "market-data", "markets", "pretrade", "planner", "strategies", "backtesting", "prediction", "replay", "optimization"].includes(page);
  return <div className={`shell ${compact ? "compact" : ""}`} data-workspace-mode={selected}>
    {sidebar && <button className="mobile-overlay" aria-label="Close menu" onClick={() => setSidebar(false)} />}
    <aside id="workspace-sidebar" inert={palette} className={`sidebar ${sidebar ? "shown" : ""}`}>
      <div className="sidebar-brand"><Brand /><button className="icon-button desktop-only" aria-label={compact ? "Expand menu" : "Collapse menu"} onClick={() => setCompact(value => !value)}><PanelLeftClose size={17} /></button></div>
      <div className="workspace-status"><span className="workspace-icon"><Activity size={16} /></span><div><strong>Research workspace</strong><span>{selected === "beginner" ? "Beginner" : "Professional"} mode</span></div></div>
      <div className="sidebar-mode"><WorkspaceModeSelect label="Sidebar workspace mode" value={selected} busy={modeBusy} update={updateWorkspaceMode} /></div>
      <nav aria-label="Workspace">{nav.map(group => <div className="nav-group" key={group.label}><span className="nav-label">{group.label}</span>
        {group.items.map(([url, label, Icon]) => <Link key={url} prefetch={false} href={url === "overview" ? (page === "overview" ? "/terminal" : dashboardPath(selected)) : `/terminal/${url}`} title={label} aria-current={url === activePage ? "page" : undefined} onClick={() => setSidebar(false)}><Icon size={17} /><span>{label}</span></Link>)}</div>)}</nav>
      <div className="sidebar-foot"><Link href="/overview"><LayoutDashboard size={17} /><span>Platform overview</span></Link><Link href="/methodology"><CircleHelp size={17} /><span>Methodology</span></Link><button disabled={logoutBusy} onClick={() => void logOut()}><LogOut size={17} /><span>{logoutBusy ? "Signing out…" : "Sign out"}</span></button>{logoutError && <p className="error" role="alert">{logoutError}</p>}</div>
    </aside>
    <div className="terminal" inert={palette}>
      <header className="terminal-top"><div className="breadcrumb"><button className="icon-button mobile-only" aria-label={sidebar ? "Close workspace menu" : "Open menu"} aria-expanded={sidebar} aria-controls="workspace-sidebar" onClick={() => setSidebar(value => !value)}><Menu size={20} /></button><span>Workspace</span><span>/</span><strong>{pageTitle}</strong></div>
        <div className="top-actions"><WorkspaceModeSelect label="Workspace mode" value={selected} busy={modeBusy} update={updateWorkspaceMode} /><button className="search-control" aria-label="Search symbols" onClick={() => setPalette(true)}><Search size={16} /><span>Search symbols</span><kbd><Command size={11} /> K</kbd></button>
        <button className="icon-button" aria-label="Notifications" aria-expanded={notice} onClick={() => setNotice(value => !value)}><Bell size={18} /></button>
        <details className="profile-menu"><summary className="avatar" aria-label="Profile menu">{name.slice(0, 2).toUpperCase()}</summary>
          <div className="panel profile-popover stack"><strong>{name}</strong><span className="muted small">{user.email}</span>
          <span className="small">{selected === "beginner" ? "Beginner Mode" : "Professional Mode"}</span>
          <Link className="text-link" href="/terminal/settings">Account settings</Link>
          <Link className="text-link" href="/terminal/settings#change-password">Change password</Link>
          {user.profile.onboarding_required && <Link className="text-link" href="/onboarding">Workspace setup</Link>}
          <WorkspaceModeSelect label="Switch mode" value={selected} busy={modeBusy} update={updateWorkspaceMode} />
          <button type="button" className="button secondary" disabled={logoutBusy} onClick={() => void logOut()}>{logoutBusy ? "Signing out…" : "Log out"}</button>
          {logoutError && <p className="error" role="alert">{logoutError}</p>}</div></details></div>
      </header>
      {notice && <section className="panel notification"><div className="row"><h3>Notifications</h3><button className="icon-button" aria-label="Close notifications" onClick={() => setNotice(false)}><X size={17} /></button></div>{liveAlerts.data?.daily?.alerts.length ? <ul>{liveAlerts.data.daily.alerts.map(alert => <li key={alert.symbol}><strong>{alert.symbol}</strong> · {alert.message}</li>)}</ul> : <p className="muted">No completed-session research alerts. Paper fills appear in the trading journal.</p>}<Link href="/terminal/journal" className="text-link" onClick={() => setNotice(false)}>Open journal <ArrowRight size={14} /></Link></section>}
      <main className="terminal-main">
        <div className="context-bar"><span><span className="status-dot" /> RESEARCH WORKSPACE</span><label>Research data <span className="select-icon"><select aria-label="Research data" value={activeMode ?? ""} disabled={!activeMode} onChange={event => chooseMode(event.target.value)}>{!activeMode && <option value="">{integrations.isError ? "Unavailable" : "Loading…"}</option>}<option value="synthetic">Synthetic demonstration</option><option value="historical">Authorized historical CSV</option><option value="upstox">Private Upstox{integrations.data?.upstox ? "" : " (setup required)"}</option></select><ChevronDown size={13} /></span></label></div>
        {integrations.isError && <section className="panel inset stack">
          <p role="alert" className="error">{integrations.error.message}</p>
          <button type="button" className="button secondary" disabled={integrations.isFetching} onClick={() => void integrations.refetch()}>Retry market settings</button>
        </section>}
        {modeError && <p role="alert" className="error inset">{modeError}</p>}
        {activePage === "overview" && (beginner
          ? <BeginnerDashboard name={name} mode={activeMode} openSearch={() => setPalette(true)} switchToDemo={switchToDemo} />
          : <Dashboard name={name} mode={activeMode} openMarket={openMarket} switchToDemo={switchToDemo} />)}
        {page === "getting-started" && <GettingStarted />}
        {needsSource && !activeMode && !integrations.isError && <WorkspaceSkeleton />}
        {activeMode && <>
          {page === "live-market" && <LiveDashboard mode={activeMode} beginner={beginner} openMarket={openMarket} switchToDemo={switchToDemo} selectUpstox={() => chooseMode("upstox")} />}
          {page === "scanner" && <Scanner mode={activeMode} openMarket={openMarket} />}
          {page === "market-data" && <DataSettings symbol={symbol} mode={activeMode} setSymbol={chooseSymbol} setMode={chooseMode} openMarket={openMarket} workspaceId={user.workspace_id} />}
          {page === "markets" && <Market symbol={symbol} mode={activeMode} switchToDemo={switchToDemo} setSymbol={chooseSymbol} beginner={beginner} />}
          {page === "pretrade" && <Planner symbol={symbol} mode={activeMode} setSymbol={chooseSymbol} beginner={beginner} pretrade />}
          {page === "planner" && <Planner symbol={symbol} mode={activeMode} setSymbol={chooseSymbol} beginner={beginner} />}
          {(page === "strategies" || page === "backtesting") && <StrategyLab symbol={symbol} mode={activeMode} setSymbol={chooseSymbol} setMode={chooseMode} beginner={beginner} />}
          {page === "prediction" && <Prediction symbol={symbol} mode={activeMode} setSymbol={chooseSymbol} beginner={beginner} />}
          {page === "replay" && <Replay symbol={symbol} setSymbol={chooseSymbol} mode={activeMode} />}
          {page === "optimization" && <Optimizer symbol={symbol} mode={activeMode} setSymbol={chooseSymbol} />}
        </>}
        {page === "academy" && <Academy key={lesson ?? "markets"} initialLesson={lesson} />}
        {page === "paper" && <Paper symbol={symbol} setSymbol={chooseSymbol} beginner={beginner} />}
        {page === "journal" && <Journal />}
        {page === "exchange" && <Exchange />}
        {page === "risk" && <PortfolioRisk />}
        {page === "mentor" && <Mentor />}
        {page === "settings" && <SettingsPage session={user} />}
        <footer className="terminal-footer"><span>QuantEngine AI · Research and simulation</span><Link href="/risk">Risk disclosures <ArrowRight size={13} /></Link></footer>
      </main>
    </div>
    {palette && <div className="modal-backdrop" onClick={() => setPalette(false)}><section className="panel palette" role="dialog" aria-modal="true" aria-label="Search symbols and pages" onClick={event => event.stopPropagation()}>
      <div className="palette-search"><Search size={20} /><input autoFocus placeholder="Search symbols or pages…" value={search} onChange={event => setSearch(event.target.value)} onKeyDown={event => { if (event.key === "Enter" && instruments.data?.items[0]) openMarket(instruments.data.items[0].symbol); }} /><button className="icon-button" aria-label="Close search" onClick={() => setPalette(false)}><X size={19} /></button></div>
      <div className="palette-items"><p className="nav-label">Instruments</p>
      {instruments.isLoading && <p role="status" className="muted inset">Searching instruments…</p>}
      {instruments.isError && <div className="inset stack"><p role="alert" className="error">{instruments.error.message}</p>
        <button type="button" onClick={() => void instruments.refetch()}>Retry search</button></div>}
      {instruments.data?.items.map(item => <button key={item.symbol} onClick={() => openMarket(item.symbol)}><span><strong>{item.symbol}</strong> <small>{item.name}</small></span><ArrowRight size={15} /></button>)}{instruments.data?.items.length === 0 && <p className="muted inset">No matching symbols.</p>}
      <p className="nav-label">Pages</p>{sections.filter(([,label]) => label.toLowerCase().includes(search.toLowerCase())).map(([url, label, Icon]) => <Link key={url} prefetch={false} href={url === "overview" ? "/terminal" : `/terminal/${url}`} onClick={() => setPalette(false)}><span><Icon size={16} /> {label}</span><ArrowRight size={15} /></Link>)}</div>
    </section></div>}
  </div>;
}

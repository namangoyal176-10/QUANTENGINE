"use client";

import { ArrowRight, BookOpen, CandlestickChart } from "lucide-react";
import { useState } from "react";
import { api } from "./api";
import { Brand } from "./brand";
import { dashboardPath, type WorkspaceMode } from "./navigation";

const modes = [
  { mode: "beginner", title: "Beginner Mode", icon: BookOpen, topics: [
    "Stock market fundamentals and guided lessons", "Simple charts and trading mentor", "Guided paper trading and interactive quizzes",
  ] },
  { mode: "professional", title: "Professional Mode", icon: CandlestickChart, topics: [
    "Advanced market analysis and opportunity scanning", "Quantitative strategies, predictions and backtesting", "Portfolio risk analytics",
  ] },
] as const;

export function Onboarding({ name, destination }: { name: string; destination?: string }) {
  const [busy, setBusy] = useState<WorkspaceMode>();
  const [error, setError] = useState("");
  async function choose(mode: WorkspaceMode) {
    setBusy(mode); setError("");
    try {
      await api("/auth/mode", "PUT", { mode });
      const feature = destination && !["/terminal", "/terminal/beginner", "/terminal/professional"].includes(destination);
      window.location.replace(feature ? destination : dashboardPath(mode));
    } catch (failure) {
      setError((failure as Error).message); setBusy(undefined);
    }
  }
  return <main className="auth-wrap onboarding-wrap"><Brand />
    <section className="onboarding-intro"><h1>Choose your workspace</h1>
      <p className="muted">{name ? `Welcome, ${name}. ` : ""}Both modes share your virtual portfolio, and you can switch at any time.</p></section>
    <div className="feature-grid onboarding-grid">{modes.map(({ mode, title, icon: Icon, topics }) => <button type="button"
      className="panel feature mode-card-main" key={mode} onClick={() => void choose(mode)} disabled={Boolean(busy)} aria-busy={busy === mode}>
      <Icon size={24} aria-hidden="true" /><span className="mode-card-title">{title}</span>
      <span className="onboarding-topics">{topics.map(topic => <span key={topic}>{topic}</span>)}</span>
      <span className="button primary">{busy === mode ? "Saving…" : `Choose ${title}`}<ArrowRight size={16} /></span>
    </button>)}</div>
    {error && <p role="alert" className="error">{error}</p>}
  </main>;
}

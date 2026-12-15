"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowRight, BookOpen, CandlestickChart, Check, CircleHelp, Target, Wallet as WalletIcon } from "lucide-react";
import Link from "next/link";

import { api, inr, pct, type Stock, type Wallet } from "./api";
import { MarketChart } from "./chart";
import { Load, MarketDataRecovery, PageHeading } from "./market";
import type { Curriculum } from "./workspace";

const starterSteps = [
  { title: "Learn the basics", detail: "See how shares, exchanges and orders fit together. A short quiz saves your progress.", href: "/terminal/academy?lesson=markets", icon: BookOpen },
  { title: "Read a price chart", detail: "Use a synthetic chart to see what traders mean by open, high, low and close.", href: "/terminal/academy?lesson=charts", icon: CandlestickChart },
  { title: "Plan before you practice", detail: "Pick an entry, target and stop-loss, then check the cost and what you could lose.", href: "/terminal/pretrade", icon: Target },
  { title: "Make a virtual trade", detail: "Place a simulated order, then look at your holdings and journal to see what changed.", href: "/terminal/paper", icon: WalletIcon },
];

export function GettingStarted() {
  return <>
    <PageHeading title="Getting started" subtitle="Work through a full trading exercise using virtual money." />
    <div className="beginner-steps">
      {starterSteps.map(({ title, detail, href, icon: Icon }) => <article className="panel inset study-card" key={title}>
        <Icon size={22} /><h2>{title}</h2><p className="muted">{detail}</p>
        <Link className="text-link" href={href}>Open {title.toLowerCase()} <ArrowRight size={16} /></Link>
      </article>)}
    </div>
    <section className="panel inset top-gap"><h2>Build a risk habit</h2><p className="muted">Write down why you are considering a trade, what would change your mind, and how much of your practice budget you could lose. A stop-loss can fill at a worse price if the market gaps.</p>
      <Link className="text-link" href="/terminal/academy?lesson=risk">Learn about position size and risk <ArrowRight size={16} /></Link></section>
  </>;
}

export function BeginnerDashboard({ name, mode, openSearch, switchToDemo }: {
  name: string; mode?: string; openSearch: () => void; switchToDemo: () => void;
}) {
  const academy = useQuery({ queryKey: ["academy"], queryFn: () => api<Curriculum>("/academy") });
  const wallet = useQuery({ queryKey: ["paper"], queryFn: () => api<Wallet>("/paper") });
  const market = useQuery({ queryKey: ["stock", "NIFTY50", mode, 20], enabled: Boolean(mode), queryFn: () => api<Stock>(`/stocks/NIFTY50?mode=${mode}&limit=20`) });
  const lessons = academy.data?.lessons ?? [];
  const completed = lessons.filter(lesson => academy.data?.progress[lesson.id]?.passed).length;
  const next = lessons.find(lesson => !academy.data?.progress[lesson.id]?.passed);
  const stock = market.data;
  return <div className="beginner-dashboard">
    <span className="pill dashboard-mode">Beginner dashboard</span>
    <PageHeading title={`Welcome, ${name}`} subtitle="Learn how to read the market, make a plan and practice one trade at a time."
      action={<Link className="button secondary" href="/terminal/getting-started"><CircleHelp size={17} /> Getting started</Link>} />
    <div className="beginner-grid">
      <section className="panel learning-panel">
        <div className="learning-intro">
          <span className="study-icon"><BookOpen size={22} /></span>
          <div><h2>Your learning roadmap</h2><p className="muted">Complete a lesson and pass its quiz to mark it done.</p></div>
        </div>
        <Load pending={academy.isPending} error={academy.error} retry={() => void academy.refetch()} />
        {academy.data && <><div className="progress-row"><progress value={completed} max={Math.max(1, lessons.length)} aria-label="Lessons completed" /><span>{completed} of {lessons.length} passed</span></div>
          <div className="roadmap-list">{lessons.map((lesson, index) => {
            const passed = academy.data?.progress[lesson.id]?.passed;
            return <Link key={lesson.id} className="roadmap-row" href={`/terminal/academy?lesson=${lesson.id}`}>
              <span className={`roadmap-step ${passed ? "passed" : ""}`}>{passed ? <Check size={15} aria-label="Passed" /> : index + 1}</span>
              <span>{lesson.title}</span>{next?.id === lesson.id && <span className="roadmap-next">Next lesson</span>}<ArrowRight size={15} className="roadmap-arrow" />
            </Link>;
          })}</div>
          <Link className="button primary" href={next ? `/terminal/academy?lesson=${next.id}` : "/terminal/academy"}>{next ? "Continue learning" : "Revisit lessons"} <ArrowRight size={17} /></Link>
        </>}
      </section>
      <div className="stack">
        <section className="panel inset study-card">
          <WalletIcon size={23} /><h2>Your practice wallet</h2>
          <Load pending={wallet.isPending} error={wallet.error} retry={() => void wallet.refetch()} />
          {wallet.data && <><strong className="beginner-balance">{inr(wallet.data.available_cash)}</strong><p className="muted">Virtual cash available from a starting balance of {inr(wallet.data.starting_cash)}.</p>
            <p className="muted">{wallet.data.holdings.length} {wallet.data.holdings.length === 1 ? "position" : "positions"} · Portfolio value {inr(wallet.data.equity)}</p></>}
          <div className="choice-row"><Link className="button secondary" href="/terminal/paper">Practice a trade</Link><Link className="text-link" href="/terminal/journal">Trading journal <ArrowRight size={15} /></Link></div>
        </section>
        <section className="panel inset study-card"><Target size={23} /><h2>Check your plan</h2><p className="muted">See what an entry price, a target and a stop-loss would mean for a practice trade.</p>
          <div className="choice-row"><Link className="button secondary" href="/terminal/pretrade">Analyze a hypothetical trade</Link><Link className="text-link" href="/terminal/mentor">Ask the trading mentor <ArrowRight size={15} /></Link></div></section>
      </div>
    </div>
    <section className="panel top-gap"><div className="block-heading"><div><h2>Market overview</h2><p>Nifty 50 tracks a group of large companies listed in India.</p></div>
      <div className="choice-row"><button type="button" className="button secondary" onClick={openSearch}>Find a company</button><Link className="text-link" href="/terminal/market-data">Company catalogue <ArrowRight size={15} /></Link></div></div>
      <Load pending={market.isLoading} />
      {market.error && <MarketDataRecovery error={market.error.message} retry={() => void market.refetch()} switchToDemo={switchToDemo} />}
      {stock && <><div className="quote-line"><div><strong>{inr(stock.close)}</strong> <span className={stock.change < 0 ? "negative" : "positive"}>{pct(stock.change)} on the last recorded session</span></div><span className="pill">{stock.data.kind}</span></div>
        <MarketChart candles={stock.candles} height={235} simple label="Nifty 50 beginner price chart" /><div className="chart-footer"><span>{stock.data.source}</span><span>As of {stock.data.as_of}</span></div></>}
    </section>
  </div>;
}

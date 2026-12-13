import Link from "next/link";
import { Activity, ArrowDown, CandlestickChart, Database, FlaskConical, GitBranch, ShieldCheck, Wallet } from "lucide-react";
import { Brand } from "./brand";
import { GuestDemo } from "./guest-demo";

const repository = "https://github.com/namangoyal176-10/QUANTENGINE";
const features = [
  { icon: CandlestickChart, title: "Market research", description: "Search Indian equities, compare completed-session returns, and inspect candles, volume and indicators." },
  { icon: FlaskConical, title: "Strategy and model validation", description: "Compare net returns, drawdown and Sharpe ratio. Review chronological holdouts and calibration against a baseline." },
  { icon: Wallet, title: "Paper trading", description: "Start with ₹1,00,000 in virtual cash, practice order placement, and review positions, costs and risk." },
];

export function PublicLanding() {
  return <main>
    <a className="skip-link" href="#project-intro">Skip to project introduction</a>
    <header className="public-header"><div className="public-nav"><Brand />
      <nav aria-label="Main"><a href="#features">Features</a><a href="#architecture">Architecture</a><Link href="/methodology">Methodology</Link></nav>
      <Link className="button secondary" href="/login">Sign in</Link>
    </div></header>
    <section className="hero" id="project-intro" tabIndex={-1}>
      <div className="hero-copy"><div className="eyebrow"><Activity size={16} /> Indian equities research</div>
        <h1>Research a trade.<em>Then rehearse it.</em></h1>
        <p>QuantEngine brings market research, model validation, and virtual execution together in one workspace. Explore it in beginner or professional mode.</p>
        <div className="hero-actions"><GuestDemo /><a className="button secondary" href={repository}><GitBranch aria-hidden="true" size={17} /> View GitHub</a></div>
        <div className="hero-note"><ShieldCheck size={16} /> No account required. Demo prices and fills are simulated.</div>
      </div>
      <section className="panel hero-visual landing-workflow" aria-label="Research workflow">
        <div className="panel-header"><div className="instrument-mark"><Activity size={20} /></div><div><strong>Research workflow</strong><p className="small muted">From an observation to a paper order</p></div></div>
        <ol className="landing-flow"><li><CandlestickChart aria-hidden="true" size={22} /><div><h2>Inspect the evidence</h2><p>Compare instruments, trend, momentum and volatility.</p></div></li>
          <li><FlaskConical aria-hidden="true" size={22} /><div><h2>Test the rule</h2><p>Check later observations and include transaction costs.</p></div></li>
          <li><Wallet aria-hidden="true" size={22} /><div><h2>Practice the decision</h2><p>Size the position, submit a virtual order and audit the fill.</p></div></li></ol>
      </section>
    </section>
    <section className="feature-section" id="features">
      <div className="section-title"><h2>From scattered tools to a repeatable process</h2><p className="muted">Charts, backtests, and trading calculators often live in separate tools. QuantEngine keeps data sources, costs, and model evidence visible as you move between them.</p></div>
      <div className="feature-grid">{features.map(({ icon: Icon, title, description }) => <article className="panel feature" key={title}><Icon size={22} /><h3>{title}</h3><p>{description}</p></article>)}</div>
    </section>
    <section className="feature-section" id="architecture"><div className="section-title"><h2>System architecture</h2><p className="muted">The browser uses a same-origin gateway. The API owns session authorization, source selection, calculations and persistence.</p></div>
      <div className="landing-architecture" aria-label="Application stack">
        <article className="panel inset"><h3>Next.js on Vercel</h3><p>React, TypeScript, server-side routing and a same-origin API gateway.</p></article>
        <ArrowDown className="landing-arrow" aria-hidden="true" size={19} />
        <article className="panel inset"><h3>FastAPI on Render</h3><p>Python research engines, model evaluation and simulated order matching.</p></article>
        <ArrowDown className="landing-arrow" aria-hidden="true" size={19} />
        <article className="panel inset"><h3><Database aria-hidden="true" size={16} /> PostgreSQL on Neon</h3><p>Account-scoped sessions, portfolios and experiments, with Alembic migrations.</p></article>
      </div>
    </section>
    <section className="feature-section"><article className="panel inset stack"><h2>How predictions are evaluated</h2>
      <p className="muted">Models learn from earlier observations, calibrate on a separate period, and face later holdouts. Reports compare probabilities with observed frequencies and withhold current forecasts unless independent evidence supports publication.</p>
      <Link className="text-link" href="/methodology">Read the full methodology</Link>
    </article></section>
    <footer className="footer"><Brand /><nav aria-label="Information"><a href={repository}>GitHub</a><Link href="/risk">Risk disclosures</Link><Link href="/privacy">Privacy</Link></nav></footer>
  </main>;
}

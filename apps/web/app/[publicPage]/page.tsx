import Link from "next/link";
import { notFound } from "next/navigation";
import { AuthForm } from "../components/auth";
import { Methodology } from "../components/methodology";
import { Recovery } from "../components/recovery";
import { Brand } from "../components/brand";
import { dashboardPath, terminalDestination, workspaceMode } from "../components/navigation";
import { DemoButton } from "../components/landing";

const content: Record<string, [string, string[]]> = {
  about: ["About QuantEngine AI", ["QuantEngine AI is a research and education terminal focused on NSE cash equities.",
    "Explore the public demo, review hypothetical positions, compare chronological research and practice with virtual capital."]],
  risk: ["Risk disclosures", ["QuantEngine is for financial education, research and simulated trading. It offers no live execution; paper fills use synthetic daily prices.",
    "A stop-loss can execute at a worse price after a gap. Backtest returns depend on source quality, transaction costs and execution assumptions. Synthetic performance cannot establish a real-market edge.",
    "Trade assumptions and user-supplied probabilities are hypothetical. The application withholds actionable market recommendations and unvalidated probability estimates."]],
  privacy: ["Privacy information", ["The workspace stores your account email, a hashed password, preferences and simulated activity in its configured database. Session cookies identify the workspace.",
    "Demo activity is isolated and expires. Registered users can delete their workspace from Settings. No broker credentials are collected."]],
  "verify-email": ["Email verification", ["Email verification is unavailable in this environment. Local account registration uses password authentication."]],
};
export default async function Page({ params, searchParams }: {
  params: Promise<{ publicPage: string }>;
  searchParams: Promise<{ mode?: string | string[]; next?: string | string[] }>;
}) {
  const { publicPage } = await params;
  if (publicPage === "forgot-password" || publicPage === "reset-password") return <Recovery reset={publicPage === "reset-password"} />;
  if (publicPage === "login" || publicPage === "register") {
    const query = await searchParams;
    return <AuthForm signup={publicPage === "register"} mode={workspaceMode(query.mode)} destination={terminalDestination(query.next)} />;
  }
  if (publicPage === "methodology") return <Methodology />;
  if (publicPage === "demo") return <main className="auth-wrap"><Brand /><div className="panel auth-card"><h1>Explore the demo</h1><p className="muted">Open an isolated workspace with ₹1,00,000 virtual capital and synthetic market data.</p><DemoButton /><DemoButton mode="beginner" label="Try Beginner Demo" destination={dashboardPath("beginner")} /><DemoButton mode="professional" label="Try Professional Demo" destination={dashboardPath("professional")} /></div></main>;
  const entry = content[publicPage];
  if (!entry) notFound();
  return <main><header className="public-header"><div className="public-nav"><Brand /><Link className="button secondary" href="/">Return home</Link></div></header>
    <article className="public-article panel"><h1>{entry[0]}</h1>{entry[1].map(paragraph => <p key={paragraph}>{paragraph}</p>)}</article></main>;
}

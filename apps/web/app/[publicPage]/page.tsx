import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { AuthForm } from "../components/auth";
import { PredictionAccuracy } from "../components/prediction-accuracy";
import { ModelResearch } from "../components/model-research";
import { Methodology } from "../components/methodology";
import { Recovery } from "../components/recovery";
import { GuestDemo } from "../components/guest-demo";
import { Brand } from "../components/brand";
import { authPath, terminalDestination, workspaceMode } from "../components/navigation";
import { authOptions, readSession, sessionHome } from "../components/server-session";
import { VerifyEmail } from "../components/verify-email";

const content: Record<string, [string, string[]]> = {
  about: ["About QuantEngine AI", ["QuantEngine AI is a research and education terminal focused on NSE cash equities.",
    "Registered users can review hypothetical positions, compare chronological research and practice with virtual capital."]],
  risk: ["Risk disclosures", ["QuantEngine is for financial education, research and simulated trading. It offers no live execution; paper fills use synthetic daily prices.",
    "A stop-loss can execute at a worse price after a gap. Backtest returns depend on source quality, transaction costs and execution assumptions. Synthetic performance cannot establish a real-market edge.",
    "Trade assumptions and user-supplied probabilities are hypothetical. The application withholds actionable market recommendations and unvalidated probability estimates."]],
  privacy: ["Privacy information", ["The workspace stores your account email, a hashed password, preferences and simulated activity in its configured database. Session cookies identify the workspace.",
    "Registered users can delete their workspace from Settings. Market data credentials are configured separately on the private server."]],
  terms: ["Terms of use", ["QuantEngine provides financial research, education and paper trading with virtual funds. Use market data only within your provider’s permissions.",
    "Keep your account credentials private. Research results and simulated trades do not guarantee future returns."]],
};
export default async function Page({ params, searchParams }: {
  params: Promise<{ publicPage: string }>;
  searchParams: Promise<{ mode?: string | string[]; next?: string | string[]; oauth_error?: string | string[] }>;
}) {
  const { publicPage } = await params;
  if (publicPage === "forgot-password" || publicPage === "reset-password") return <Recovery key={publicPage} reset={publicPage === "reset-password"} />;
  if (publicPage === "login" || publicPage === "register") {
    const session = await readSession();
    const query = await searchParams;
    const destination = terminalDestination(query.next);
    if (session) {
      const home = sessionHome(session);
      redirect(session.profile.onboarding_required && destination ? `${home}?${new URLSearchParams({ next: destination })}`
        : session.profile.onboarding_required ? home : destination ?? home);
    }
    const options = await authOptions();
    if (publicPage === "register" && options.restricted_demo) {
      return <main className="auth-wrap auth-entry"><Brand /><section className="panel auth-card stack">
        <h1>Registration is paused</h1><p className="muted">You can explore the demo without creating an account.</p>
        <GuestDemo /><Link className="text-link" href={authPath("login", destination, workspaceMode(query.mode))}>Sign in with an existing account</Link>
      </section></main>;
    }
    return <AuthForm signup={publicPage === "register"} mode={workspaceMode(query.mode)} destination={destination}
      options={options} oauthError={typeof query.oauth_error === "string" ? query.oauth_error : undefined} />;
  }
  if (publicPage === "methodology") {
    const session = await readSession();
    return <Methodology signedIn={Boolean(session)}>{session && !session.demo && <PredictionAccuracy />}</Methodology>;
  }
  if (publicPage === "model-research") return <ModelResearch />;
  if (publicPage === "verify-email") return <VerifyEmail />;
  if (publicPage === "demo") redirect(authPath("login"));
  const entry = content[publicPage];
  if (!entry) notFound();
  return <main><header className="public-header"><div className="public-nav"><Brand /><Link className="button secondary" href="/">Return home</Link></div></header>
    <article className="public-article panel"><h1>{entry[0]}</h1>{entry[1].map(paragraph => <p key={paragraph}>{paragraph}</p>)}</article></main>;
}

import { SessionBoundary } from "../components/session-boundary";
import { redirect } from "next/navigation";
import { Onboarding } from "../components/onboarding";
import { terminalDestination } from "../components/navigation";
import { requireSession, sessionHome } from "../components/server-session";

export default async function Page({ searchParams }: { searchParams: Promise<{ next?: string | string[] }> }) {
  const session = await requireSession("/onboarding", true);
  if (!session.profile.onboarding_required) redirect(sessionHome(session));
  const { next } = await searchParams;
  return <SessionBoundary workspaceId={session.workspace_id}><Onboarding name={session.profile.name ?? ""} destination={terminalDestination(next)} /></SessionBoundary>;
}

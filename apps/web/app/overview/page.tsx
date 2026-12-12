import { SessionBoundary } from "../components/session-boundary";
import { Landing } from "../components/landing";
import { requireSession } from "../components/server-session";

export default async function Page() {
  const session = await requireSession("/overview");
  return <SessionBoundary workspaceId={session.workspace_id}><Landing /></SessionBoundary>;
}

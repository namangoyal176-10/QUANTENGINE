import { SessionBoundary } from "../components/session-boundary";
import { Landing } from "../components/landing";
import { requireSession } from "../components/server-session";

export default async function Page() {
  await requireSession("/overview");
  return <SessionBoundary><Landing /></SessionBoundary>;
}

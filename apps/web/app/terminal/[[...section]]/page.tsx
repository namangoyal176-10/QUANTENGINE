import { SessionBoundary } from "../../components/session-boundary";
import { notFound, redirect } from "next/navigation";

import { Terminal } from "../../components/terminal";
import { requireSession, sessionHome } from "../../components/server-session";
import { terminalSections } from "../../components/navigation";

export default async function Page({ params, searchParams }: {
  params: Promise<{ section?: string[] }>;
  searchParams: Promise<{ lesson?: string | string[] }>;
}) {
  const { section } = await params;
  const page = section?.[0] ?? "overview";
  if (!terminalSections.has(page) || (section?.length ?? 0) > 1) notFound();
  const session = await requireSession(section?.length ? `/terminal/${page}` : "/terminal");
  if (!section?.length) redirect(sessionHome(session));
  if (session.demo && ["market-data", "settings"].includes(page)) redirect("/terminal/live-market");
  const { lesson } = await searchParams;
  return <SessionBoundary workspaceId={session.workspace_id}><Terminal initialSession={session} page={page} lesson={typeof lesson === "string" ? lesson : undefined} /></SessionBoundary>;
}

import { cache } from "react";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import type { Session } from "./api";
import { authPath, dashboardPath, workspaceMode } from "./navigation";

import { backendHeaders, backendSettings } from "./backend";

export const readSession = cache(async (): Promise<Session | null> => {
  const cookie = (await cookies()).get("qe_session")?.value;
  if (!cookie || !/^[A-Za-z0-9_-]{43}$/.test(cookie)) return null;
  const { origin, secret } = backendSettings();
  const response = await fetch(`${origin}/auth/me`, {
    headers: backendHeaders(new Headers({ Cookie: `qe_session=${cookie}` }), secret), redirect: "error", cache: "no-store", signal: AbortSignal.timeout(5000),
  });
  if (response.status === 401) return null;
  if (!response.ok) throw new Error("Unable to verify the workspace session");
  const session: Session = await response.json();
  return session.demo ? null : session;
});

export function sessionHome(session: Session) {
  return dashboardPath(workspaceMode(session.profile.mode) ?? "beginner");
}

export async function requireSession(destination: string) {
  const session = await readSession();
  if (!session) redirect(authPath("login", destination));
  return session;
}

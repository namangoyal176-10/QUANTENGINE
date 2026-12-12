import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import type { Session } from "./api";
import { authPath, dashboardPath, workspaceMode } from "./navigation";

import { backendHeaders, backendSettings } from "./backend";

export async function readSession(): Promise<Session | null> {
  const cookie = (await cookies()).get("qe_session")?.value;
  if (!cookie || !/^[A-Za-z0-9_-]{43}$/.test(cookie)) return null;
  const { origin, secret } = backendSettings();
  const response = await fetch(`${origin}/auth/me`, {
    headers: backendHeaders(new Headers({ Cookie: `qe_session=${cookie}` }), secret), redirect: "error", cache: "no-store", signal: AbortSignal.timeout(5000),
  });
  if (response.status === 401) return null;
  if (!response.ok) throw new Error("Unable to verify the workspace session");
  return response.json();
}

export function sessionHome(session: Session) {
  return session.profile.onboarding_required ? "/onboarding" : dashboardPath(workspaceMode(session.profile.mode) ?? "beginner");
}

export async function requireSession(destination: string, onboarding = false) {
  const session = await readSession();
  if (!session) redirect(authPath("login", destination));
  if (session.profile.onboarding_required && !onboarding) redirect(`/onboarding?${new URLSearchParams({ next: destination })}`);
  return session;
}

export async function authOptions() {
  try {
    const { origin, secret } = backendSettings();
    const response = await fetch(`${origin}/auth/integrations`, { headers: backendHeaders(new Headers(), secret), redirect: "error", cache: "no-store", signal: AbortSignal.timeout(4000) });
    if (response.ok) return await response.json() as { google: boolean; github: boolean; email_verification: boolean; restricted_demo: boolean };
  } catch {
    // Password sign-in stays available while options are unavailable.
  }
  return { google: false, github: false, email_verification: false, restricted_demo: false };
}

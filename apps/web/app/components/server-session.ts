import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import type { Session } from "./api";
import { authPath, dashboardPath, workspaceMode } from "./navigation";

const backend = process.env.QUANTENGINE_API_URL ?? "http://127.0.0.1:8001";

export async function readSession(): Promise<Session | null> {
  const cookie = (await cookies()).get("qe_session")?.value;
  if (!cookie || !/^[A-Za-z0-9_-]{43}$/.test(cookie)) return null;
  const response = await fetch(`${backend}/auth/me`, {
    headers: { Cookie: `qe_session=${cookie}` }, cache: "no-store", signal: AbortSignal.timeout(5000),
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
    const response = await fetch(`${backend}/auth/integrations`, { cache: "no-store", signal: AbortSignal.timeout(4000) });
    if (response.ok) return await response.json() as { google: boolean; github: boolean; email_verification: boolean };
  } catch {
    // Password sign-in stays available while options are unavailable.
  }
  return { google: false, github: false, email_verification: false };
}

import { PublicLanding } from "./components/public-landing";
import { redirect } from "next/navigation";
import { readSession, sessionHome } from "./components/server-session";

export default async function Page() {
  const session = await readSession();
  if (session) redirect(sessionHome(session));
  return <PublicLanding />;
}

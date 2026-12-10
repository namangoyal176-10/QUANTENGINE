import { redirect } from "next/navigation";
import { readSession, sessionHome } from "./components/server-session";

export default async function Page() {
  const session = await readSession();
  redirect(session ? sessionHome(session) : "/login");
}

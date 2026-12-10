import { Terminal } from "../../components/terminal";
import { notFound } from "next/navigation";

const sections = new Set(["overview", "market-data", "markets", "scanner", "pretrade", "planner", "strategies", "backtesting", "prediction", "academy", "paper", "replay", "journal", "settings", "exchange", "risk", "optimization", "mentor"]);

export default async function Page({ params }: { params: Promise<{ section?: string[] }> }) {
  const { section } = await params;
  const page = section?.[0] ?? "overview";
  if (!sections.has(page) || (section?.length ?? 0) > 1) notFound();
  return <Terminal page={page} />;
}

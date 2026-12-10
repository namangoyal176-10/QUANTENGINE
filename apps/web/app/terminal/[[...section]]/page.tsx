import { notFound } from "next/navigation";

import { Terminal } from "../../components/terminal";
import { terminalSections } from "../../components/navigation";

export default async function Page({ params, searchParams }: {
  params: Promise<{ section?: string[] }>;
  searchParams: Promise<{ lesson?: string | string[] }>;
}) {
  const { section } = await params;
  const page = section?.[0] ?? "overview";
  if (!terminalSections.has(page) || (section?.length ?? 0) > 1) notFound();
  const { lesson } = await searchParams;
  return <Terminal page={page} lesson={typeof lesson === "string" ? lesson : undefined} />;
}

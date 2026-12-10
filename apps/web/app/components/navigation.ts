export type WorkspaceMode = "beginner" | "professional";

export const terminalSections = new Set([
  "overview", "beginner", "professional", "getting-started", "live-market", "market-data", "markets", "scanner", "pretrade",
  "planner", "strategies", "backtesting", "prediction", "academy", "paper", "replay", "journal", "settings",
  "exchange", "risk", "optimization", "mentor",
]);

export function workspaceMode(value: unknown): WorkspaceMode | undefined {
  return value === "beginner" || value === "professional" ? value : undefined;
}

export function dashboardPath(mode: WorkspaceMode) {
  return `/terminal/${mode}`;
}

export function terminalDestination(value: unknown): string | undefined {
  if (value === "/terminal" || value === "/overview" || value === "/methodology") return value;
  if (typeof value !== "string") return undefined;
  const [empty, terminal, section, extra] = value.split("/");
  return empty === "" && terminal === "terminal" && extra === undefined && terminalSections.has(section)
    ? value : undefined;
}

export function authPath(page: "login" | "register", destination?: string, mode?: WorkspaceMode) {
  const params = new URLSearchParams();
  if (destination) params.set("next", destination);
  if (mode) params.set("mode", mode);
  const query = params.toString();
  return `/${page}${query ? `?${query}` : ""}`;
}

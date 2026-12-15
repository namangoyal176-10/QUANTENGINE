export function upstreamTimeoutMs(path: string, method: string) {
  if (method === "GET" && (path === "/health" || path === "/auth/integrations")) return 65_000;
  if (path.startsWith("/auth/")) return 15_000;
  if (method === "GET" && !path.startsWith("/predictions/")) return 30_000;
  return 110_000;
}

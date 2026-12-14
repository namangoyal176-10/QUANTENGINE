import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import type { LiveMarket } from "./live-market";

export function useLiveMarket(mode: string, enabled = true) {
  return useQuery({
    queryKey: ["live-market", mode], queryFn: () => api<LiveMarket>(`/live-market?mode=${mode}`),
    enabled, refetchInterval: mode === "upstox" ? 10000 : false,
  });
}

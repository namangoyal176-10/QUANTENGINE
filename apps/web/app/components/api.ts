export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const readsWithoutTraining = method === "GET" && !path.startsWith("/predictions/");
  const timeout = AbortSignal.timeout(path.startsWith("/auth/") ? 17_000 : readsWithoutTraining ? 32_000 : 115_000);
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: { "Content-Type": "application/json", "X-Quantengine-Request": "1" },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store", signal: timeout,
    });
  } catch {
    if (timeout.aborted) throw new ApiError(504, "The request took too long. Please try again.");
    throw new ApiError(502, "Could not reach QuantEngine. Check your connection and try again.");
  }
  if (response.status === 204) return undefined as T;
  const type = response.headers.get("content-type") ?? "";
  if (!type.includes("application/json")) throw new ApiError(response.status, "The research service is unavailable.");
  const data = await response.json();
  if (!response.ok) throw new ApiError(response.status, typeof data.detail === "string"
    ? data.detail : data.detail?.map((item: { msg: string }) => item.msg).join(". ") || "Request failed.");
  return data as T;
}

export const inr = (value: number | string | null | undefined) => value == null ? "—"
  : new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 }).format(Number(value));
export const pct = (value: number | string | null | undefined) => value == null ? "—" : `${(Number(value) * 100).toFixed(2)}%`;
export const number = (value: number | null | undefined) => value == null ? "—" : new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(value);

export type Candle = { date: string; open: number; high: number; low: number; close: number; volume: number };
export type DataSource = { kind: string; source: string; as_of: string; dataset_version: string; freshness?: string };
export type Headline = { title: string; url: string; source?: string; as_of?: string };
export type Stock = {
  symbol: string; name: string; sector: string; close: number; change: number; data: DataSource;
  practice_signal?: { direction: "Buy" | "Sell" | "Hold"; reason: string } | null;
  partial_candle?: { as_of: string; classification: string };
  returns?: Record<string, number>; chart_period?: string;
  news?: Headline[] | null; fundamentals?: { source: string; ratios: { name: string; company: string; sector: string }[] } | null; candles: Candle[]; technical: Record<string, number | string | boolean | null>;
};
export type Quote = Omit<Stock, "candles" | "technical"> & { regime: string; relative_volume: number | null; volatility: number | null; breakout: boolean };
export type Profile = { name: string; mode: "beginner" | "professional"; experience?: string; objective?: string; interests?: string;
  market?: string; notifications?: boolean; starting_capital?: number; style?: string; risk_pct?: number };
export type Session = { email: string | null; demo: boolean; profile: Partial<Profile> & { onboarding_required?: boolean }; admin: boolean; workspace_id: string | null; password_enabled: boolean; registration_open?: boolean };
export type Fill = { key: string; symbol: string; side: string; shares: number; price: string; fee: string; created: number; cash_delta: string; realized: string };
export type PaperOrder = { key: string; symbol: string; side: string; shares: number; status: string;
  kind?: string; limit?: string; stop?: string; reserved_cash: string };
export type Wallet = { cash: string; equity: string; starting_cash: string; realized: string; unrealized: string; fills: Fill[];
  available_cash: string; reserved_cash: string; orders: PaperOrder[]; cursor: number; as_of: string; sessions_remaining: number;
  reconciled: boolean; holdings: { symbol: string; shares: number; available_shares: number; value: string; basis: string; unrealized: string }[] };

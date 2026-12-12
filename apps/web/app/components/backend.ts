/** Server-only configuration shared by page guards and the API gateway. */
export function backendSettings() {
  const onVercel = process.env.VERCEL === "1";
  const hosted = onVercel || process.env.QUANTENGINE_DEPLOYMENT === "production";
  const raw = process.env.QUANTENGINE_API_URL?.trim() || (hosted ? "" : "http://127.0.0.1:8001");
  const secret = process.env.QUANTENGINE_PROXY_SECRET?.trim();
  const origin = new URL(raw);
  if (
    !["http:", "https:"].includes(origin.protocol) || origin.pathname !== "/" ||
    origin.username || origin.password || origin.search || origin.hash ||
    (hosted && (origin.protocol !== "https:" || !origin.hostname.includes(".") || /^\d+\.\d+\.\d+\.\d+$/.test(origin.hostname) ||
      !secret || secret.length < 32))
  ) throw new Error("QuantEngine API gateway configuration is invalid");
  return { origin: origin.origin, secret, onVercel };
}

export function backendHeaders(headers: Headers, secret?: string) {
  if (secret) headers.set("X-QuantEngine-Proxy", secret);
  return headers;
}

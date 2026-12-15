import { backendHeaders, backendSettings } from "../../components/backend";

import { upstreamTimeoutMs } from "../../components/request-budget";

export const runtime = "nodejs";
export const maxDuration = 120;

const requestHeaders = ["accept", "content-type", "cookie", "origin", "x-quantengine-request"];
const responseHeaders = ["content-type", "content-disposition", "location", "retry-after", "www-authenticate"];

async function proxy(request: Request, { params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  if (path.some(segment => segment === "." || segment === ".." || /[/\\]/.test(segment))) {
    return Response.json({ detail: "Unknown API route" }, { status: 404 });
  }
  const timeout = AbortSignal.timeout(upstreamTimeoutMs(`/${path.join("/")}`, request.method));
  try {
    const settings = backendSettings();
    const upstream = new URL(`/${path.map(encodeURIComponent).join("/")}`, settings.origin);
    upstream.search = new URL(request.url).search;
    const headers = backendHeaders(new Headers(), settings.secret);
    for (const key of requestHeaders) {
      const value = request.headers.get(key);
      if (value !== null) headers.set(key, value);
    }
    if (settings.onVercel && settings.secret) {
      const address = request.headers.get("x-vercel-forwarded-for");
      if (address) headers.set("X-QuantEngine-Client-IP", address);
    }
    const response = await fetch(upstream, {
      method: request.method, headers, redirect: "manual", cache: "no-store",
      signal: timeout,
      body: request.method === "GET" || request.method === "HEAD" ? undefined : await request.arrayBuffer(),
    });
    if (response.headers.get("content-type")?.includes("text/html")) {
      void response.body?.cancel().catch(() => {});
      return Response.json({ detail: "The server may still be starting. Please try again shortly." }, {
        status: 503, headers: { "Cache-Control": "private, no-store" },
      });
    }
    const outgoing = new Headers({ "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff" });
    for (const key of responseHeaders) {
      const value = response.headers.get(key);
      if (value !== null) outgoing.set(key, value);
    }
    for (const cookie of response.headers.getSetCookie()) outgoing.append("Set-Cookie", cookie);
    return new Response(response.body, { status: response.status, headers: outgoing });
  } catch {
    return Response.json({ detail: timeout.aborted ? "QuantEngine took too long to respond. Please try again." : "QuantEngine is unavailable. Please try again." }, {
      status: timeout.aborted ? 504 : 502, headers: { "Cache-Control": "private, no-store" },
    });
  }
}

export { proxy as GET, proxy as HEAD, proxy as POST, proxy as PUT, proxy as PATCH, proxy as DELETE };

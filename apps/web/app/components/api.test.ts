import { afterEach, expect, test, vi } from "vitest";
import { api, inr, pct } from "./api";
afterEach(() => vi.unstubAllGlobals());

test("missing metrics stay undefined while zero is displayed", () => {
  expect(inr(null)).toBe("—");
  expect(pct(undefined)).toBe("—");
  expect(inr(0)).toBe("₹0.00");
  expect(pct(0)).toBe("0.00%");
  expect(inr(100000)).toBe("₹1,00,000.00");
});

test("mutations send the app header and parse structured validation errors", async () => {
  const fetch = vi.fn().mockResolvedValue(Response.json({ detail: [{ msg: "Choose a valid position" }] }, { status: 422 }));
  vi.stubGlobal("fetch", fetch);
  await expect(api("/trade-plan", "POST", { capital: 1 })).rejects.toThrow("Choose a valid position");
  expect(fetch).toHaveBeenCalledWith("/api/trade-plan", expect.objectContaining({
    method: "POST", body: JSON.stringify({ capital: 1 }),
    headers: expect.objectContaining({ "X-Quantengine-Request": "1" }),
  }));
});

test("empty responses and unavailable services have clear handling", async () => {
  const fetch = vi.fn().mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(new Response("Bad gateway", { status: 502, headers: { "content-type": "text/plain" } }));
  vi.stubGlobal("fetch", fetch);
  await expect(api("/auth/logout", "POST")).resolves.toBeUndefined();
  await expect(api("/markets")).rejects.toThrow("The research service is unavailable");
});

import { afterEach, expect, it, vi } from "vitest";
import { GET } from "./route";

afterEach(() => vi.unstubAllGlobals());

it.each([
  [new DOMException("internal timeout information", "TimeoutError"), 504, "The research service timed out. Please try again."],
  [new TypeError("internal network information"), 502, "The research service is unavailable. Please try again."],
])("returns a sanitized gateway error for %s", async (error, code, detail) => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(error));
  const response = await GET(new Request("http://localhost:3000/api/health"), {
    params: Promise.resolve({ path: ["health"] }),
  });
  expect(response.status).toBe(code);
  expect(response.headers.get("cache-control")).toBe("private, no-store");
  expect(await response.json()).toEqual({ detail });
});

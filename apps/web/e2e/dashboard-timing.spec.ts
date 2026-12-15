import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { performance } from "node:perf_hooks";

test("measures authenticated dashboard navigation and initial API requests", async ({ page }) => {
  const headers = { "X-QuantEngine-Request": "1" };
  const signup = await page.request.post("/api/auth/register", {
    headers,
    data: {
      name: "Dashboard timing",
      email: `timing-${randomUUID()}@example.com`,
      password: "Browser-timing-account!42",
      accepted_terms: true,
      mode: "beginner",
    },
  });
  expect(signup.status()).toBe(201);
  // The deployed baseline requires completed onboarding before the dashboard.
  expect((await page.request.put("/api/auth/mode", { headers, data: { mode: "beginner" } })).status()).toBe(200);
  const requests = new Set<string>();
  page.on("request", request => {
    const path = new URL(request.url()).pathname;
    if (path.startsWith("/api/")) requests.add(path);
  });
  for (let sample = 0; sample < 4; sample += 1) {
    requests.clear();
    const start = performance.now();
    await page.goto("/terminal/beginner", { waitUntil: "commit" });
    await expect(page.getByRole("button", { name: "Search symbols" })).toBeVisible();
    const shellMs = Math.round(performance.now() - start);
    await expect(page.getByRole("heading", { name: "Welcome, Dashboard timing" })).toBeVisible();
    await expect(page.getByText("₹1,00,000.00", { exact: true }).first()).toBeVisible();
    console.log(JSON.stringify({
      dashboardTiming: sample ? "warm browser reload" : "initial browser navigation",
      sample, shellMs, walletMs: Math.round(performance.now() - start),
      apiPaths: [...requests].sort(),
    }));
  }
});

import { expect, test, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { join } from "node:path";

const artifacts = process.env.QUANTENGINE_SCREENSHOTS;

async function capture(page: Page, name: string) {
  if (artifacts) {
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    await page.screenshot({ path: join(artifacts, name), fullPage: true, animations: "disabled" });
  }
}

async function demo(page: Page) {
  await page.goto("/");
  await expect(page.getByRole("img", { name: "Daily candlestick and volume chart" })).toBeVisible();
  await page.getByRole("button", { name: "Explore demo" }).click();
  await expect(page.getByRole("heading", { name: "Welcome, Demo analyst" })).toBeVisible();
}

test("demo dashboard, search, chart controls, watchlist and audited trade plan", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await demo(page);
  await expect(page.getByText("₹1,00,000.00").first()).toBeVisible();
  await capture(page, "quantengine-terminal.png");
  await page.getByRole("button", { name: "Search symbols" }).click();
  await page.getByPlaceholder("Search symbols or pages…").fill("Infosys");
  await page.getByRole("dialog").getByRole("button", { name: /INFY.*Infosys/ }).click();
  await expect(page.getByRole("heading", { name: "Infosys" })).toBeVisible();
  await expect(page.getByText("QuantEngine deterministic synthetic dataset")).toBeVisible();
  await page.getByRole("button", { name: "60D", exact: true }).click();
  await expect(page.getByRole("img", { name: "Daily candlestick and volume chart" })).toBeVisible();
  await page.getByRole("button", { name: "Add to watchlist" }).click();
  await expect(page.getByRole("button", { name: "Remove from watchlist" })).toBeVisible();
  await page.getByRole("link", { name: "Pre-trade research" }).click();
  await page.getByLabel("Use my hypothetical probabilities").check();
  await page.getByRole("button", { name: "Run pre-trade analysis" }).click();
  await expect(page.getByText("NO TRADE", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /Risk-constrained shares 58/ })).toBeVisible();
  await expect(page.getByRole("button", { name: /Hypothetical expectancy ₹449.50/ })).toBeVisible();
  await page.getByRole("button", { name: /Hypothetical expectancy/ }).click();
  await expect(page.getByText("shares × Σ(probability × conditional net outcome per share) − fixed costs")).toBeVisible();
  await capture(page, "quantengine-pretrade.png");
  await page.getByRole("link", { name: "Opportunity scanner" }).click();
  await page.getByLabel("Sector").selectOption("Technology");
  await expect(page.getByRole("button", { name: /TCS.*Tata/ })).toBeVisible();
  await expect(page.getByRole("button", { name: /RELIANCE.*Reliance/ })).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("persistent account settings, quiz progress and isolated paper wallet", async ({ page, browser }) => {
  const email = `test-${randomUUID()}@example.com`;
  const password = "Example-correct-1842!";
  await page.goto("/register");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Set up your workspace" })).toBeVisible();
  await page.getByLabel("Display name").fill("Anika");
  await page.getByLabel("Learning objective").fill("Understand risk");
  await page.getByRole("button", { name: "Save preferences" }).click();
  await expect(page.getByText("Preferences saved.")).toBeVisible();
  await page.getByRole("link", { name: "Trading academy" }).click();
  await page.getByRole("radio", { name: "Buy limit order" }).check();
  await page.getByRole("button", { name: "Check answer" }).click();
  await expect(page.getByText("Correct. Your progress is saved.")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Passed")).toBeVisible();
  await page.getByRole("link", { name: "Paper trading", exact: true }).click();
  await page.getByLabel("Quantity").fill("2");
  await page.getByRole("button", { name: "Submit paper order" }).click();
  await expect(page.getByRole("status")).toContainText("Filled 2 RELIANCE");
  const other = await browser.newPage();
  await demo(other);
  await other.getByRole("link", { name: "Paper trading", exact: true }).click();
  await expect(other.getByText("Your virtual portfolio is empty.")).toBeVisible();
  await other.close();
  await page.getByLabel("Side").selectOption("sell");
  await page.getByRole("button", { name: "Submit paper order" }).click();
  await expect(page.getByText("Your virtual portfolio is empty.")).toBeVisible();
  await expect(page.getByText("Cash ledger reconciled")).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/$/);
  await page.getByRole("link", { name: "Sign in" }).click();
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Welcome, Anika" })).toBeVisible();
});

test("strategy comparison, model validation, optimization and replay", async ({ page }) => {
  await demo(page);
  await page.getByRole("link", { name: "Strategy lab", exact: true }).click();
  await page.getByRole("button", { name: "Run backtests" }).click();
  await expect(page.getByRole("img", { name: "Strategy equity curves" })).toBeVisible();
  await expect(page.getByText("NO VALIDATED STRATEGY")).toBeVisible();
  await page.getByRole("button", { name: "Development", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Strategy verification" })).toBeVisible();
  await page.getByRole("link", { name: "Model evaluation", exact: true }).click();
  await page.getByRole("button", { name: "Evaluate baseline" }).click();
  await expect(page.getByText("INSUFFICIENT PREDICTIVE EVIDENCE")).toBeVisible();
  await expect(page.getByText("Log loss / baseline")).toBeVisible();
  await page.getByRole("link", { name: "Strategy optimizer" }).click();
  await page.getByLabel("Search trials").fill("3");
  await page.getByRole("button", { name: "Run optimization" }).click();
  await expect(page.getByText("Selected holdout net return")).toBeVisible();
  await page.getByRole("link", { name: "Market replay", exact: true }).click();
  await page.getByRole("button", { name: "Start replay" }).click();
  await expect(page.getByText("30 candles remaining")).toBeVisible();
  await page.getByRole("button", { name: "Queue for next open" }).click();
  await expect(page.getByText("Queued buy for 1 shares.")).toBeVisible();
  await page.getByRole("button", { name: "Reveal next candle" }).click();
  await expect(page.getByText("29 candles remaining")).toBeVisible();
  await expect(page.getByRole("cell", { name: "filled" })).toBeVisible();
});

test("responsive landing, mobile controls and synthetic exchange", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("img", { name: "Daily candlestick and volume chart" })).toBeVisible();
  await capture(page, "quantengine-landing.png");
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await capture(page, "quantengine-mobile.png");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await page.getByRole("button", { name: "Explore demo" }).click();
  await expect(page.getByRole("heading", { name: "Welcome, Demo analyst" })).toBeVisible();
  await page.getByRole("button", { name: "Open menu" }).click();
  await page.getByRole("link", { name: "Synthetic exchange" }).click();
  await page.getByRole("button", { name: "Load example book" }).click();
  await expect(page.getByRole("cell", { name: "ask-a", exact: true }).first()).toBeVisible();
  await page.getByRole("button", { name: "Submit command" }).click();
  await expect(page.getByRole("cell", { name: "fill", exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});

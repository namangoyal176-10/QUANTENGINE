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

async function createWorkspace(page: Page, mode: "beginner" | "professional" = "professional", credentials = {
  email: `workspace-${randomUUID()}@example.com`, password: "Browser-test-workspace!42",
}, name = "Test analyst") {
  await page.goto(`/register?mode=${mode}`);
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Email address", { exact: true }).fill(credentials.email);
  await page.getByLabel("Password", { exact: true }).fill(credentials.password);
  await page.getByLabel("Confirm password", { exact: true }).fill(credentials.password);
  await page.getByRole("checkbox", { name: "I accept the terms and privacy policy" }).check();
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(new RegExp(`/terminal/${mode}$`));
  await expect(page.getByRole("heading", { name: `Welcome, ${name}` })).toBeVisible();
}

test("synthetic dashboard, search, chart controls, watchlist and audited trade plan", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => {
    if (message.type() === "error" && !/401 \(Unauthorized\)/.test(message.text())) errors.push(message.text());
  });
  page.on("response", response => {
    if (response.status() >= 500) errors.push(`${response.status()} ${response.url()}`);
  });
  await createWorkspace(page);
  await expect(page.getByText("₹1,00,000.00").first()).toBeVisible();
  await capture(page, "quantengine-terminal.png");
  await page.getByRole("button", { name: "Search symbols" }).click();
  await page.getByPlaceholder("Search symbols or pages…").fill("Infosys");
  await page.getByRole("dialog").getByRole("button", { name: /INFY.*Infosys/ }).click();
  await expect(page.getByRole("heading", { name: "Infosys" })).toBeVisible();
  await expect(page.getByText("QuantEngine deterministic synthetic dataset")).toBeVisible();
  await page.getByRole("button", { name: "60D", exact: true }).click();
  await expect(page.getByRole("img", { name: "Daily candlestick and volume chart" })).toBeVisible();
  await page.getByLabel("Candle timeframe").selectOption("weekly");
  await expect(page.getByRole("img", { name: "weekly candlestick and volume chart" })).toBeVisible();
  await page.getByRole("button", { name: "Add to watchlist" }).click();
  await expect(page.getByRole("button", { name: "Remove from watchlist" })).toBeVisible();
  await page.getByRole("link", { name: "Pre-trade research" }).click();
  await page.getByLabel("Use my hypothetical probabilities").check();
  await page.getByRole("button", { name: "Analyze trade" }).click();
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
  await createWorkspace(page, "beginner", { email, password });
  await page.getByRole("link", { name: "Settings", exact: true }).click();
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
  await createWorkspace(other);
  await other.getByRole("link", { name: "Paper trading", exact: true }).click();
  await expect(other.getByText("Your virtual portfolio is empty.")).toBeVisible();
  await other.close();
  await page.getByRole("main").getByRole("combobox", { name: "Side", exact: true }).selectOption("sell");
  await page.getByRole("button", { name: "Submit paper order" }).click();
  await expect(page.getByText("Your virtual portfolio is empty.")).toBeVisible();
  await expect(page.getByText("Cash ledger reconciled")).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Email address", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Welcome, Anika" })).toBeVisible();
});

test("strategy comparison, model validation, optimization and replay", async ({ page }) => {
  await createWorkspace(page);
  await page.getByRole("link", { name: "Trading Strategies", exact: true }).click();
  await page.getByRole("button", { name: "Run backtests" }).click();
  await expect(page.getByRole("img", { name: "Strategy equity curves" })).toBeVisible();
  await expect(page.getByText("NO VALIDATED STRATEGY")).toBeVisible();
  await page.getByRole("button", { name: "Development", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Strategy verification" })).toBeVisible();
  await page.getByLabel("Strategy name").fill("Opening research");
  await page.getByRole("button", { name: "Save strategy" }).click();
  await expect(page.getByRole("button", { name: "Load Opening research" })).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Load Opening research" }).click();
  await expect(page.getByRole("status")).toHaveText("Loaded Opening research.");
  await page.getByRole("link", { name: "AI Predictions", exact: true }).click();
  await page.getByRole("button", { name: "Evaluate model" }).click();
  await expect(page.getByText("INSUFFICIENT PREDICTIVE EVIDENCE")).toBeVisible();
  await expect(page.getByText("Log loss / baseline")).toBeVisible();
  await page.getByRole("combobox", { name: "Prediction model" }).selectOption("xgboost");
  await page.getByRole("button", { name: "Evaluate model" }).click();
  await expect(page.getByRole("heading", { name: "xgboost-purged-v3" })).toBeVisible();
  await expect(page.getByText("Log loss / baseline")).toBeVisible();
  await page.getByRole("combobox", { name: "Prediction model" }).selectOption("lightgbm");
  await page.getByRole("button", { name: "Evaluate model" }).click();
  await expect(page.getByRole("heading", { name: "lightgbm-purged-v3" })).toBeVisible();
  await expect(page.getByText("Directional accuracy / prevalence baseline")).toBeVisible();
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
  await createWorkspace(page);
  await page.goto("/overview");
  await expect(page.getByRole("img", { name: "Daily candlestick and volume chart" })).toBeVisible();
  await capture(page, "quantengine-landing.png");
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await capture(page, "quantengine-mobile.png");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await page.getByRole("link", { name: "Open workspace" }).click();
  await expect(page.getByRole("heading", { name: "Welcome, Test analyst" })).toBeVisible();
  await page.getByRole("button", { name: "Open menu" }).click();
  await page.getByRole("link", { name: "Synthetic exchange" }).click();
  await page.getByRole("button", { name: "Load example book" }).click();
  await expect(page.getByRole("cell", { name: "ask-a", exact: true }).first()).toBeVisible();
  await page.getByRole("button", { name: "Submit command" }).click();
  await expect(page.getByRole("cell", { name: "fill", exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});


test("feature deep links, practice confirmation and conditional order lifecycle", async ({ page }) => {
  await createWorkspace(page);
  await page.goto("/overview");
  await page.getByRole("link", { name: /Pre-trade intelligence/ }).click();
  await expect(page.getByRole("heading", { name: "Analyze before trading" })).toBeVisible();
  await page.getByRole("button", { name: "Use latest research close" }).click();
  await expect(page.getByLabel("Entry price (₹)")).not.toHaveValue("500");
  await page.getByRole("button", { name: "Analyze trade" }).click();
  await expect(page.getByText("NO TRADE", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Practice this strategy" }).click();
  await page.getByRole("button", { name: "Calculate trade plan" }).click();
  await page.getByRole("link", { name: "Review simulated order" }).click();
  const submit = page.getByRole("button", { name: "Submit paper order" });
  await expect(submit).toBeDisabled();
  await page.getByLabel("Order type").selectOption("limit");
  await page.getByLabel("Limit or target (₹)").fill("1");
  await page.getByLabel("Confirm this simulated order").check();
  await submit.click();
  await expect(page.getByText("Order open.", { exact: false })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: "Cancel order" })).toBeVisible();
  await page.getByRole("button", { name: "Advance simulation" }).click();
  await expect(page.getByText(/59 remaining/)).toBeVisible();
  await page.getByRole("button", { name: "Cancel order" }).click();
  await expect(page.getByRole("cell", { name: "cancelled", exact: true })).toBeVisible();
});


test("all sidebar routes mount a workspace page", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => {
    if (message.type() === "error" && !/401 \(Unauthorized\)/.test(message.text())) errors.push(message.text());
  });
  page.on("response", response => {
    if (response.status() >= 500) errors.push(`${response.status()} ${response.url()}`);
  });
  await createWorkspace(page);
  const nav = page.getByRole("navigation", { name: "Workspace" });
  const links = await nav.getByRole("link").evaluateAll(items => items.map(item => ({
    title: item.textContent?.trim() ?? "", path: item.getAttribute("href")
  })));
  expect(links.length).toBeGreaterThanOrEqual(15);
  for (const link of links) {
    await nav.getByRole("link", { name: link.title, exact: true }).click();
    await expect(page).toHaveURL(new URL(link.path!, page.url()).href);
    await expect(nav.getByRole("link", { name: link.title, exact: true })).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("main").getByRole("heading", { level: 1 })).toBeVisible();
  }
  expect(errors).toEqual([]);
});

test("historical configuration, private CSV import and methodology calculation", async ({ page }) => {
  const email = `csv-${Date.now()}@example.com`;
  await createWorkspace(page, "beginner", { email, password: "local-e2e-safe-passphrase!" });
  await page.getByRole("link", { name: "Market Analysis" }).click();
  await page.getByLabel("Research data").selectOption("historical");
  await expect(page.getByRole("heading", { name: "Market data unavailable" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Switch to demo data" })).toBeVisible();
  await page.getByRole("link", { name: "Open Market Data Settings" }).click();
  await expect(page.getByRole("heading", { name: "Market Data Settings" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Download CSV template" })).toHaveAttribute("href", "/api/market-data/template");
  await page.getByRole("button", { name: "Test connection" }).click();
  await expect(page.getByText(/No CSV data is configured/).first()).toBeVisible();
  await page.getByLabel("Historical data source").fill("Authorized browser test fixture");
  await page.getByLabel("OHLCV CSV file").setInputFiles({ name: "RELIANCE.csv", mimeType: "text/csv", buffer: Buffer.from(
    "date,open,high,low,close,volume\n2025-10-01,100,110,98,105,1000\n2025-10-03,105,120,104,115,2100\n2025-10-06,115,125,112,120,2200\n") });
  await page.getByLabel("I am authorized to use this dataset here").check();
  await page.getByRole("button", { name: "Validate and import CSV" }).click();
  await expect(page.getByText("Imported 3 daily candles for RELIANCE through 2025-10-06.")).toBeVisible();
  await page.getByRole("button", { name: "Test connection" }).click();
  await expect(page.getByText("Connection verified for RELIANCE.")).toBeVisible();
  await page.getByRole("button", { name: "Open historical chart" }).click();
  await expect(page.getByRole("img", { name: "Daily candlestick chart" })).toBeVisible();
  await expect(page.getByText("Authorized browser test fixture")).toBeVisible();
  await expect(page.getByText("₹120.00", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Research data")).toHaveValue("historical");
  await expect(page.getByText("Authorized browser test fixture")).toBeVisible();
  await page.goto("/methodology");
  await page.getByRole("button", { name: "Advanced" }).click();
  await page.getByText("Targets and model training", { exact: true }).click();
  await expect(page.getByText(/Logistic regression, XGBoost and LightGBM/)).toBeVisible();
  await page.getByRole("button", { name: "Calculate example" }).click();
  await expect(page.getByText("₹449.50")).toBeVisible();
});

test("beginner learning and trading state survive switching and signing in again", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => {
    if (message.type() === "error" && !/401 \(Unauthorized\)/.test(message.text())) errors.push(message.text());
  });
  page.on("response", response => {
    if (response.status() >= 500) errors.push(`${response.status()} ${response.url()}`);
  });
  const email = `mode-${randomUUID()}@example.com`;
  const password = "Local-test-mode-passphrase!";
  await createWorkspace(page, "beginner", { email, password });
  await expect(page.getByRole("heading", { name: "Your learning roadmap" })).toBeVisible();
  await page.getByRole("link", { name: "Continue learning" }).click();
  await page.getByRole("radio", { name: "Buy limit order" }).check();
  await page.getByRole("button", { name: "Check answer" }).click();
  await expect(page.getByText("Correct. Your progress is saved.")).toBeVisible();

  await page.getByRole("button", { name: "Search symbols" }).click();
  await page.getByPlaceholder("Search symbols or pages…").fill("Infosys");
  await page.getByRole("dialog").getByRole("button", { name: /INFY.*Infosys/ }).click();
  await expect(page.getByRole("heading", { name: "Infosys" })).toBeVisible();
  await page.getByRole("button", { name: "Add to watchlist" }).click();
  await expect(page.getByRole("button", { name: "Remove from watchlist" })).toBeVisible();
  await page.getByRole("link", { name: "Pre-trade research" }).click();
  await expect(page.getByRole("heading", { name: "How to read your trade plan" })).toBeVisible();
  await page.getByRole("button", { name: "Analyze trade" }).click();
  await expect(page.getByText("NO TRADE", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Paper trading", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Your first paper order" })).toBeVisible();
  await page.getByRole("button", { name: "Submit paper order" }).click();
  await expect(page.getByRole("status")).toContainText("Filled 1 INFY");

  await page.getByRole("combobox", { name: "Workspace mode", exact: true }).selectOption("professional");
  await expect(page).toHaveURL(/\/terminal\/professional$/);
  await expect(page.getByText("Professional dashboard", { exact: true })).toBeVisible();
  await expect(page.getByText("INFY × 1")).toBeVisible();
  await page.getByRole("button", { name: "Watchlist", exact: true }).click();
  await expect(page.getByRole("button", { name: /INFY.*Infosys/ }).first()).toBeVisible();
  await page.getByRole("link", { name: "Trading Strategies", exact: true }).click();
  await page.getByRole("button", { name: "Run backtests" }).click();
  await expect(page.getByRole("img", { name: "Strategy equity curves" })).toBeVisible();
  await page.getByRole("link", { name: "AI Predictions", exact: true }).click();
  await page.getByRole("button", { name: "Evaluate model" }).click();
  await expect(page.getByText("INSUFFICIENT PREDICTIVE EVIDENCE", { exact: true })).toBeVisible();

  await page.getByRole("combobox", { name: "Sidebar workspace mode", exact: true }).selectOption("beginner");
  await expect(page).toHaveURL(/\/terminal\/beginner$/);
  await page.reload();
  await expect(page.getByText("1 of 8 passed")).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Workspace mode", exact: true })).toHaveValue("beginner");
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByLabel("Email address", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Your learning roadmap" })).toBeVisible();
  await expect(page.getByText("1 of 8 passed")).toBeVisible();
  await expect(page.getByText(/1 position/)).toBeVisible();
  expect(errors).toEqual([]);
});

test("both signed-in mode cards, functional overview links and responsive switcher", async ({ page }) => {
  await createWorkspace(page, "professional");
  await page.goto("/overview");
  await page.getByRole("button", { name: "Start Learning" }).click();
  await expect(page).toHaveURL(/\/terminal\/beginner$/);
  await expect(page.getByRole("heading", { name: "Your learning roadmap" })).toBeVisible();
  await expect(page.getByRole("img", { name: "Nifty 50 beginner price chart" })).toBeVisible();
  await capture(page, "quantengine-beginner-dashboard.png");
  await page.goto("/overview");
  await page.getByRole("button", { name: "Open Trading Terminal" }).click();
  await expect(page).toHaveURL(/\/terminal\/professional$/);
  await expect(page.getByText("Professional dashboard", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Nifty 50 chart" })).toBeVisible();
  await expect(page.getByText("₹1,00,000.00").first()).toBeVisible();
  await capture(page, "quantengine-professional-dashboard.png");

  const cases = [
    ["/terminal/markets", "Market research"], ["/terminal/pretrade", "Analyze before trading"],
    ["/terminal/strategies", "Strategy lab"], ["/terminal/academy", "Trading academy"],
    ["/terminal/paper", "Paper trading"], ["/terminal/prediction", "Model evaluation"],
    ["/about", "About QuantEngine AI"], ["/methodology", "Research methodology"],
    ["/privacy", "Privacy information"], ["/risk", "Risk disclosures"],
  ];
  for (const [href, title] of cases) {
    await page.goto("/overview");
    await page.locator(`a[href="${href}"]`).first().click();
    await expect(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
  }
  await page.goto("/overview");
  await page.getByRole("link", { name: "Platform", exact: true }).click();
  await expect(page).toHaveURL(/#features$/);
  await page.getByRole("link", { name: "Explore the platform", exact: true }).click();
  await expect(page).toHaveURL(/#features$/);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Start Learning" }).click();
  await expect(page.getByRole("heading", { name: "Your learning roadmap" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await page.getByRole("button", { name: "Open menu" }).click();
  await page.getByRole("combobox", { name: "Sidebar workspace mode" }).selectOption("professional");
  await expect(page.getByText("Professional dashboard", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});

test("sign-in from a protected feature returns to that feature and preserves professional selection", async ({ page }) => {
  const email = `return-${randomUUID()}@example.com`;
  const password = "Local-return-test-passphrase!";
  await createWorkspace(page, "professional", { email, password });
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/terminal/prediction");
  await expect(page).toHaveURL(/next=%2Fterminal%2Fprediction/);
  await page.getByLabel("Email address", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/terminal\/prediction$/);
  await expect(page.getByRole("heading", { name: "Model evaluation" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Workspace mode", exact: true })).toHaveValue("professional");
});

test("shared Live Market workspace keeps demos separate from private provider data", async ({ page }) => {
  await createWorkspace(page);
  await page.getByRole("link", { name: "Live Market", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Live Market" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Market data status" }).getByText("Demo Data", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Top gainers" })).toBeVisible();
  await page.getByRole("button", { name: "Open Nifty 50 chart" }).click();
  await expect(page.getByRole("img", { name: "Daily candlestick and volume chart" })).toBeVisible();
  await page.getByRole("link", { name: "Live Market", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Prediction monitoring" })).toBeVisible();
  await page.getByLabel("Research data").selectOption("upstox");
  await expect(page.getByText("Disconnected", { exact: true })).toBeVisible();
  await expect(page.getByText("Configure the owner account and read-only Analytics Token in Market Data Settings.")).toBeVisible();
  await page.getByRole("button", { name: "Use demo data" }).click();
  await expect(page.getByRole("region", { name: "Market data status" }).getByText("Demo Data", { exact: true })).toBeVisible();
  await page.getByRole("combobox", { name: "Workspace mode", exact: true }).selectOption("beginner");
  await page.getByRole("link", { name: "Live Market", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Daily market outlook" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Market data status" }).getByText("Demo Data", { exact: true })).toBeVisible();
});


test("mandatory auth, incorrect password, responsive registration and logout history", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Sign in", exact: true })).toBeVisible();
  await expect(page.getByText(/Continue with (Google|GitHub)/)).toHaveCount(0);
  await capture(page, "quantengine-login.png");
  expect((await page.request.get("/api/markets")).status()).toBe(401);
  await page.goto("/terminal/paper");
  await expect(page).toHaveURL(/\/login\?next=%2Fterminal%2Fpaper$/);
  await page.goto("/overview");
  await expect(page).toHaveURL(/\/login\?next=%2Foverview$/);
  await page.goto("/register");
  await expect(page.getByLabel("Full name")).toBeVisible();
  await capture(page, "quantengine-registration.png");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  const credentials = { email: `private-${randomUUID()}@example.com`, password: "Private-paper-browser-524!" };
  await createWorkspace(page, "beginner", credentials, "Private analyst");
  await page.goto("/");
  await expect(page).toHaveURL(/\/terminal\/beginner$/);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Welcome, Private analyst" })).toBeVisible();
  await page.getByLabel("Profile menu", { exact: true }).click();
  await expect(page.getByText(credentials.email)).toBeVisible();
  await expect(page.getByRole("link", { name: "Change password" })).toBeVisible();
  await page.getByRole("button", { name: "Log out", exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goBack();
  await expect(page.getByRole("heading", { name: "Sign in", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Welcome, Private analyst" })).toHaveCount(0);
  await page.getByLabel("Email address", { exact: true }).fill(credentials.email);
  await page.getByLabel("Password", { exact: true }).fill("Wrong password!");
  await page.getByRole("button", { name: "Show password" }).click();
  await expect(page.getByLabel("Password", { exact: true })).toHaveAttribute("type", "text");
  await page.getByRole("button", { name: "Hide password" }).click();
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("main").getByRole("alert")).toHaveText("Invalid email or password");
  await page.getByLabel("Password", { exact: true }).fill(credentials.password);
  await page.getByRole("checkbox", { name: "Remember me" }).check();
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).toHaveURL(/\/terminal\/beginner$/);
  expect((await page.context().cookies()).find(cookie => cookie.name === "qe_session")?.expires).toBeGreaterThan(0);
  expect((await page.request.get("/api/paper")).status()).toBe(200);
});

test("private market presentation refreshes quote status and filters authorized news", async ({ page }) => {
  await createWorkspace(page);
  await page.route("**/api/market-integrations", route => route.fulfill({
    json: { upstox: true, preferred: "upstox" },
  }));
  let snapshots = 0;
  await page.route("**/api/live-market?mode=upstox", async route => {
    const response = await route.fetch();
    const data = await response.json();
    snapshots += 1;
    data.authorized = true;
    data.data_status = snapshots === 1 ? "Delayed Data" : "Historical Data";
    data.market_status = snapshots === 1 ? "Market Open" : "Market Closed";
    data.news = [
      { title: "Company releases quarterly results", url: "https://example.com/earnings", publisher: "Test Publisher",
        as_of: "2026-12-10T10:20:00+05:30", category: "Earnings", sentiment: "Neutral",
        companies: ["INFY"], sectors: ["Technology"], evidence: [] },
      { title: "Official policy announcement", url: "https://example.com/policy", publisher: "Test Publisher",
        as_of: "2026-12-10T11:00:00+05:30", category: "RBI", sentiment: "Insufficient evidence" },
    ];
    data.benchmarks[0].quote = {
      price: 100, change: 0.01, points: 1, previous_close: 99, open: 99, high: 101, low: 98,
      as_of: "2026-12-10T15:30:00+05:30", source: "Test snapshot", classification: data.data_status,
      sparkline: [{ as_of: "2026-12-10T14:45:00+05:30", value: 99 }, { as_of: "2026-12-10T15:30:00+05:30", value: 100 }],
    };
    await route.fulfill({ response, json: data });
  });
  await page.goto("/terminal/live-market");
  await expect(page.getByLabel("Research data")).toHaveValue("upstox");
  await expect(page.getByRole("img", { name: "Nifty 50 intraday sparkline" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Major Indian indices" })).toBeVisible();
  await expect(page.getByText("Market Open", { exact: true })).toBeVisible();
  await page.getByLabel("News category").selectOption("RBI");
  await expect(page.getByRole("link", { name: "Official policy announcement" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Company releases quarterly results" })).toHaveCount(0);
  await page.getByLabel("News category").selectOption("");
  await page.getByLabel("Search news").fill("Technology");
  await expect(page.getByRole("link", { name: "Company releases quarterly results" })).toBeVisible();
  await expect(page.getByText("Market Closed", { exact: true })).toBeVisible({ timeout: 18000 });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await expect(page.getByRole("heading", { name: "Daily market outlook" })).toBeVisible();
});


test("compulsory sign-in and dashboard shell independent of market settings", async ({ page, browser }) => {
  await page.goto("/");
  await expect(page.getByText("No account required")).toHaveCount(0);
  await page.getByRole("link", { name: "Get Started" }).click();
  await expect(page).toHaveURL(/\/login$/);
  expect((await page.request.post("/api/auth/demo", { headers: { "X-QuantEngine-Request": "1" } })).status()).toBe(404);
  await page.goto("/terminal/paper");
  await expect(page).toHaveURL(/\/login\?next=%2Fterminal%2Fpaper$/);

  let releaseSettings!: () => void;
  const settings = new Promise<void>(resolve => { releaseSettings = resolve; });
  let sessionRequests = 0;
  page.on("request", request => {
    if (new URL(request.url()).pathname === "/api/auth/me") sessionRequests += 1;
  });
  await page.route("**/api/market-integrations", async route => {
    await settings;
    await route.continue();
  });
  const credentials = { email: `required-${randomUUID()}@example.com`, password: "Registered-Workspace-Browser!42" };
  try {
    await createWorkspace(page, "beginner", credentials, "Required authentication");
    await expect(page.getByRole("button", { name: "Search symbols" })).toBeVisible();
    await expect(page.getByRole("combobox", { name: "Research data" })).toBeDisabled();
    expect(sessionRequests).toBe(0);
  } finally {
    releaseSettings();
  }
  await expect(page.getByRole("combobox", { name: "Research data" })).toBeEnabled();
  const desk = await browser.newContext({ baseURL: new URL(page.url()).origin });
  try {
    expect((await desk.request.get("/api/paper")).status()).toBe(401);
    expect((await desk.request.get("/api/watchlist")).status()).toBe(401);
  } finally {
    await desk.close();
  }
  await page.reload();
  await expect(page.getByRole("heading", { name: "Welcome, Required authentication" })).toBeVisible();
  await page.getByLabel("Profile menu", { exact: true }).click();
  await page.getByRole("button", { name: "Log out", exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Email address", { exact: true }).fill(credentials.email);
  await page.getByLabel("Password", { exact: true }).fill(credentials.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Welcome, Required authentication" })).toBeVisible();
});

test("mobile navigation and dashboard remain usable when market settings fail", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 });
  let calls = 0;
  await page.route("**/api/market-integrations", async route => {
    if (calls++ === 0) {
      await route.fulfill({ status: 503, json: { detail: "The server may still be starting. Please try again shortly." } });
    } else {
      await route.continue();
    }
  });
  await createWorkspace(page, "beginner");
  await expect(page.getByText("The server may still be starting. Please try again shortly.")).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Workspace" })).toBeHidden();
  await page.getByRole("button", { name: "Retry market settings" }).click();
  await expect(page.getByRole("combobox", { name: "Research data" })).toBeEnabled();
  await page.getByRole("button", { name: "Open menu" }).click();
  const navigation = page.getByRole("navigation", { name: "Workspace" });
  await expect(navigation).toBeVisible();
  await navigation.getByRole("link", { name: "Market Analysis" }).click();
  await expect(page).toHaveURL(/\/terminal\/markets$/);
  await expect(navigation).toBeHidden();
  await expect(page.getByRole("heading", { name: "Reliance Industries" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(321);
});

test("sign-in stays available during a service restart and offers a retry", async ({ page }) => {
  let release!: () => void;
  const restart = new Promise<void>(resolve => { release = resolve; });
  let calls = 0;
  await page.route("**/api/auth/integrations", async route => {
    if (calls++ === 0) {
      await restart;
      await route.fulfill({ status: 503, json: { detail: "The server may still be starting." } });
    } else {
      await route.continue();
    }
  });
  try {
    await page.goto("/login");
    await expect(page.getByRole("status")).toContainText("Connecting to the sign-in service");
    await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeEnabled();
  } finally {
    release();
  }
  const retry = page.getByRole("button", { name: "Retry sign-in options" });
  await expect(retry).toBeVisible();
  await retry.click();
  await expect(retry).toBeHidden();
});

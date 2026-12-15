import { expect, test, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";

const outbox = process.env.QE_TEST_OUTBOX;
type FixtureMail = { to: string[]; subject: string; text: string };

function messages(email: string) {
  if (!outbox || !existsSync(outbox)) return [];
  return readFileSync(outbox, "utf8").trim().split("\n").filter(Boolean)
    .map(line => JSON.parse(line) as FixtureMail).filter(message => message.to.includes(email));
}

async function receivedLink(email: string, path: string) {
  const matching = () => messages(email).findLast(message => message.text.includes(`/${path}#token=`));
  await expect.poll(() => Boolean(matching())).toBe(true);
  const link = matching()?.text.match(new RegExp(`https?://[^\\s]+/${path}#token=[A-Za-z0-9_-]{43}`))?.[0];
  if (!link) throw new Error("Expected a valid account link in the isolated mail fixture");
  return link;
}

async function signIn(page: Page, email: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
}

test("recovery explains missing email configuration without claiming delivery", async ({ page }) => {
  test.skip(Boolean(outbox), "Run against the unconfigured application");
  await page.goto("/forgot-password");
  await expect(page.getByRole("heading", { name: "Forgot password" })).toBeVisible();
  await expect(page.getByLabel("Email address")).toBeVisible();
  await expect(page.getByRole("button", { name: "Send reset link" })).toBeDisabled();
  await expect(page.getByText("Password recovery email is not configured on this server.")).toBeVisible();
});

test("Resend-backed verification, recovery, session revocation and sign-in", async ({ page, browser }) => {
  test.skip(!outbox, "Run against the isolated Resend transport fixture");
  const email = `recovery-${randomUUID()}@example.com`;
  const oldPassword = "Old-recovery-password-428!";
  const newPassword = "Fresh-recovery-password-916!";
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Recovery Tester");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(oldPassword);
  await page.getByLabel("Confirm password", { exact: true }).fill(oldPassword);
  await page.getByRole("checkbox", { name: "I accept the terms and privacy policy" }).check();
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await expect(page).toHaveURL(/\/verify-email$/);
  await page.goto(await receivedLink(email, "verify-email"));
  await page.getByRole("button", { name: "Verify email" }).click();
  await expect(page.getByText("Email verified. Sign in to open your dashboard.")).toBeVisible();
  await expect.poll(() => messages(email).some(item => item.subject === "Welcome to QuantEngine AI")).toBe(true);

  const other = await browser.newPage();
  try {
    await signIn(other, email, oldPassword);
    await expect(other).toHaveURL(/\/terminal\/beginner$/);
    await expect(other.getByRole("heading", { name: "Welcome, Recovery Tester" })).toBeVisible();
    const originalWallet = await (await other.request.get("/api/paper")).json();

    await page.getByRole("link", { name: "Return to sign in" }).click();
    await page.getByRole("link", { name: "Forgot password" }).click();
    await expect(page.getByRole("heading", { name: "Forgot password" })).toBeVisible();
    const recoveryEmail = page.getByLabel("Email address", { exact: true });
    await recoveryEmail.fill(email);
    await expect(recoveryEmail).toHaveValue(email);
    await page.getByRole("button", { name: "Send reset link" }).click();
    await expect(page.getByText(/If an account exists and email delivery succeeds/)).toBeVisible();
    const link = await receivedLink(email, "reset-password");
    await page.goto(link);
    await expect(page.getByRole("heading", { name: "Reset password" })).toBeVisible();
    await page.getByLabel("New password", { exact: true }).fill(newPassword);
    await page.getByLabel("Confirm new password").fill(oldPassword);
    await page.getByRole("button", { name: "Show password" }).click();
    await expect(page.getByLabel("New password", { exact: true })).toHaveAttribute("type", "text");
    await page.getByRole("button", { name: "Hide password" }).click();
    await expect(page.getByText("Stronger password")).toBeVisible();
    await page.getByRole("button", { name: "Update password" }).click();
    await expect(page.getByText("Passwords must match.")).toBeVisible();
    await page.getByLabel("Confirm new password").fill(newPassword);
    await page.getByRole("button", { name: "Update password" }).click();
    await expect(page.getByText("Password updated. Sign in with your new password.")).toBeVisible();
    expect((await other.request.get("/api/paper")).status()).toBe(401);
    await expect.poll(() => messages(email).some(item => item.subject === "Your QuantEngine AI password changed")).toBe(true);
    expect((await page.request.post("/api/auth/password/reset", {
      headers: { "X-Quantengine-Request": "1" },
      data: { token: new URLSearchParams(new URL(link).hash.slice(1)).get("token"), password: oldPassword },
    })).status()).toBe(400);

    await signIn(page, email, oldPassword);
    await expect(page.getByText("Invalid email or password", { exact: true })).toBeVisible();
    await signIn(page, email, newPassword);
    await expect(page).toHaveURL(/\/terminal\/beginner$/);
    const currentWallet = await (await page.request.get("/api/paper")).json();
    expect(currentWallet.cash).toBe(originalWallet.cash);
    expect(currentWallet.holdings).toEqual(originalWallet.holdings);
    await page.goto("/terminal/settings#change-password");
    const change = page.locator("#change-password");
    await expect(change.getByRole("heading", { name: "Change password" })).toBeVisible();
    const thirdPassword = "Mobile-change-password-621!";
    await change.getByLabel("Current password", { exact: true }).fill(newPassword);
    await change.getByLabel("New password", { exact: true }).fill(thirdPassword);
    await change.getByLabel("Confirm new password", { exact: true }).fill(thirdPassword);
    await change.getByRole("button", { name: "Show passwords", exact: true }).click();
    await expect(change.getByLabel("New password", { exact: true })).toHaveAttribute("type", "text");
    await change.getByRole("button", { name: "Update password", exact: true }).click();
    await expect(change.getByText("Password updated. Other sessions were signed out.")).toBeVisible();
    await page.reload();
    await expect(change.getByRole("heading", { name: "Change password" })).toBeVisible();
    expect((await page.request.get("/api/paper")).status()).toBe(200);
    const hasHorizontalOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    expect(hasHorizontalOverflow).toBe(false);

  } finally {
    await other.close();
  }
});

import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60000,
  workers: 1,
  projects: process.env.QE_MOBILE_AUTH === "1" ? [
    { name: "Android Chrome", use: { ...devices["Pixel 7"] } },
    { name: "iPhone WebKit", use: { ...devices["iPhone 13"] } },
    { name: "iPad WebKit", use: { ...devices["iPad Mini"] } },
  ] : process.env.QE_FIREFOX === "1" ? [{ name: "Desktop Firefox", use: { ...devices["Desktop Firefox"] } }] : undefined,
  use: { baseURL: process.env.QUANTENGINE_TEST_URL ?? "http://127.0.0.1:3000", trace: "retain-on-failure", viewport: { width: 1440, height: 960 } },
});

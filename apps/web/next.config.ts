import type { NextConfig } from "next";

const config: NextConfig = {
  async headers() {
    return [{ source: "/:path*", headers: [
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "X-Frame-Options", value: "DENY" },
      { key: "Content-Security-Policy", value: "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'" },
      { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    ] }, ...["/terminal/:path*", "/overview", "/onboarding", "/login", "/register", "/forgot-password", "/reset-password", "/verify-email"].map(source => ({
      source, headers: [{ key: "Cache-Control", value: "private, no-store, max-age=0" }],
    }))];
  },
};
export default config;

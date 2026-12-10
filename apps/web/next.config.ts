import type { NextConfig } from "next";

const backend = process.env.QUANTENGINE_API_URL ?? "http://127.0.0.1:8001";
const config: NextConfig = {
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backend}/:path*` }];
  },
  async headers() {
    return [{ source: "/:path*", headers: [
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "X-Frame-Options", value: "DENY" },
      { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    ] }, ...["/terminal/:path*", "/overview", "/onboarding", "/login", "/register", "/forgot-password", "/reset-password", "/verify-email"].map(source => ({
      source, headers: [{ key: "Cache-Control", value: "private, no-store, max-age=0" }],
    }))];
  },
};
export default config;

"use client";

import dynamic from "next/dynamic";

export type { Curve } from "./chart-renderer";

export const MarketChart = dynamic(() => import("./chart-renderer").then(module => module.MarketChart), {
  ssr: false,
  loading: () => <div role="status" aria-label="Loading chart" className="skeleton" style={{ height: 220 }} />,
});

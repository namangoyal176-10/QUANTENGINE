import type { Metadata } from "next";
import { Providers } from "./components/providers";
import "./styles.css";

export const metadata: Metadata = {
  title: "QuantEngine AI | Market Research Terminal",
  description: "Understand the market before you enter it. Explore quantitative research and simulated trading.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body><Providers>{children}</Providers></body></html>;
}

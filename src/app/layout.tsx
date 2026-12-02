import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Tailwatch — a 24/7 market agent for Solana wallets",
  description:
    "Paste any Solana wallet, get a plain-language brief on what moved it, why, and what in the long tail deserves attention next. Data by CoinGecko API.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body style={{ margin: 0, background: "#0b0b0d", color: "#e8e8ea" }}>{children}</body>
    </html>
  );
}

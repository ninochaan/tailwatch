import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The CoinGecko key must never reach the browser: all CoinGecko calls go
  // through src/app/api/* server routes. No client component imports the SDK.
};

export default nextConfig;

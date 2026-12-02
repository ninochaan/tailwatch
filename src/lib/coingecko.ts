// Server-side only. Never import this from a client component — the
// CoinGecko API key must never reach the browser (a leaked key takes the
// Long Tail entry out of the running, per the Builder Kit rules).
//
// NOTE (verified 2 Dec 2026): the TypeScript SDK
// (@coingecko/coingecko-typescript v1.0.0) does NOT ship the wallet
// endpoints (/onchain/wallets/...), /news, /insights or /rwas resources,
// so Tailwatch calls the Pro API directly with fetch. Base URL + header are
// exactly as the Builder Kit documents them.

const BASE = "https://pro-api.coingecko.com/api/v3";

function key(): string {
  const k = process.env.COINGECKO_API_KEY;
  if (!k) throw new Error("COINGECKO_API_KEY is not set (see .env.example)");
  return k;
}

export async function cgGet<T>(path: string, params?: Record<string, string>): Promise<T> {
  const url = new URL(BASE + path);
  if (params) for (const [k, v] of Object.entries(params)) url.searchParams.set(k, v);
  const res = await fetch(url.toString(), {
    headers: { "x-cg-pro-api-key": key(), accept: "application/json" },
    // CoinGecko caches aggressively; a brief must be fresh.
    cache: "no-store",
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`CoinGecko ${path} -> ${res.status}: ${body.slice(0, 200)}`);
  }
  return (await res.json()) as T;
}

// --- Wrappers over the endpoints Tailwatch uses (see docs/PLAN.md §3).
// Each returns the raw API JSON; the route layer shapes it for the UI and
// records the exact CoinGecko call behind every number (attribution).

/** Top 50 holdings by value, Solana only. */
export function walletBalances(address: string) {
  return cgGet(`/onchain/wallets/${address}/balances`, { networks: "solana" });
}

/** Realized + unrealized PnL per token, Solana only. */
export function walletPnl(address: string) {
  return cgGet(`/onchain/wallets/${address}/pnl`, { networks: "solana" });
}

/** Live price + 24h change for Solana token addresses. */
export function tokenPriceSolana(addresses: string[]) {
  return cgGet(`/onchain/simple/networks/solana/token_price/${addresses.join(",")}`, {
    include_24hr_price_change: "true",
  });
}

/** Name, logo, GT score, mint/freeze authority, holders — the safety badge. */
export function tokenInfo(address: string) {
  return cgGet(`/onchain/networks/solana/tokens/${address}/info`);
}

/** Trending Solana pools. */
export function trendingPools() {
  return cgGet(`/onchain/networks/solana/trending_pools`);
}

/** Newly created Solana pools. */
export function newPools() {
  return cgGet(`/onchain/networks/solana/new_pools`);
}

/** Market news (Analyst+). */
export function marketNews() {
  return cgGet(`/news`);
}

/** Market insights (Analyst+). */
export function marketInsights() {
  return cgGet(`/insights`);
}

/** Trending search (coins, categories). */
export function trendingSearch() {
  return cgGet(`/search/trending`);
}

/** Top gainers / losers. */
export function topGainersLosers() {
  return cgGet(`/coins/top_gainers_losers`);
}

/** Screen pools by liquidity, volume, age, checks (Analyst+). */
export function megafilter(params: Record<string, string>) {
  return cgGet(`/onchain/pools/megafilter`, params);
}

/** Tokenized stocks / RWAs list. */
export function rwaList() {
  return cgGet(`/rwas/list`);
}

/** One tokenized asset + its issuers. */
export function rwaById(id: string) {
  return cgGet(`/rwas/${encodeURIComponent(id)}`);
}

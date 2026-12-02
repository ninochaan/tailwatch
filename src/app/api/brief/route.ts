import { NextRequest, NextResponse } from "next/server";
import { isSolanaAddress } from "@/lib/solana";
import { walletBalances, walletPnl, marketNews, marketInsights } from "@/lib/coingecko";

// POST /api/brief { address }
// Returns the raw CoinGecko data the brief agent works from, plus the exact
// CoinGecko call behind each block (the UI renders these as "why" links).
// The LLM brief generation itself lands in the build pass (3–5 Dec).
export async function POST(req: NextRequest) {
  const { address } = (await req.json()) as { address?: string };
  if (!address || !isSolanaAddress(address)) {
    return NextResponse.json({ error: "Provide a valid Solana wallet address." }, { status: 400 });
  }
  try {
    const [balances, pnl, news, insights] = await Promise.all([
      walletBalances(address),
      walletPnl(address),
      marketNews(),
      marketInsights(),
    ]);
    return NextResponse.json({
      address,
      sources: {
        balances: "GET /onchain/wallets/{address}/balances?networks=solana",
        pnl: "GET /onchain/wallets/{address}/pnl?networks=solana",
        news: "GET /news",
        insights: "GET /insights",
      },
      balances,
      pnl,
      news,
      insights,
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : "CoinGecko request failed";
    return NextResponse.json({ error: message }, { status: 502 });
  }
}

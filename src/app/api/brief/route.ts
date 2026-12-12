import { NextRequest, NextResponse } from "next/server";
import { isSolanaAddress } from "@/lib/solana";
import { buildBrief } from "@/lib/brief";

// POST /api/brief { address } — full Tailwatch brief: holdings, 24h
// attribution, safety checks, long-tail radar. Read-only; the CoinGecko
// key stays server-side.
export async function POST(req: NextRequest) {
  const { address } = (await req.json().catch(() => ({}))) as { address?: string };
  if (!address || !isSolanaAddress(address.trim())) {
    return NextResponse.json({ error: "Provide a valid Solana wallet address." }, { status: 400 });
  }
  try {
    return NextResponse.json(await buildBrief(address.trim()));
  } catch (err) {
    const message = err instanceof Error ? err.message : "Brief failed";
    return NextResponse.json({ error: message }, { status: 502 });
  }
}

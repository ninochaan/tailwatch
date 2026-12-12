// Tailwatch agent core (server-side). Same data path as scripts/tailwatch.py:
// holdings from public Solana RPC, prices/metadata/pools from CoinGecko API.
// Deterministic and grounded: every number traces to a named call; computed
// figures (24h contribution, concentration, thin-liquidity flag) are
// labelled as Tailwatch's own math in the UI.
import { cgGet } from "./coingecko";

const RPC = process.env.SOLANA_RPC_URL ?? "https://api.mainnet-beta.solana.com";
const TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
const TOKEN2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb";
export const WSOL = "So11111111111111111111111111111111111111112";
const MAX_PRICED = 600;
const MAJORS = [
  WSOL,
  "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
  "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
  "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
  "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
  "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm",
  "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3",
  "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R",
];

async function rpc<T>(method: string, params: unknown[]): Promise<T> {
  const res = await fetch(RPC, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
    cache: "no-store",
  });
  const body = (await res.json()) as { result?: T; error?: unknown };
  if (body.error) throw new Error(`Solana RPC ${method}: ${JSON.stringify(body.error)}`);
  return body.result as T;
}

type Holding = { mint: string; label: string; name: string; amount: number;
  price: number | null; change24h: number | null; value: number | null;
  contribution24h: number | null };

export async function buildBrief(address: string) {
  const bal = await rpc<{ value: number }>("getBalance", [address]);
  const lamports = bal.value;
  const holdings = new Map<string, { raw: bigint; decimals: number }>();
  for (const program of [TOKEN_PROGRAM, TOKEN2022_PROGRAM]) {
    const r = await rpc<{ value: any[] }>("getTokenAccountsByOwner", [
      address, { programId: program }, { encoding: "jsonParsed" },
    ]);
    for (const acct of r.value) {
      const info = acct.account.data.parsed.info;
      const raw = BigInt(info.tokenAmount.amount);
      if (raw === 0n) continue;
      const e = holdings.get(info.mint) ?? { raw: 0n, decimals: info.tokenAmount.decimals };
      e.raw += raw;
      holdings.set(info.mint, e);
    }
  }
  const held = [...holdings.keys()];
  const ordered = [...MAJORS.filter((m) => holdings.has(m)),
    ...held.filter((m) => !MAJORS.includes(m))];
  const priceMints = ordered.slice(0, MAX_PRICED);
  if (lamports > 0 && !priceMints.includes(WSOL)) priceMints.push(WSOL);

  const prices = new Map<string, { price: number; change24h: number | null }>();
  const batches: string[][] = [];
  for (let i = 0; i < priceMints.length; i += 30) batches.push(priceMints.slice(i, i + 30));
  for (let i = 0; i < batches.length; i += 5) {
   await Promise.all(batches.slice(i, i + 5).map(async (batch) => {
    const data: any = await cgGet(
      `/onchain/simple/networks/solana/token_price/${batch.join(",")}`,
      { include_24hr_price_change: "true" });
    const attrs = data.data.attributes;
    const change = attrs.h24_price_change_percentage ?? {};
    for (const [mint, raw] of Object.entries(attrs.token_prices ?? {})) {
      if (raw === null) continue;
      prices.set(mint, { price: Number(raw),
        change24h: change[mint] != null ? Number(change[mint]) : null });
    }
   }));
  }

  const amountOf = (mint: string) => {
    const h = holdings.get(mint);
    let a = h ? Number(h.raw) / 10 ** h.decimals : 0;
    if (mint === WSOL) a += lamports / 1e9;
    return a;
  };
  const byValue = priceMints.filter((m) => prices.has(m))
    .sort((a, b) => amountOf(b) * prices.get(b)!.price - amountOf(a) * prices.get(a)!.price);
  const meta = new Map<string, { name: string; symbol: string }>();
  try {
    const data: any = await cgGet(
      `/onchain/networks/solana/tokens/multi/${byValue.slice(0, 30).join(",")}`);
    for (const item of data.data ?? []) {
      const a = item.attributes ?? {};
      if (a.address) meta.set(a.address, { name: a.name ?? "", symbol: a.symbol ?? "" });
    }
  } catch { /* names are best-effort; prices already landed */ }

  const rows: Holding[] = [];
  const mints = new Set([...held, ...(lamports > 0 ? [WSOL] : [])]);
  for (const mint of mints) {
    const amount = amountOf(mint);
    const p = prices.get(mint);
    const value = p ? amount * p.price : null;
    const contribution = value !== null && p?.change24h != null && p.change24h > -100
      ? value - value / (1 + p.change24h / 100) : null;
    rows.push({ mint, amount, price: p?.price ?? null,
      change24h: p?.change24h ?? null, value, contribution24h: contribution,
      name: meta.get(mint)?.name ?? "",
      label: mint === WSOL ? "SOL" : (meta.get(mint)?.symbol || meta.get(mint)?.name
        || `${mint.slice(0, 4)}…${mint.slice(-4)}`) });
  }
  const priced = rows.filter((r) => r.value !== null)
    .sort((a, b) => (b.value ?? 0) - (a.value ?? 0));
  const unpriced = rows.filter((r) => r.value === null);
  const total = priced.reduce((s, r) => s + (r.value ?? 0), 0);
  const drivers = priced.filter((r) => r.contribution24h !== null)
    .sort((a, b) => Math.abs(b.contribution24h!) - Math.abs(a.contribution24h!)).slice(0, 5);
  const totalMove = priced.reduce((s, r) => s + (r.contribution24h ?? 0), 0);
  const notable = priced.filter((r) => r.change24h !== null
    && Math.abs(r.change24h) >= 5 && (r.value ?? 0) >= 100)
    .sort((a, b) => Math.abs(b.change24h!) - Math.abs(a.change24h!));

  // Safety check on up to 3 notable movers (CoinGecko token info).
  const safety: Record<string, unknown> = {};
  for (const r of notable.slice(0, 3)) {
    try {
      const data: any = await cgGet(`/onchain/networks/solana/tokens/${r.mint}/info`);
      const a = data.data?.attributes ?? {};
      safety[r.mint] = { label: r.label, gtScore: a.gt_score ?? null,
        mintAuthority: a.mint_authority ?? null,
        freezeAuthority: a.freeze_authority ?? null,
        isHoneypot: a.is_honeypot ?? null,
        holders: a.holders?.count ?? null };
    } catch { /* best effort */ }
  }

  // Long-tail radar.
  const poolRows = async (path: string, limit: number) => {
    const data: any = await cgGet(path);
    return (data.data ?? []).slice(0, limit).map((item: any) => {
      const a = item.attributes ?? {};
      return { name: a.name, address: a.address, createdAt: a.pool_created_at,
        reserveUsd: a.reserve_in_usd ? Number(a.reserve_in_usd) : null,
        volumeH24Usd: Number(a.volume_usd?.h24 ?? 0),
        changeH24Pct: Number(a.price_change_percentage?.h24 ?? 0) };
    });
  };
  const [trending, newPools] = await Promise.all([
    poolRows("/onchain/networks/solana/trending_pools", 5),
    poolRows("/onchain/networks/solana/new_pools", 8),
  ]);

  return {
    address, generatedAt: new Date().toISOString(),
    totalUsd: total, pricedCount: priced.length, unpricedCount: unpriced.length,
    holdings: priced.slice(0, 10), restCount: Math.max(0, priced.length - 10),
    restValueUsd: priced.slice(10).reduce((s, r) => s + (r.value ?? 0), 0),
    totalMove24hUsd: totalMove, drivers, notable: notable.slice(0, 8), safety,
    concentration: priced[0] && total
      ? { label: priced[0].label, sharePct: (priced[0].value! / total) * 100 } : null,
    radar: { trending, newPools },
    coverage: { pricedAttempted: priceMints.length, totalMints: held.length },
    sources: {
      holdings: "Solana RPC getBalance + getTokenAccountsByOwner (SPL + Token-2022)",
      prices: "GET /onchain/simple/networks/solana/token_price/{addresses}",
      names: "GET /onchain/networks/solana/tokens/multi/{addresses}",
      safety: "GET /onchain/networks/solana/tokens/{address}/info",
      radar: "GET /onchain/networks/solana/trending_pools + /new_pools",
    },
  };
}

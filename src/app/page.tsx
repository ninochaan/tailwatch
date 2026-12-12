"use client";

import { useState } from "react";

type Holding = { mint: string; label: string; amount: number; value: number | null;
  change24h: number | null; contribution24h: number | null };
type Pool = { name: string; reserveUsd: number | null; volumeH24Usd: number; changeH24Pct: number };
type Brief = {
  address: string; generatedAt: string; totalUsd: number; pricedCount: number;
  unpricedCount: number; holdings: Holding[]; restCount: number; restValueUsd: number;
  totalMove24hUsd: number; drivers: Holding[]; notable: Holding[];
  safety: Record<string, { label: string; gtScore: number | null; mintAuthority: string | null;
    freezeAuthority: string | null; isHoneypot: string | null }>;
  concentration: { label: string; sharePct: number } | null;
  radar: { trending: Pool[]; newPools: Pool[] };
  sources: Record<string, string>;
};

const usd = (v: number) => v >= 1_000_000 ? `$${v.toLocaleString("en-US", { maximumFractionDigits: 0 })}`
  : v >= 1 ? `$${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
  : `$${v.toFixed(4)}`;
const signed = (v: number) => `${v >= 0 ? "+" : "-"}${usd(Math.abs(v))}`;
const pct = (v: number | null) => v === null ? "—" : `${v >= 0 ? "+" : ""}${v.toFixed(2)}%`;
const DEMO = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM";

export default function Home() {
  const [address, setAddress] = useState("");
  const [brief, setBrief] = useState<Brief | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function runBrief(addr: string) {
    setError(""); setBrief(null); setLoading(true);
    try {
      const res = await fetch("/api/brief", { method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ address: addr }) });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error ?? "Request failed");
      setBrief(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed");
    } finally { setLoading(false); }
  }

  return (
    <main style={{ maxWidth: 760, margin: "0 auto", padding: "32px 16px 48px",
      fontFamily: "system-ui, sans-serif", lineHeight: 1.5 }}>
      <h1 style={{ marginBottom: 4 }}>Tailwatch</h1>
      <p style={{ marginTop: 0 }}>A 24/7 market agent for Solana wallets. Paste any wallet —
        get a plain-language brief: what it holds, what moved it in the last 24 hours and by
        how much, whether the movers look safe, and what in the long tail just launched.
        Read-only: no wallet connection, no signing, nothing moves.</p>
      <form onSubmit={(e) => { e.preventDefault(); runBrief(address); }}>
        <input value={address} onChange={(e) => setAddress(e.target.value)}
          placeholder="Paste a Solana wallet address"
          style={{ width: "100%", padding: 12, fontSize: 15, boxSizing: "border-box" }} />
        <div style={{ marginTop: 10, display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button type="submit" disabled={loading} style={{ padding: "10px 18px", fontSize: 15 }}>
            {loading ? "Reading the wallet…" : "Brief me"}</button>
          <button type="button" disabled={loading} style={{ padding: "10px 18px", fontSize: 15 }}
            onClick={() => { setAddress(DEMO); runBrief(DEMO); }}>
            Try a big public wallet</button>
        </div>
      </form>
      {loading && <p>Holdings from Solana RPC, prices from CoinGecko — a wallet with
        thousands of tokens takes a little longer.</p>}
      {error && <p style={{ color: "crimson" }}>{error}</p>}

      {brief && (
        <section style={{ marginTop: 28 }}>
          <h2 style={{ marginBottom: 4 }}>{usd(brief.totalUsd)} across {brief.pricedCount} priced tokens</h2>
          <p style={{ marginTop: 0, color: "#a8a8b0" }}>
            {brief.address.slice(0, 4)}…{brief.address.slice(-4)} · {new Date(brief.generatedAt).toUTCString()}
            {brief.unpricedCount > 0 && <> · {brief.unpricedCount} holdings have no CoinGecko price
              in this pass and are not counted (typical for very new or illiquid long-tail tokens)</>}
          </p>

          <h3>Why it moved (last 24h)</h3>
          <p>Priced holdings are {brief.totalMove24hUsd >= 0 ? "up" : "down"} about{" "}
            <strong>{usd(Math.abs(brief.totalMove24hUsd))}</strong> on the day
            (estimated from CoinGecko 24h changes — Tailwatch math, not a CoinGecko field).
            {brief.concentration && brief.concentration.sharePct >= 30 &&
              <> {brief.concentration.label} is {brief.concentration.sharePct.toFixed(0)}% of
              this wallet, so one token decides the day.</>}</p>
          <ul>
            {brief.drivers.filter((d) => Math.abs(d.contribution24h ?? 0) >= 0.01).map((d) => (
              <li key={d.mint}><strong>{d.label}</strong>: {signed(d.contribution24h ?? 0)}{" "}
                ({pct(d.change24h)} on a {usd(d.value ?? 0)} position)</li>
            ))}
          </ul>

          <h3>Top holdings</h3>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
            <thead><tr style={{ textAlign: "left", borderBottom: "1px solid #444" }}>
              <th>Token</th><th>Amount</th><th>Value</th><th>Share</th><th>24h</th></tr></thead>
            <tbody>
              {brief.holdings.map((h) => (
                <tr key={h.mint} style={{ borderBottom: "1px solid #26262c" }}>
                  <td><strong>{h.label}</strong></td>
                  <td>{h.amount.toLocaleString("en-US", { maximumFractionDigits: 2 })}</td>
                  <td>{usd(h.value ?? 0)}</td>
                  <td>{brief.totalUsd ? ((h.value ?? 0) / brief.totalUsd * 100).toFixed(1) : "0"}%</td>
                  <td>{pct(h.change24h)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {brief.restCount > 0 && <p>…and {brief.restCount} more priced tokens worth{" "}
            {usd(brief.restValueUsd)} combined.</p>}

          {Object.keys(brief.safety).length > 0 && (<>
            <h3>Safety check on the notable movers</h3>
            <ul>
              {Object.values(brief.safety).map((s) => {
                const flags = [
                  s.mintAuthority && s.mintAuthority !== "no" ? "mint authority still live" : null,
                  s.freezeAuthority && s.freezeAuthority !== "no" ? "freeze authority still live" : null,
                  s.isHoneypot === "yes" ? "flagged as honeypot" : null,
                ].filter(Boolean);
                return <li key={s.label}><strong>{s.label}</strong>:{" "}
                  {s.gtScore !== null ? `GT score ${s.gtScore.toFixed(0)}/100` : "no GT score"},{" "}
                  {flags.length ? flags.join("; ") : "no authority or honeypot flags"}.</li>;
              })}
            </ul>
          </>)}

          <h3>Long-tail radar</h3>
          <p style={{ marginBottom: 4 }}><strong>Trending Solana pools:</strong></p>
          <ul style={{ marginTop: 0 }}>
            {brief.radar.trending.map((p) => (
              <li key={p.name}>{p.name}: 24h {pct(p.changeH24Pct)}, volume {usd(p.volumeH24Usd)},
                liquidity {usd(p.reserveUsd ?? 0)}</li>
            ))}
          </ul>
          <p style={{ marginBottom: 4 }}><strong>Just launched</strong> (Tailwatch flags
            liquidity under $10,000 as thin — easy to move, hard to exit):</p>
          <ul style={{ marginTop: 0 }}>
            {brief.radar.newPools.map((p, i) => (
              <li key={`${p.name}-${i}`}>{p.name}: liquidity {usd(p.reserveUsd ?? 0)},
                24h volume {usd(p.volumeH24Usd)}
                {(p.reserveUsd ?? 0) < 10_000 && <strong> — thin</strong>}</li>
            ))}
          </ul>
          <p>Radar is a watchlist, not a recommendation.</p>

          <h3>Sources</h3>
          <ul style={{ fontSize: 13 }}>
            {Object.entries(brief.sources).map(([k, v]) => (
              <li key={k}><strong>{k}:</strong> <code>{v}</code></li>
            ))}
          </ul>
        </section>
      )}
      <footer style={{ marginTop: 48, fontSize: 13, color: "#a8a8b0" }}>
        Data by CoinGecko API · Scores and labels computed by Tailwatch are not CoinGecko fields.
      </footer>
    </main>
  );
}

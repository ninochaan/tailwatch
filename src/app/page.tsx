"use client";

import { useState } from "react";

type Brief = {
  address: string;
  sources: Record<string, string>;
  balances: unknown;
  pnl: unknown;
  news: unknown;
  insights: unknown;
};

export default function Home() {
  const [address, setAddress] = useState("");
  const [brief, setBrief] = useState<Brief | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function runBrief() {
    setError("");
    setBrief(null);
    setLoading(true);
    try {
      const res = await fetch("/api/brief", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ address }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error ?? "Request failed");
      setBrief(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main style={{ maxWidth: 720, margin: "0 auto", padding: "24px 16px", fontFamily: "system-ui, sans-serif" }}>
      <h1>Tailwatch</h1>
      <p>Your 24/7 market agent for Solana wallets. Paste any wallet — get a plain-language brief on what moved it, why, and what in the long tail deserves attention next.</p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          runBrief();
        }}
      >
        <input
          value={address}
          onChange={(e) => setAddress(e.target.value)}
          placeholder="Paste a Solana wallet address"
          style={{ width: "100%", padding: 10, fontSize: 15 }}
        />
        <button type="submit" disabled={loading} style={{ marginTop: 10, padding: "10px 18px", fontSize: 15 }}>
          {loading ? "Reading your wallet…" : "Brief me"}
        </button>
      </form>
      {error && <p style={{ color: "crimson" }}>{error}</p>}
      {brief && (
        <section style={{ marginTop: 24 }}>
          <h2>Wallet data for {brief.address}</h2>
          <p>Every number below comes from a CoinGecko API call — the call is named next to it.</p>
          <ul>
            {Object.entries(brief.sources).map(([key, call]) => (
              <li key={key}>
                <strong>{key}:</strong> <code>{call}</code>
              </li>
            ))}
          </ul>
          <details>
            <summary>Raw data (balances / PnL / news / insights)</summary>
            <pre style={{ whiteSpace: "pre-wrap", wordBreak: "break-word", fontSize: 12 }}>
              {JSON.stringify({ balances: brief.balances, pnl: brief.pnl }, null, 2)}
            </pre>
          </details>
          <p><em>Scores, labels and any trading calls shown here are computed by Tailwatch, not CoinGecko fields.</em></p>
        </section>
      )}
      <footer style={{ marginTop: 48, fontSize: 13, color: "#666" }}>Data by CoinGecko API</footer>
    </main>
  );
}

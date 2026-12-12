# Tailwatch — a 24/7 market agent for Solana wallets

Paste any Solana wallet address. Tailwatch reads what the wallet holds,
prices it with CoinGecko, and writes a plain-language brief: what moved
the wallet in the last 24 hours and by how many dollars, whether the
tokens that moved look safe, and what in the long tail just launched —
with thin-liquidity pools flagged before you touch them.

It is read-only. No wallet connection, no signing, no funds move. It
works on any address, including one you are only watching.

Built for **Long Tail — a CoinGecko API Hackathon on Solana** (Superteam
Earn × CoinGecko API), **AI Agents track**. Everything here was built
during the hackathon window (1–15 Dec 2026); submissions close
15 Dec 2026, 23:59 UTC.

## Run it

You need a CoinGecko API key (Analyst plan; free for registered Long
Tail builders until 31 Dec 2026).

Web app:

```bash
cp .env.example .env.local   # fill in COINGECKO_API_KEY
npm install
npm run dev                  # http://localhost:3000
```

Agent CLI (Python 3, standard library only — no install):

```bash
export COINGECKO_API_KEY=your-key
python3 scripts/tailwatch.py <solana-wallet-address>           # brief + why it moved
python3 scripts/tailwatch.py <solana-wallet-address> --radar   # + trending/new pools
python3 scripts/tailwatch.py <solana-wallet-address> --json
python3 scripts/tailwatch.py <solana-wallet-address> --watch 3600
```

`--watch` is the 24/7 mode: it re-checks the wallet every hour and
prints only what changed since the last check (value moves, positions
up or down 5%+, new or vanished holdings). Run it under cron, systemd,
or a spare terminal and the agent reports on its own — nobody has to
ask. State lives in `~/.tailwatch-state.json`.

Try it on a big public wallet (Binance's Solana hot wallet — a stress
test with 3,000+ tokens):

```bash
python3 scripts/tailwatch.py 9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM --radar
```

A normal wallet briefs in seconds. A mega-wallet like that one prices
600 mints (well-known tokens first) and takes longer; the brief states
its coverage instead of silently understating the total.

## What the brief contains

- **Holdings** — total priced value, top 10 with amount, value, wallet
  share and 24h change, plus an honest count of holdings with no
  CoinGecko price in the pass.
- **Why it moved** — the wallet's estimated 24h dollar move and the
  five holdings that drove it, plus a concentration warning when one
  token is 30%+ of the wallet. This is Tailwatch math on CoinGecko's
  24h changes, and the brief says so.
- **Safety check** — for tokens that moved 5%+ on a position worth
  $100+, CoinGecko's GT score and mint/freeze-authority and honeypot
  flags.
- **Long-tail radar** — trending Solana pools and the newest pools,
  with liquidity under $10,000 flagged as thin (Tailwatch's rule,
  stated in the output). A watchlist, not a recommendation.

## How CoinGecko API is used

CoinGecko is the data core — every price, name, safety field and pool
in the brief comes from it, and the brief names the call behind each
block:

- Prices + 24h change: `GET /onchain/simple/networks/solana/token_price/{addresses}` (batches of 30, 5-wide)
- Names/symbols: `GET /onchain/networks/solana/tokens/multi/{addresses}`
- Safety (GT score, authorities, honeypot, holders): `GET /onchain/networks/solana/tokens/{address}/info`
- Radar: `GET /onchain/networks/solana/trending_pools`, `GET /onchain/networks/solana/new_pools`

All calls run server-side (Next.js API route / CLI). The API key never
reaches the browser and is never committed — see `.env.example`.

## How Solana is used

Holdings come from Solana itself: `getBalance` and
`getTokenAccountsByOwner` (both the SPL Token and Token-2022 programs,
`jsonParsed`) against the public RPC
(`https://api.mainnet-beta.solana.com`, override with
`SOLANA_RPC_URL`). Native SOL and wrapped SOL are merged into one
position. All token and pool data is Solana onchain data through
CoinGecko's onchain endpoints (network `solana`).

## Screenshots

Real output from 12 Dec 2026, briefing the public wallet above.
Numbers move; the shape is the point.

![Wallet brief](https://warungpay.43.228.213.52.sslip.io/tailwatch/screenshot-brief.png)
![Why it moved + safety check](https://warungpay.43.228.213.52.sslip.io/tailwatch/screenshot-attribution.png)
![Long-tail radar](https://warungpay.43.228.213.52.sslip.io/tailwatch/screenshot-radar.png)

## Demo

- Demo page (video, screenshots, sample live brief):
  https://warungpay.43.228.213.52.sslip.io/tailwatch/
- Demo video (88 seconds):
  https://warungpay.43.228.213.52.sslip.io/tailwatch/tailwatch-demo.mp4
- Sample live brief:
  https://warungpay.43.228.213.52.sslip.io/tailwatch/sample-brief-20261212.txt

## Notes

- Scores, labels and estimates computed by Tailwatch (24h dollar
  contribution, concentration, thin-liquidity flag) are not CoinGecko
  fields, and are labelled as Tailwatch's own math wherever they appear.
- Data by CoinGecko API — attribution is shown wherever data appears.
- No trading advice. The radar is a watchlist; the brief is a report.

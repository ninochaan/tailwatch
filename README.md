# Tailwatch — a 24/7 market agent for Solana wallets

Paste any Solana wallet, get a plain-language brief on what moved it, why, and what in the long tail deserves attention next.

Built for **Long Tail — a CoinGecko API Hackathon on Solana** (Superteam Earn × CoinGecko API), **AI Agents track**. Build window 1–15 Dec 2026; submissions close 15 Dec 2026, 23:59 UTC.

## Setup

```bash
cp .env.example .env   # fill in COINGECKO_API_KEY (Analyst plan, free for registered builders)
npm install
npm run dev            # http://localhost:3000
```

## How CoinGecko API is used

CoinGecko API is the data core of Tailwatch — every number on screen comes from it, and the UI names the exact call behind each block:

- Wallet holdings + value: `GET /onchain/wallets/{address}/balances?networks=solana`
- Wallet PnL per token: `GET /onchain/wallets/{address}/pnl?networks=solana`
- Wallet trades / transfers: `GET /onchain/networks/solana/wallets/{address}/trades`, `.../transfers`
- Token safety + logos: `GET /onchain/networks/solana/tokens/{address}/info`, `/tokens/multi/{addresses}`
- Live price + 24h change: `GET /onchain/simple/networks/solana/token_price/{addresses}`
- New / trending pools: `GET /onchain/networks/solana/new_pools`, `/trending_pools`
- Pool screening: `GET /onchain/pools/megafilter`
- News + insights: `GET /news`, `GET /insights`
- Movers: `GET /search/trending`, `GET /coins/top_gainers_losers`
- Price history (for "why it moved" attribution): `GET /coins/{id}/market_chart/range`
- Tokenized stocks / RWAs: `GET /rwas/list`, `/rwas/{id}`, `/rwas/{id}/tickers`, `/rwas/issuers/{id}`

All CoinGecko calls run server-side (`src/app/api/*`); the API key never reaches the browser.

## How Solana is used

All wallet and token data is Solana onchain data, read through CoinGecko's onchain endpoints. Users can paste any Solana address or connect a Solana wallet (Phantom, read-only — address only, no signing). No transactions are made and no funds move.

## Notes

- Scores, labels and any trading calls shown in Tailwatch are computed by Tailwatch, not CoinGecko fields.
- Data by CoinGecko API — attribution is shown wherever data appears.

## Screenshots

(TODO — 2 to 4 screenshots land in the 8–9 Dec milestone.)

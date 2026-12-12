#!/usr/bin/env python3
"""Tailwatch — Milestone 1: wallet lookup end-to-end.

Given a Solana wallet address, produce a plain-language brief of what the
wallet holds and what moved in the last 24h.

Data path (all read-only, no signing, no wallet connection):
  1. Holdings  — public Solana RPC (`getBalance` + `getTokenAccountsByOwner`
                 for the SPL Token and Token-2022 programs, jsonParsed).
  2. Prices    — CoinGecko Pro API onchain simple token price
                 (`/onchain/simple/networks/solana/token_price/{addresses}`
                 with 24h change), plus token names/symbols from
                 `/onchain/networks/solana/tokens/multi/{addresses}`.
  3. Brief     — a deterministic plain-language summary (holdings, values,
                 notable 24h moves). No LLM yet; that is a later milestone.

CoinGecko access, in order:
  a. If `COINGECKO_API_KEY` is set in the environment, call the Pro API
     directly with it (this is how the deployed app runs — see .env.example).
  b. Otherwise, if the local Muse CoinGecko connector helper is present
     (`~/workspace/custom-connectors/custom.coingecko/bin/coingecko_api.py`),
     import and call it — the key stays inside the connector store and never
     appears in this file, in arguments, or in output.
Never hard-code a key here: a leaked key takes the Long Tail entry out of
the running (Builder Kit rules).

Usage:
  python3 scripts/wallet_brief.py <solana-wallet-address> [--json]

Env:
  SOLANA_RPC_URL     override the public RPC endpoint
  COINGECKO_API_KEY  optional, see above
"""

import importlib.util
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

RPC_URL = os.environ.get("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
WSOL_MINT = "So11111111111111111111111111111111111111112"
CG_HELPER = os.path.expanduser(
    "~/workspace/custom-connectors/custom.coingecko/bin/coingecko_api.py"
)
PRICE_BATCH = 30        # addresses per CoinGecko price call
META_TOP = 30           # metadata fetched for the top-value mints only
MAX_PRICED_MINTS = 600  # pricing budget for very large wallets (see MAJORS)
NOTABLE_PCT = 5.0       # |24h change| at/above this is "notable"
NOTABLE_MIN_USD = 100.0 # ...when the position is worth at least this

# Well-known Solana mints, used ONLY to order pricing priority for wallets
# holding more mints than the pricing budget (exchange hot wallets can hold
# thousands of dust/spam mints). A mint not held is simply never priced.
MAJORS = [
    WSOL_MINT,
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT
    "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",   # JUP
    "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",  # BONK
    "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm",  # WIF
    "jtojtomepa8beP8AuQc6eXt5FriJwfFMwQx2v2f9mCL",   # JTO
    "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3",  # PYTH
    "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R",  # RAY
    "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr",  # POPCAT
    "WENWENvqqNya429ubCdR81ZmD69brwQaaBYY6p3LCpk",   # WEN
    "ukHH6c7mMyiWCf1b9pnWe25TSpkDDt3H5pQZgZ74J82",   # BOME
    "MEW1gQWJ3nEXg2qgERiKu7FAFj79PHvQVREQUzScPP5",   # MEW
    "7vfCXTUXx5WJV5JADk17DUJ4ksgau7utNKj4b963voxs",  # ETH (Wormhole)
    "hntyVP6YFm1Hg25TN9WGLqM12b8TQmcknKrdu1oxWux",   # HNT
]


# --------------------------------------------------------------------------
# Solana RPC (public, read-only)
# --------------------------------------------------------------------------

def _rpc_urllib(payload):
    req = urllib.request.Request(
        RPC_URL,
        data=payload,
        headers={
            "content-type": "application/json",
            "user-agent": "tailwatch/0.1 (milestone-1 wallet brief)",
        },
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.loads(resp.read())


def _rpc_curl(payload):
    # Fallback transport: some proxies cut large chunked responses short for
    # urllib (IncompleteRead); curl rides through them.
    proc = subprocess.run(
        [
            "curl", "-sS", "--retry", "2", "--max-time", "120",
            "-X", "POST", RPC_URL,
            "-H", "content-type: application/json",
            "--data-binary", "@-",
        ],
        input=payload,
        capture_output=True,
        timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"curl RPC failed: {proc.stderr.decode()[:200]}")
    return json.loads(proc.stdout)


def rpc(method, params, tries=4):
    payload = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    ).encode()
    last = None
    for attempt in range(tries):
        try:
            body = _rpc_curl(payload) if attempt >= 2 else _rpc_urllib(payload)
            if "error" in body:
                raise RuntimeError(f"RPC {method} error: {body['error']}")
            return body["result"]
        except Exception as exc:  # public RPC through a proxy: retry patiently
            last = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"RPC {method} failed after {tries} tries: {last}")


def fetch_holdings(address):
    """Return {mint: {"raw": int, "decimals": int}} plus native SOL lamports."""
    lamports = rpc("getBalance", [address])["value"]
    holdings = {}
    for program in (TOKEN_PROGRAM, TOKEN2022_PROGRAM):
        result = rpc(
            "getTokenAccountsByOwner",
            [address, {"programId": program}, {"encoding": "jsonParsed"}],
        )
        for acct in result["value"]:
            info = acct["account"]["data"]["parsed"]["info"]
            amount = info["tokenAmount"]
            raw = int(amount["amount"])
            if raw == 0:
                continue
            mint = info["mint"]
            entry = holdings.setdefault(
                mint, {"raw": 0, "decimals": amount["decimals"]}
            )
            entry["raw"] += raw
    return lamports, holdings


# --------------------------------------------------------------------------
# CoinGecko (via env key if present, else the local connector helper)
# --------------------------------------------------------------------------

_helper_mod = None
_helper_checked = False


def _load_helper():
    global _helper_mod, _helper_checked
    if _helper_checked:
        return _helper_mod
    _helper_checked = True
    if os.path.exists(CG_HELPER):
        spec = importlib.util.spec_from_file_location("coingecko_api", CG_HELPER)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _helper_mod = mod
    return _helper_mod


def cg_get(path):
    """GET a CoinGecko Pro API path; return parsed `data` payload."""
    key = os.environ.get("COINGECKO_API_KEY")
    if key:
        req = urllib.request.Request(
            "https://pro-api.coingecko.com/api/v3" + path,
            headers={"accept": "application/json", "x-cg-pro-api-key": key},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())
    mod = _load_helper()
    if mod is None:
        raise RuntimeError(
            "No CoinGecko access: set COINGECKO_API_KEY or run where the "
            "local CoinGecko connector helper is installed."
        )
    status, data = mod.get(path)
    if status != 200:
        raise RuntimeError(f"CoinGecko {path} -> {status}: {str(data)[:200]}")
    return data


def _price_batch(batch):
    data = cg_get(
        "/onchain/simple/networks/solana/token_price/"
        + ",".join(batch)
        + "?include_24hr_price_change=true"
    )
    attrs = data["data"]["attributes"]
    change = attrs.get("h24_price_change_percentage") or {}
    prices = {}
    for mint, raw_price in (attrs.get("token_prices") or {}).items():
        if raw_price is None:
            continue  # CoinGecko lists some mints with a null price
        prices[mint] = {
            "price": float(raw_price),
            "change24h": (
                float(change[mint]) if change.get(mint) is not None else None
            ),
        }
    return prices


def fetch_prices(mints):
    """Return {mint: {"price": float, "change24h": float|None}}.
    Batches run 5-wide: a 600-mint wallet is 20 calls, and serial calls
    made a big-wallet brief take minutes."""
    _load_helper()  # load once before threads race the lazy loader
    batches = [mints[i:i + PRICE_BATCH] for i in range(0, len(mints), PRICE_BATCH)]
    prices = {}
    with ThreadPoolExecutor(max_workers=5) as pool:
        for part in pool.map(_price_batch, batches):
            prices.update(part)
    return prices


def fetch_metadata(mints):
    """Return {mint: {"name": str, "symbol": str}} (best effort)."""
    meta = {}
    for i in range(0, len(mints), META_TOP):
        batch = mints[i : i + META_TOP]
        try:
            data = cg_get(
                "/onchain/networks/solana/tokens/multi/" + ",".join(batch)
            )
        except Exception:
            continue
        for item in data.get("data") or []:
            attrs = item.get("attributes") or {}
            addr = attrs.get("address")
            if addr:
                meta[addr] = {
                    "name": attrs.get("name") or "",
                    "symbol": attrs.get("symbol") or "",
                }
    return meta


# --------------------------------------------------------------------------
# Brief
# --------------------------------------------------------------------------

def fmt_usd(v):
    if v >= 1_000_000:
        return f"${v:,.0f}"
    if v >= 1:
        return f"${v:,.2f}"
    if v > 0:
        return f"${v:,.4f}"
    return "$0"


def fmt_amount(v):
    if v >= 1_000_000:
        return f"{v:,.0f}"
    if v >= 1:
        return f"{v:,.2f}"
    return f"{v:,.6f}".rstrip("0").rstrip(".")


def short(addr):
    return f"{addr[:4]}…{addr[-4:]}" if len(addr) > 10 else addr


def build_brief(address, lamports, holdings, prices, meta, coverage):
    priced_attempted, total_mints = coverage
    rows = []
    sol_amount = lamports / 1e9
    for mint, h in holdings.items():
        amount = h["raw"] / (10 ** h["decimals"])
        if mint == WSOL_MINT:
            amount += sol_amount  # wrapped SOL + native SOL are the same asset
        p = prices.get(mint)
        value = amount * p["price"] if p else None
        m = meta.get(mint) or {}
        label = m.get("symbol") or (m.get("name") or short(mint))
        if mint == WSOL_MINT:
            label = "SOL"
        rows.append(
            {
                "mint": mint,
                "label": label,
                "name": m.get("name", ""),
                "amount": amount,
                "price": p["price"] if p else None,
                "change24h": p["change24h"] if p else None,
                "value": value,
            }
        )
    if sol_amount > 0 and WSOL_MINT not in holdings:
        p = prices.get(WSOL_MINT)
        rows.append(
            {
                "mint": WSOL_MINT,
                "label": "SOL",
                "name": "Solana",
                "amount": sol_amount,
                "price": p["price"] if p else None,
                "change24h": p["change24h"] if p else None,
                "value": sol_amount * p["price"] if p else None,
            }
        )
    priced = [r for r in rows if r["value"] is not None]
    unpriced = [r for r in rows if r["value"] is None]
    priced.sort(key=lambda r: r["value"], reverse=True)
    total = sum(r["value"] for r in priced)

    now = datetime.now(timezone.utc).strftime("%a %d %b %Y, %H:%M UTC")
    lines = []
    lines.append(f"Tailwatch brief — wallet {short(address)}")
    lines.append(f"{now} · full address: {address}")
    lines.append("")
    lines.append(
        f"This wallet holds {fmt_usd(total)} in priced assets across "
        f"{len(priced)} tokens"
        + (f", plus {len(unpriced)} tokens without a price in this pass." if unpriced else ".")
    )
    if priced:
        lines.append("")
        lines.append("Top holdings:")
    for r in priced[:10]:
        share = (r["value"] / total * 100) if total else 0
        chg = (
            f" · 24h {r['change24h']:+.2f}%"
            if r["change24h"] is not None
            else ""
        )
        lines.append(
            f"- {r['label']}: {fmt_amount(r['amount'])} = {fmt_usd(r['value'])}"
            f" ({share:.1f}% of the wallet){chg}"
        )
    rest = priced[10:]
    if rest:
        lines.append(
            f"- …and {len(rest)} more priced tokens worth "
            f"{fmt_usd(sum(r['value'] for r in rest))} combined."
        )
    notable = [
        r
        for r in priced
        if r["change24h"] is not None
        and abs(r["change24h"]) >= NOTABLE_PCT
        and r["value"] >= NOTABLE_MIN_USD
    ]
    notable.sort(key=lambda r: abs(r["change24h"]), reverse=True)
    lines.append("")
    if notable:
        lines.append("Notable moves in the last 24h:")
        for r in notable[:8]:
            direction = "up" if r["change24h"] > 0 else "down"
            lines.append(
                f"- {r['label']} is {direction} {abs(r['change24h']):.1f}% "
                f"(position now {fmt_usd(r['value'])})."
            )
    else:
        lines.append("No notable moves: nothing this wallet holds moved "
                     f"{NOTABLE_PCT:.0f}% or more in the last 24h.")
    if unpriced:
        lines.append("")
        lines.append(
            f"{len(unpriced)} holding(s) are not priced in this pass (no "
            "CoinGecko price, or beyond this pass's pricing budget) and are "
            "not counted in the total — typical for very new or illiquid "
            "long-tail tokens."
        )
    if priced_attempted < total_mints:
        lines.append("")
        lines.append(
            f"Note: this wallet holds {total_mints:,} different tokens; "
            f"this pass priced {priced_attempted:,} of them (well-known "
            "tokens first). The remainder are almost entirely dust and "
            "spam airdrops, so the totals above cover the priced set only."
        )
    lines.append("")
    lines.append(
        "Sources: holdings from the public Solana RPC "
        "(getBalance + getTokenAccountsByOwner); prices and 24h changes "
        "from CoinGecko /onchain/simple/networks/solana/token_price. "
        "Data by CoinGecko API."
    )
    return "\n".join(lines), {
        "address": address,
        "generated_at_utc": now,
        "total_usd": total,
        "priced_count": len(priced),
        "unpriced_count": len(unpriced),
        "holdings": priced + unpriced,
    }


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        print("usage: wallet_brief.py <solana-wallet-address> [--json]")
        return 2
    address = args[0].strip()
    if not (32 <= len(address) <= 44) or not address.isalnum():
        print(f"error: '{address}' does not look like a Solana address")
        return 2

    lamports, holdings = fetch_holdings(address)
    held = list(holdings.keys())
    # Price well-known tokens first so a huge wallet's real holdings are
    # covered even when the pricing budget cannot reach every dust mint.
    ordered = [m for m in MAJORS if m in holdings] + [
        m for m in held if m not in MAJORS
    ]
    price_mints = ordered[:MAX_PRICED_MINTS]
    if lamports > 0 and WSOL_MINT not in price_mints:
        price_mints.append(WSOL_MINT)
    prices = fetch_prices(price_mints) if price_mints else {}

    # Metadata (names/symbols) only for the mints that matter: the top
    # META_TOP by value, plus native SOL.
    def amount_of(mint):
        h = holdings.get(mint)
        return h["raw"] / (10 ** h["decimals"]) if h else 0.0

    by_value = sorted(
        (m for m in price_mints if m in prices),
        key=lambda m: amount_of(m) * prices[m]["price"],
        reverse=True,
    )
    meta_mints = by_value[:META_TOP]
    if lamports > 0 and WSOL_MINT in prices and WSOL_MINT not in meta_mints:
        meta_mints.append(WSOL_MINT)
    meta = fetch_metadata(meta_mints) if meta_mints else {}
    brief, structured = build_brief(
        address,
        lamports,
        holdings,
        prices,
        meta,
        coverage=(len(price_mints), len(held)),
    )
    if "--json" in argv:
        print(json.dumps(structured, indent=2, default=str))
    else:
        print(brief)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

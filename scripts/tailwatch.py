#!/usr/bin/env python3
"""Tailwatch agent — wallet brief + why-it-moved + long-tail radar + watch mode.

Read-only. No wallet connection, no signing, no funds move. Every number
comes from Solana RPC (holdings) or a named CoinGecko API call; anything
computed here (24h dollar contribution, concentration, safety labels) is
labelled as Tailwatch's own math, not a CoinGecko field.

Usage:
  python3 scripts/tailwatch.py <wallet>              # brief + attribution
  python3 scripts/tailwatch.py <wallet> --radar      # + trending/new pools
  python3 scripts/tailwatch.py <wallet> --json
  python3 scripts/tailwatch.py <wallet> --watch 3600 # re-brief hourly,
        print only what changed since the last run (state in
        ~/.tailwatch-state.json). Ctrl-C to stop. This is the 24/7 mode:
        run it under cron/systemd/a spare terminal and it reports moves
        on its own, without anyone asking.

CoinGecko access: COINGECKO_API_KEY env var, else the local connector
helper (see wallet_brief.py). Never hard-code a key.
"""
import json
import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wallet_brief as wb  # noqa: E402

STATE = os.path.expanduser("~/.tailwatch-state.json")


def brief_data(address):
    lamports, holdings = wb.fetch_holdings(address)
    held = list(holdings.keys())
    ordered = [m for m in wb.MAJORS if m in holdings] + [m for m in held if m not in wb.MAJORS]
    price_mints = ordered[: wb.MAX_PRICED_MINTS]
    if lamports > 0 and wb.WSOL_MINT not in price_mints:
        price_mints.append(wb.WSOL_MINT)
    prices = wb.fetch_prices(price_mints) if price_mints else {}

    def amount_of(mint):
        h = holdings.get(mint)
        return h["raw"] / (10 ** h["decimals"]) if h else 0.0

    by_value = sorted(
        (m for m in price_mints if m in prices),
        key=lambda m: amount_of(m) * prices[m]["price"], reverse=True)
    meta_mints = by_value[: wb.META_TOP]
    if lamports > 0 and wb.WSOL_MINT in prices and wb.WSOL_MINT not in meta_mints:
        meta_mints.append(wb.WSOL_MINT)
    meta = wb.fetch_metadata(meta_mints) if meta_mints else {}
    text, structured = wb.build_brief(
        address, lamports, holdings, prices, meta,
        coverage=(len(price_mints), len(held)))
    return text, structured


def attribution(structured):
    """Why the wallet moved in 24h, in dollars. Contribution of a holding =
    value now minus value 24h ago, implied by CoinGecko's 24h change.
    Tailwatch math on CoinGecko numbers; stated as an estimate because
    balances themselves may have changed during the day."""
    rows = []
    for r in structured["holdings"]:
        if r["value"] is None or r["change24h"] is None or r["change24h"] <= -100:
            continue
        prev = r["value"] / (1 + r["change24h"] / 100)
        rows.append({**r, "contribution": r["value"] - prev})
    rows.sort(key=lambda r: abs(r["contribution"]), reverse=True)
    total_move = sum(r["contribution"] for r in rows)
    lines = ["", "Why it moved (last 24h, estimated from CoinGecko 24h changes):"]
    if not rows or abs(total_move) < 0.01:
        lines.append("- No material 24h move in the priced holdings.")
    else:
        direction = "up" if total_move > 0 else "down"
        lines.append(f"- Priced holdings are {direction} about {wb.fmt_usd(abs(total_move))} "
                     "on the day. Biggest drivers:")
        for r in rows[:5]:
            if abs(r["contribution"]) < 0.01:
                continue
            sign = "+" if r["contribution"] >= 0 else "-"
            lines.append(f"  - {r['label']}: {sign}{wb.fmt_usd(abs(r['contribution']))} "
                         f"({r['change24h']:+.2f}% on a {wb.fmt_usd(r['value'])} position)")
    priced = [r for r in structured["holdings"] if r["value"]]
    total = structured["total_usd"]
    if priced and total:
        top = priced[0]
        share = top["value"] / total * 100
        if share >= 50:
            lines.append(f"- Concentration: {top['label']} is {share:.0f}% of this wallet. "
                         "One token decides the day.")
        elif share >= 30:
            lines.append(f"- Concentration: {top['label']} is {share:.0f}% of this wallet.")
    return "\n".join(lines), {"total_move_24h_usd": total_move,
                               "drivers": rows[:5]}


def safety(mint):
    """CoinGecko token-info safety fields for one mint (best effort)."""
    try:
        data = wb.cg_get(f"/onchain/networks/solana/tokens/{mint}/info")
        a = (data.get("data") or {}).get("attributes") or {}
    except Exception:
        return None
    return {
        "gt_score": a.get("gt_score"),
        "mint_authority": a.get("mint_authority"),
        "freeze_authority": a.get("freeze_authority"),
        "is_honeypot": a.get("is_honeypot"),
        "holders": (a.get("holders") or {}).get("count"),
        "top10_holder_pct": ((a.get("holders") or {}).get("distribution_percentage") or {}).get("top_10"),
    }


def safety_lines(structured):
    movers = [r for r in structured["holdings"]
              if r["value"] and r["change24h"] is not None
              and abs(r["change24h"]) >= wb.NOTABLE_PCT and r["value"] >= wb.NOTABLE_MIN_USD]
    movers.sort(key=lambda r: abs(r["change24h"]), reverse=True)
    out, checks = [], {}
    for r in movers[:3]:
        s = safety(r["mint"])
        if not s:
            continue
        checks[r["mint"]] = s
        flags = []
        if s["mint_authority"] not in (None, "no"):
            flags.append("mint authority still live")
        if s["freeze_authority"] not in (None, "no"):
            flags.append("freeze authority still live")
        if s["is_honeypot"] == "yes":
            flags.append("flagged as honeypot")
        score = f"GT score {s['gt_score']:.0f}/100" if s["gt_score"] is not None else "no GT score"
        verdict = "; ".join(flags) if flags else "no authority/honeypot flags"
        out.append(f"- {r['label']}: {score}, {verdict} "
                   f"(CoinGecko /tokens/{{address}}/info).")
    if out:
        return "\n".join(["", "Safety check on the notable movers:"] + out), checks
    return "", checks


def pool_rows(path, limit=5):
    data = wb.cg_get(path)
    rows = []
    for item in (data.get("data") or [])[:limit]:
        a = item.get("attributes") or {}
        rows.append({
            "name": a.get("name"), "address": a.get("address"),
            "created_at": a.get("pool_created_at"),
            "reserve_usd": float(a["reserve_in_usd"]) if a.get("reserve_in_usd") else None,
            "volume_h24_usd": float((a.get("volume_usd") or {}).get("h24") or 0),
            "change_h24_pct": float((a.get("price_change_percentage") or {}).get("h24") or 0),
            "change_h1_pct": float((a.get("price_change_percentage") or {}).get("h1") or 0),
        })
    return rows


def radar():
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_trend = pool.submit(pool_rows, "/onchain/networks/solana/trending_pools")
        f_new = pool.submit(pool_rows, "/onchain/networks/solana/new_pools", 8)
        trending, new = f_trend.result(), f_new.result()
    return _radar_text(trending, new)


def _radar_text(trending, new):
    """Long-tail radar: what is trending, what just launched, and which of
    the new pools are too thin to touch. Thin-liquidity label is
    Tailwatch's rule (reserve < $10k), stated in the output."""
    lines = ["", "Long-tail radar (CoinGecko trending + new Solana pools):",
             "Trending now:"]
    for r in trending:
        lines.append(f"- {r['name']}: 24h {r['change_h24_pct']:+.1f}%, "
                     f"volume {wb.fmt_usd(r['volume_h24_usd'])}, "
                     f"liquidity {wb.fmt_usd(r['reserve_usd'] or 0)}")
    lines.append("Just launched (newest pools; Tailwatch flags liquidity under $10,000 as thin):")
    for r in new:
        thin = " — THIN, easy to move, hard to exit" if (r["reserve_usd"] or 0) < 10_000 else ""
        lines.append(f"- {r['name']}: liquidity {wb.fmt_usd(r['reserve_usd'] or 0)}, "
                     f"24h volume {wb.fmt_usd(r['volume_h24_usd'])}{thin}")
    lines.append("Radar is a watchlist, not a recommendation. Data by CoinGecko API "
                 "(/onchain/networks/solana/trending_pools, /new_pools).")
    return "\n".join(lines), {"trending": trending, "new_pools": new}


def snapshot(structured):
    return {
        "at": datetime.now(timezone.utc).isoformat(),
        "total_usd": structured["total_usd"],
        "holdings": {r["mint"]: {"label": r["label"], "value": r["value"],
                                 "change24h": r["change24h"]}
                     for r in structured["holdings"] if r["value"]},
    }


def diff_report(address, structured):
    """Compare with the last saved snapshot; return change lines."""
    try:
        state = json.load(open(STATE))
    except Exception:
        state = {}
    prev = state.get(address)
    cur = snapshot(structured)
    state[address] = cur
    try:
        json.dump(state, open(STATE, "w"), indent=1)
    except Exception:
        pass
    if not prev:
        return [f"Watching {wb.short(address)} — baseline saved "
                f"({wb.fmt_usd(cur['total_usd'])} priced). "
                "Next run reports only what changed."]
    lines = []
    delta = cur["total_usd"] - prev["total_usd"]
    if abs(delta) >= 1:
        lines.append(f"Wallet value {wb.fmt_usd(prev['total_usd'])} -> "
                     f"{wb.fmt_usd(cur['total_usd'])} ({'+' if delta>=0 else '-'}{wb.fmt_usd(abs(delta))}) "
                     f"since {prev['at'][:16]}Z.")
    for mint, h in cur["holdings"].items():
        old = prev["holdings"].get(mint)
        if old is None and (h["value"] or 0) >= 100:
            lines.append(f"New priced holding: {h['label']} {wb.fmt_usd(h['value'])}.")
        elif old and old["value"] and h["value"]:
            pct = (h["value"] / old["value"] - 1) * 100
            if abs(pct) >= 5 and abs(h["value"] - old["value"]) >= 100:
                lines.append(f"{h['label']} position {pct:+.1f}% "
                             f"({wb.fmt_usd(old['value'])} -> {wb.fmt_usd(h['value'])}).")
    for mint, h in prev["holdings"].items():
        if mint not in cur["holdings"] and (h["value"] or 0) >= 100:
            lines.append(f"Gone from priced holdings: {h['label']} (was {wb.fmt_usd(h['value'])}).")
    return lines or ["No material change since the last check."]


def run_once(address, want_radar):
    text, structured = brief_data(address)
    attr_text, attr = attribution(structured)
    safe_text, checks = safety_lines(structured)
    full = text + "\n" + attr_text + ("\n" + safe_text if safe_text else "")
    extra = {"attribution": attr, "safety": checks}
    if want_radar:
        radar_text, radar_data = radar()
        full += "\n" + radar_text
        extra["radar"] = radar_data
    return full, {**structured, **extra}


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        print("usage: tailwatch.py <solana-wallet-address> [--radar] [--json] [--watch SECONDS]")
        return 2
    address = args[0].strip()
    if not (32 <= len(address) <= 44) or not address.isalnum():
        print(f"error: '{address}' does not look like a Solana address")
        return 2
    watch = None
    if "--watch" in argv:
        i = argv.index("--watch")
        watch = int(argv[i + 1]) if i + 1 < len(argv) and argv[i + 1].isdigit() else 3600
    if watch:
        while True:
            try:
                _, structured = run_once(address, "--radar" in argv)
                stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
                for line in diff_report(address, structured):
                    print(f"[{stamp}] {line}", flush=True)
            except Exception as exc:  # an agent that dies on one bad call is useless
                print(f"[{datetime.now(timezone.utc).strftime('%H:%M UTC')}] check failed: {exc}",
                      flush=True)
            time.sleep(watch)
    full, structured = run_once(address, "--radar" in argv)
    if "--json" in argv:
        print(json.dumps(structured, indent=2, default=str))
    else:
        print(full)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

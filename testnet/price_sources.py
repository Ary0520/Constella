#!/usr/bin/env python3
"""Look after test gold's and test bitcoin's price sources on testnet (24 Dec 2026).

    python testnet/price_sources.py status
    python testnet/price_sources.py unpause-gold       # clears the 3% pause, only if two fresh prices agree again
    python testnet/price_sources.py bitcoin-propose    # queues the new bitcoin source: 48 hours' notice
    python testnet/price_sources.py bitcoin-activate   # after the notice: switch it on and push its first price
    python testnet/price_sources.py bitcoin-retire     # then switch the old RedStone testnet source off

Why bitcoin changes: the old source converts through RedStone's testnet USDC feed, whose updates can be 6.75 hours apart, over the
source's 3-hour limit. The new one relays RedStone's mainnet bitcoin price with the same limits. The old one is retired so that the
two sources stay independent (RedStone and Reflector), never RedStone twice.

Between bitcoin-activate and bitcoin-retire: render and push EXTRA_FEEDERS, S2_FEEDER_TBTC_RS_SECRET, so the hosted feeder runs.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "testnet/state/config.json"
KEYS = Path(os.path.expanduser("~/.config/constella/testnet/keys.json"))
OLD, NEW, KEY = "TBTC_REDSTONE", "TBTC_REDSTONE_MAIN", "feeder_tbtc_rs"
STALENESS = 3 * 3600          # the old source's limit, unchanged
RELAY_ENV = {"FEEDER_KIND": "redstone_mainnet", "REDSTONE_FEED": "BTC", "FEEDER_PROFILE": "BTC"}
INTERVAL = 300                # bitcoin can move 3% in half an hour, which would pause it against Reflector's 5-minute price


def gap_bps(prices: List[int]) -> int:
    """Widest gap between prices, in bps of the lowest, rounded up (never flatters)."""
    lo, hi = min(prices), max(prices)
    return -(-(hi - lo) * 10_000 // lo)


def disagreement(sources: List[Dict], limit_bps: int, now: int) -> Optional[str]:
    """Why these sources may not price an asset, or None: two active fresh prices within the limit are needed."""
    good = [s for s in sources if s["is_active"] and s["price"] > 0 and 0 <= now - s["timestamp"] <= s["staleness_limit_seconds"]]
    if len(good) < 2:
        return f"only {len(good)} active, fresh price(s): {[s['source_id'] for s in good]}"
    gap = gap_bps([s["price"] for s in good])
    return f"the prices are {gap / 100:.2f}% apart, over the {limit_bps / 100:g}% limit" if gap > limit_bps else None


def proposal_refusal(priced: bool, exists: bool, pending: bool) -> Optional[str]:
    """The contract queues a new source for 48 hours only while the asset has a price; without one it applies at once."""
    if exists or pending:
        return "it is already on the price contract" if exists else "it is already proposed"
    if not priced:
        return "bitcoin has no price right now, so the contract would skip the 48-hour notice: wait until it has one"
    return None


def main() -> int:
    spec = importlib.util.spec_from_file_location("localnet_deploy", ROOT / "localnet/deploy.py")
    ld = importlib.util.module_from_spec(spec); spec.loader.exec_module(ld)
    from stellar_sdk import Keypair, Network, scval
    sys.path.insert(0, str(ROOT / "testnet"))
    from stack2_deploy import atomic_write, run_feeder_subprocess, struct
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    keys, cfg = json.loads(KEYS.read_text()), json.loads(STATE.read_text())
    admin = Keypair.from_secret(keys["admin"])
    net = ld.Net("https://soroban-testnet.stellar.org", "https://friendbot.stellar.org", Network.TESTNET_NETWORK_PASSPHRASE,
                 allowed=(Network.TESTNET_NETWORK_PASSPHRASE,))
    oracle, sym = cfg["contracts"]["oracle"], scval.to_symbol
    view = lambda fn, *a: net.view(oracle, fn, list(a), admin.public_key)  # noqa: E731
    asset = {n: cfg["s2_assets"][n]["sac"] for n in ("TGOLD", "TBTC")}
    price = lambda n: view("asset_price", scval.to_address(asset[n]))  # noqa: E731

    def status() -> None:
        for n in ("TGOLD", "TBTC"):
            sc, p = view("get_sleeve_config", sym(n)), price(n)
            print(n, "price:", p["price"] / 1e7 if p else "NONE", "| paused:", sc["is_paused"], sc["pause_reason"], "| limit", sc["deviation_threshold_bps"], "bps")
            for sid in view("get_sleeve_sources", sym(n)):
                s = view("get_source", sym(str(sid)))
                live = view("pull_price", sym(str(sid))) if n == "TBTC" and not s["price"] else None
                v, ts = (live["price"], live["timestamp"]) if live else (s["price"], s["timestamp"])
                print(f"   {sid}: {v / 1e7} | {(time.time() - ts) / 3600:.2f} h old | active {s['is_active']}" if v else f"   {sid}: no valid price | active {s['is_active']}")
        w = view("get_pending_source", sym(NEW))
        if w:
            print(f"waiting: {NEW}, ready {time.strftime('%d %b %H:%M UTC', time.gmtime(w['effective_at']))}")

    def refuse(why: str) -> int:
        print("REFUSED:", why, "(nothing sent)")
        return 1

    if cmd == "unpause-gold":
        sc = view("get_sleeve_config", sym("TGOLD"))
        if not sc["is_paused"]:
            return refuse("gold is not paused")
        why = disagreement([view("get_source", sym(str(s))) for s in view("get_sleeve_sources", sym("TGOLD"))], sc["deviation_threshold_bps"], int(time.time()))
        if why:
            return refuse(why)
        net.invoke(admin, oracle, "clear_circuit_breaker", [sym("TGOLD")])
    elif cmd == "bitcoin-propose":
        why = proposal_refusal(bool(price("TBTC")), bool(view("get_source", sym(NEW))), bool(view("get_pending_source", sym(NEW))))
        if why:
            return refuse(why)
        if KEY not in keys:
            keys[KEY] = Keypair.random().secret
            atomic_write(KEYS, json.dumps(keys, indent=1), 0o600)
        feeder = Keypair.from_secret(keys[KEY])
        try:
            net.server.load_account(feeder.public_key)
        except Exception:
            net.fund(feeder)
        net.invoke(admin, oracle, "register_source", [struct({
            "source_id": sym(NEW), "asset": scval.to_address(asset["TBTC"]), "sleeve": sym("TBTC"), "price": scval.to_int128(0),
            "timestamp": scval.to_uint64(0), "staleness_limit_seconds": scval.to_uint64(STALENESS), "min_liquidity_depth_usd": scval.to_int128(0),
            "current_liquidity_depth_usd": scval.to_int128(0), "is_active": scval.to_bool(True), "feeder": scval.to_address(feeder.public_key)})])
        if not view("get_pending_source", sym(NEW)):
            print("WARNING: it was applied at once, not queued: bitcoin lost its price at that moment. Do not push a price; tell the owner.")
            return 1
    elif cmd == "bitcoin-activate":
        if not view("get_source", sym(NEW)):
            net.invoke(admin, oracle, "activate_source", [sym(NEW)])   # the contract refuses it before the 48 hours are over
        code, out = run_feeder_subprocess(KEYS)({"CONSTELLA_NETWORK": "testnet", "CONSTELLA_ORACLE_ID": oracle, "FEEDER_SOURCE_ID": NEW, **RELAY_ENV,
                                                  "PYTHONPATH": str(ROOT / "services/feeder/src")}, KEY)   # this checkout's feeder: it knows the BTC limits
        print(out[-300:])
        if code:
            return 1
    elif cmd == "bitcoin-retire":
        others = [view("get_source", sym(NEW))]
        live = view("pull_price", sym("TBTC_REFLECTOR"))
        if not others[0] or not live:
            return refuse("the new source or Reflector has no price")
        why = disagreement(others + [{**view("get_source", sym("TBTC_REFLECTOR")), "price": live["price"], "timestamp": live["timestamp"]}],
                           view("get_sleeve_config", sym("TBTC"))["deviation_threshold_bps"], int(time.time()))
        if why:
            return refuse(why)
        net.invoke(admin, oracle, "deactivate_source", [sym(OLD)])
    elif cmd != "status":
        print(__doc__)
        return 2
    status()
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""TESTNET ONLY: get Circle test USDC for the liquidity account (lp) by paying friendbot XLM along the testnet order book.

Why (21 Dec 2026): stack 2's markets need about 7,245 test USDC and lp held about 1,584. Testnet XLM is free from friendbot, and
the testnet order book sells test USDC for XLM. Nothing of real value is spent.

How, per chunk, in ONE transaction signed by a throwaway account: friendbot funds a fresh account (10,000 XLM); it pays XLM along
the best path for exactly the chunk in USDC, delivered straight to lp; then it merges its leftover XLM into lp and disappears.
lp signs nothing and its key is never loaded (only its public address).

    python testnet/buy_test_usdc.py 6000                      # plan: quotes only, sends nothing
    python testnet/buy_test_usdc.py 6000 --send               # buys, in chunks
Refuses mainnet, and any path above --max-xlm-per-usdc (default 10).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from decimal import ROUND_UP, Decimal
from pathlib import Path

from stellar_sdk import Asset, Keypair, Network, Server, TransactionBuilder

ROOT = Path(__file__).resolve().parent.parent
HORIZON = "https://horizon-testnet.stellar.org"
FRIENDBOT = "https://friendbot.stellar.org"
USDC = Asset("USDC", "GBBD47IF6LWK7P7MDEVSCWR7DPUWV3NY3DTQEVFL4NAT4AQH3ZLLFLA5")   # Circle's testnet USDC
CHUNK = Decimal("1500")        # USDC per throwaway account
XLM_BUDGET = Decimal("9000")   # of the 10,000 friendbot gives (the rest pays reserves and fees, then merges into lp)


def chunks(amount: Decimal, size: Decimal = CHUNK) -> list[Decimal]:
    out, left = [], amount
    while left > 0:
        out.append(min(size, left))
        left -= out[-1]
    return out


def best_path(records: list[dict], usdc: Decimal, max_rate: Decimal) -> tuple[Decimal, list[dict]]:
    """(XLM to send, path) of the cheapest quote; refuses a rate above max_rate XLM per USDC or above the XLM budget."""
    if not records:
        raise SystemExit("no path from XLM to test USDC on the testnet order book right now")
    best = min(records, key=lambda r: Decimal(r["source_amount"]))
    xlm = Decimal(best["source_amount"])
    if xlm > usdc * max_rate:
        raise SystemExit(f"refusing: {xlm} XLM for {usdc} USDC is above {max_rate} XLM per USDC")
    if xlm * Decimal("1.05") > XLM_BUDGET:
        raise SystemExit(f"refusing: {xlm} XLM is more than one throwaway account can spend; use smaller chunks")
    return xlm, best["path"]


def as_asset(a: dict) -> Asset:
    return Asset.native() if a["asset_type"] == "native" else Asset(a["asset_code"], a["asset_issuer"])


def quote(usdc: Decimal) -> list[dict]:
    q = (f"{HORIZON}/paths/strict-receive?source_assets=native&destination_asset_type=credit_alphanum4"
         f"&destination_asset_code=USDC&destination_asset_issuer={USDC.issuer}&destination_amount={usdc}")
    with urllib.request.urlopen(q, timeout=30) as r:
        return json.load(r)["_embedded"]["records"]


def lp_public() -> str:
    sys.path.insert(0, str(ROOT / "testnet"))
    from ustry_pool import lp_secret  # noqa: E402  (read only to derive the public address; never printed)
    return Keypair.from_secret(lp_secret()).public_key


def usdc_of(server: Server, account: str) -> Decimal:
    for b in server.accounts().account_id(account).call()["balances"]:
        if b.get("asset_code") == "USDC" and b.get("asset_issuer") == USDC.issuer:
            return Decimal(b["balance"])
    return Decimal(0)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("amount", type=Decimal)
    ap.add_argument("--max-xlm-per-usdc", type=Decimal, default=Decimal("10"))
    ap.add_argument("--send", action="store_true")
    a = ap.parse_args()
    server = Server(HORIZON)
    if server.root().call()["network_passphrase"] != Network.TESTNET_NETWORK_PASSPHRASE:
        raise SystemExit("refusing: this script runs on testnet only")
    lp = lp_public()
    start = usdc_of(server, lp)
    print(f"lp {lp[:6]}… holds {start} test USDC; buying {a.amount} in {len(chunks(a.amount))} chunks{'' if a.send else ' (plan only)'}")
    for i, usdc in enumerate(chunks(a.amount), 1):
        xlm, path = best_path(quote(usdc), usdc, a.max_xlm_per_usdc)
        print(f"  chunk {i}: {usdc} USDC for about {xlm} XLM ({(xlm / usdc).quantize(Decimal('0.001'))} XLM per USDC), via {len(path)} hops")
        if not a.send:
            continue
        tmp = Keypair.random()
        # friendbot refuses Python's default client (403); a generic agent works (21 Dec 2026)
        urllib.request.urlopen(urllib.request.Request(f"{FRIENDBOT}?addr={tmp.public_key}", headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
        tx = (TransactionBuilder(server.load_account(tmp.public_key), Network.TESTNET_NETWORK_PASSPHRASE, base_fee=1000)
              .append_path_payment_strict_receive_op(destination=lp, send_asset=Asset.native(),
                                                     send_max=str((xlm * Decimal("1.05")).quantize(Decimal("0.0000001"), rounding=ROUND_UP)),
                                                     dest_asset=USDC, dest_amount=str(usdc), path=[as_asset(p) for p in path])
              .append_account_merge_op(destination=lp)
              .set_timeout(120).build())
        tx.sign(tmp)
        res = server.submit_transaction(tx)
        print(f"    done: {res['hash'][:12]}…")
        time.sleep(2)
    if a.send:
        print(f"lp now holds {usdc_of(server, lp)} test USDC")


if __name__ == "__main__":
    main()

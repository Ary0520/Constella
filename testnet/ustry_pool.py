#!/usr/bin/env python3
"""Step 16: a Soroswap USTRY/USDC pool on testnet, seeded at the bond's value.

Contracts cannot trade on Stellar's order book, so the keeper needs a Soroban
pool. Steps (testnet only, idempotent):
  1. our liquidity account (FAUCET_SECRET in services.env) trusts USTRY (Etherfuse sandbox issuer);
  2. buys testnet USTRY on the testnet order book with its testnet USDC (BUY_USTRY units, max price 1.11);
  3. adds liquidity to Soroswap at the ORACLE price (the bond's value, never the order book's).
Usage: python testnet/ustry_pool.py [BUY_USTRY=2000]
"""
from __future__ import annotations

import json
import os
import sys
import time
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "localnet"))
from deploy import A, I128, ONE, Net  # noqa: E402
from stellar_sdk import Asset, Keypair, Network, Server, TransactionBuilder, scval  # noqa: E402

TESTNET = Network.TESTNET_NETWORK_PASSPHRASE
HORIZON = "https://horizon-testnet.stellar.org"
USDC_CLASSIC = Asset("USDC", "GBBD47IF6LWK7P7MDEVSCWR7DPUWV3NY3DTQEVFL4NAT4AQH3ZLLFLA5")
USTRY_CLASSIC = Asset("USTRY", "GC3CW7EDYRTWQ635VDIGY6S4ZUF5L6TQ7AA4MWS7LEQDBLUSZXV7UPS4")
USDC_SAC = "CBIELTK6YBZJU5UP2WWQEUCYKLPU6AUNZ2BQ4WWFEIE3USCIHMXQDAMA"
USTRY_SAC = "CCUGMX7HX6CH6T4XNPALQ7HCVU37RLUNHAYNSAIALTPFHFQVIRIHALBC"
ROUTER = "CCJUD55AG6W5HAI5LRVNKAE5WDP5XGZBUDS5WNTIVDU7O264UZZE7BRD"
FACTORY = "CDP3HMUH6SMS3S7NPGNDJLULCOXXEPSHY4JKUKMBNQMATHDHWXRRJTBY"


def env_secret(name: str) -> str:
    for line in Path(os.path.expanduser("~/.config/constella/testnet/services.env")).read_text().splitlines():
        if line.startswith(name + "="):
            return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit(f"{name} missing")


def lp_secret() -> str:
    """Our testnet market maker: lends in the borrowing market, owns the pool and the test BLND. Kept off the hosted services
    (security review, 19 Dec 2026); the public faucet has its own key with only faucet money."""
    return json.loads(Path(os.path.expanduser("~/.config/constella/testnet/keys.json")).read_text())["lp"]


def balances(h: Server, acct: str) -> dict:
    return {(b.get("asset_code") or "XLM"): Decimal(b["balance"]) for b in h.accounts().account_id(acct).call()["balances"]}


def main() -> None:
    buy = Decimal(sys.argv[1]) if len(sys.argv) > 1 else Decimal("2000")
    lp = Keypair.from_secret(lp_secret())
    h = Server(HORIZON)
    net = Net("https://soroban-testnet.stellar.org", "https://friendbot.stellar.org", TESTNET, allowed=(TESTNET,))
    state_f = ROOT / "testnet/state/config.json"
    state = json.loads(state_f.read_text())
    u = state.setdefault("ustry", {})

    bal = balances(h, lp.public_key)
    if "USTRY" not in bal:
        tx = TransactionBuilder(h.load_account(lp.public_key), TESTNET, base_fee=1000).append_change_trust_op(USTRY_CLASSIC).set_timeout(60).build()
        tx.sign(lp); h.submit_transaction(tx); print("trustline USTRY added")
        bal = balances(h, lp.public_key)
    if bal.get("USTRY", Decimal(0)) < buy:
        need = buy - bal.get("USTRY", Decimal(0))
        tx = (TransactionBuilder(h.load_account(lp.public_key), TESTNET, base_fee=1000)
              .append_manage_buy_offer_op(selling=USDC_CLASSIC, buying=USTRY_CLASSIC, amount=str(need.quantize(Decimal("0.0000001"))), price="1.11")
              .set_timeout(60).build())
        tx.sign(lp); h.submit_transaction(tx); time.sleep(6)
        bal = balances(h, lp.public_key)
        print("bought on the testnet order book; USTRY now", bal.get("USTRY"), "USDC", bal.get("USDC"))

    src = lp.public_key
    oracle = state["contracts"]["oracle"]
    p = net.view(oracle, "asset_price", [A(USTRY_SAC)], src)
    price = Decimal(int(p["price"])) / ONE  # USDC per USTRY, the bond's value (two sources)
    ustry_units = int(bal["USTRY"] * ONE)
    usdc_units = int(Decimal(ustry_units) * price)
    print(f"oracle price {price}; adding {Decimal(ustry_units)/ONE} USTRY + {Decimal(usdc_units)/ONE} USDC")
    net.invoke(lp, ROUTER, "add_liquidity", [A(USDC_SAC), A(USTRY_SAC), I128(usdc_units), I128(ustry_units),
                                              I128(usdc_units * 99 // 100), I128(ustry_units * 99 // 100), A(lp.public_key),
                                              scval.to_uint64(int(time.time()) + 600)])
    pair = net.view(FACTORY, "get_pair", [A(USDC_SAC), A(USTRY_SAC)], src)
    pair = getattr(pair, "address", str(pair))
    u["soroswap_pair"] = pair; state_f.write_text(json.dumps(state, indent=2))
    r = net.view(pair, "get_reserves", [], src)
    t0 = net.view(pair, "token_0", [], src)
    print("pair", pair, "token_0", getattr(t0, "address", t0), "reserves", r)


if __name__ == "__main__":
    main()

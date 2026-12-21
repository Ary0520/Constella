#!/usr/bin/env python3
"""TESTNET ONLY: give the market helper (key test_market) what it needs for stack 2's markets (step 20, 21 Dec 2026).

The helper nudges our own test markets back toward fair value, at most $30 a step and $150 a day each (services/keeper
test_market.py). To do that from either side it needs some of each asset and some USDC:
  1. trustlines for TGOLD, TBTC, CETES and TESOURO;
  2. 600 USDC from the liquidity account (lp);
  3. test gold and test bitcoin minted by our test issuer (about $290 each at the oracle price);
  4. CETES and TESOURO bought on the testnet order book (about $250 each, at most 10% above the oracle price).
    python testnet/stock_market_helper.py           # plan
    python testnet/stock_market_helper.py --send    # do it (refuses mainnet; prints no secret)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from decimal import ROUND_DOWN, Decimal
from pathlib import Path

from stellar_sdk import Asset, Keypair, Network, Server, TransactionBuilder

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "testnet"))
from stack2_deploy import ETHERFUSE_ISSUER, USDC_ISSUER, stellar_secret  # noqa: E402

HORIZON = "https://horizon-testnet.stellar.org"
USD_EACH = {"TGOLD": Decimal("290"), "TBTC": Decimal("290"), "CETES": Decimal("250"), "TESOURO": Decimal("250")}
USDC_TO_HELPER = Decimal("600")
Q = Decimal("0.0000001")


def oracle_prices() -> dict:
    import importlib.util
    from stellar_sdk import scval
    spec = importlib.util.spec_from_file_location("ld", ROOT / "localnet/deploy.py"); ld = importlib.util.module_from_spec(spec); spec.loader.exec_module(ld)
    net = ld.Net("https://soroban-testnet.stellar.org", "https://friendbot.stellar.org", Network.TESTNET_NETWORK_PASSPHRASE,
                 allowed=(Network.TESTNET_NETWORK_PASSPHRASE,))
    c = json.loads((ROOT / "testnet/state/config.json").read_text())
    sac = {"TGOLD": c["s2_assets"]["TGOLD"]["sac"], "TBTC": c["s2_assets"]["TBTC"]["sac"],
           "CETES": "CC72F57YTPX76HAA64JQOEGHQAPSADQWSY5DWVBR66JINPFDLNCQYHIC", "TESOURO": "CCKA3OUWLZPX3YT335UNHIFMKSYA37M66VKGD5XZOX4BA4IKTYP4WBEE"}
    out = {}
    for code, a in sac.items():
        p = net.view(c["contracts"]["oracle"], "asset_price", [scval.to_address(a)], "GAAZI4TCR3TY5OJHCTJC2A4QSY6CJWJH5IAJTGKIN2ER7LBNVKOCCWN7")
        if not p:
            raise SystemExit(f"{code} has no oracle price right now; refusing to size anything")
        out[code] = Decimal(int(p["price"])) / Decimal(10 ** 7)
    return out


def main() -> None:
    send = "--send" in sys.argv
    server = Server(HORIZON)
    if server.root().call()["network_passphrase"] != Network.TESTNET_NETWORK_PASSPHRASE:
        raise SystemExit("refusing: testnet only")
    raw = json.loads(Path(os.path.expanduser("~/.config/constella/testnet/keys.json")).read_text())
    kp = {n: Keypair.from_secret(raw[n]) for n in ("test_market", "test_assets_issuer", "lp") if stellar_secret(raw.get(n))}
    helper, issuer, lp = kp["test_market"], kp["test_assets_issuer"], kp["lp"]
    asset = {"TGOLD": Asset("TGOLD", issuer.public_key), "TBTC": Asset("TBTC", issuer.public_key),
             "CETES": Asset("CETES", ETHERFUSE_ISSUER), "TESOURO": Asset("TESOURO", ETHERFUSE_ISSUER)}
    usdc = Asset("USDC", USDC_ISSUER)
    px = oracle_prices()
    amount = {c: (USD_EACH[c] / px[c]).quantize(Q, rounding=ROUND_DOWN) for c in USD_EACH}
    print(f"helper {helper.public_key[:6]}…: trust 4 assets; {USDC_TO_HELPER} USDC from lp; " +
          "; ".join(f"{c} {amount[c]} (~${USD_EACH[c]}, {'minted' if c in ('TGOLD', 'TBTC') else 'bought'})" for c in amount))
    if not send:
        print("plan only: add --send")
        return

    def run(src: Keypair, build) -> str:
        b = TransactionBuilder(server.load_account(src.public_key), Network.TESTNET_NETWORK_PASSPHRASE, base_fee=1000)
        tx = build(b).set_timeout(120).build()
        tx.sign(src)
        return server.submit_transaction(tx)["hash"][:12]

    print("trustlines:", run(helper, lambda b: [b.append_change_trust_op(asset[c]) for c in asset] and b))
    print("USDC from lp:", run(lp, lambda b: b.append_payment_op(helper.public_key, usdc, str(USDC_TO_HELPER))))
    print("mint test gold and bitcoin:", run(issuer, lambda b: b.append_payment_op(helper.public_key, asset["TGOLD"], str(amount["TGOLD"]))
                                              .append_payment_op(helper.public_key, asset["TBTC"], str(amount["TBTC"]))))
    for c in ("CETES", "TESOURO"):
        cap = (px[c] * Decimal("1.10")).quantize(Q)
        print(f"buy {c}:", run(helper, lambda b, c=c, cap=cap: b.append_manage_buy_offer_op(selling=usdc, buying=asset[c], amount=str(amount[c]), price=str(cap))))
        time.sleep(3)
    for b in server.accounts().account_id(helper.public_key).call()["balances"]:
        if b.get("asset_code") in ("USDC", "TGOLD", "TBTC", "CETES", "TESOURO", "USTRY") and b.get("asset_issuer") in (USDC_ISSUER, ETHERFUSE_ISSUER, issuer.public_key):
            print(f"  helper holds {b['balance']} {b['asset_code']}")


if __name__ == "__main__":
    main()

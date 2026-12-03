"""Feeder entry point: one run = fetch, derive, gate, submit (or skip).

Environment:
  CONSTELLA_NETWORK   testnet | mainnet | local
  CONSTELLA_RPC_URL   optional RPC override
  CONSTELLA_ORACLE_ID oracle contract id (C...)
  FEEDER_SOURCE_ID    oracle source id this feeder owns (e.g. ECB_EURC)
  FEEDER_SECRET       the source's feeder secret key (S...) - env only, never logged
  FEEDER_KIND         ecb_eurc (default) | etherfuse
  ECB_URL             optional (file:// for offline replay); default: ECB daily XML
  ETHERFUSE_SYMBOL    stablebond priced by an etherfuse feeder (USTRY; must be USD-priced)
  ETHERFUSE_URL       optional (file:// for replay); default: Etherfuse production Lookup API
Exit codes: 0 submitted or nothing to do; 2 refused by a safety gate; 1 error.
"""
from __future__ import annotations

import os
import sys
import time

from stellar_sdk import Keypair

from . import ecb, etherfuse
from .chain import NETWORKS, OracleClient
from .pricing import MAX_JUMP_BPS, USTRY_MAX_JUMP_BPS, GateRejected, Update, decide, eurc_in_usdc, ustry_in_usdc


def derive(env: dict[str, str]) -> tuple[Update, str, int]:
    """Fetch and convert for this feeder's kind: (update, description, jump limit in bps)."""
    kind = env.get("FEEDER_KIND", "ecb_eurc")
    if kind == "ecb_eurc":
        rate = ecb.parse_usd_rate(ecb.fetch_daily(env.get("ECB_URL", ecb.ECB_DAILY_URL)))
        return eurc_in_usdc(rate), f"ECB {rate.day} EUR/USD {rate.usd_per_eur}", MAX_JUMP_BPS
    if kind == "etherfuse":
        symbol = env.get("ETHERFUSE_SYMBOL", "USTRY")
        bond = etherfuse.parse_bond_price(etherfuse.fetch(env.get("ETHERFUSE_URL", etherfuse.LOOKUP_URL)), symbol, expect_currency="USD")
        return ustry_in_usdc(bond), f"Etherfuse {symbol} {bond.price} at {bond.as_of_unix}", USTRY_MAX_JUMP_BPS
    raise ValueError(f"unknown FEEDER_KIND {kind!r}")


def run_once(env: dict[str, str]) -> tuple[str, str]:
    network = NETWORKS[env["CONSTELLA_NETWORK"]]
    client = OracleClient(network, env["CONSTELLA_ORACLE_ID"], env.get("CONSTELLA_RPC_URL"))
    feeder = Keypair.from_secret(env["FEEDER_SECRET"])
    source_id = env["FEEDER_SOURCE_ID"]

    update, what, max_jump = derive(env)
    current = client.get_source(feeder.public_key, source_id)
    action = decide(update, current, int(time.time()), max_jump_bps=max_jump)
    if action == "skip":
        return "skip", f"{source_id}: {what} already on-chain ({update.price})"
    tx_hash = client.update_price(feeder, source_id, update)
    return "submit", f"{source_id}: {what} -> {update.price} (tx {tx_hash})"


def cli() -> None:
    try:
        action, msg = run_once(dict(os.environ))
    except GateRejected as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        sys.exit(2)
    except Exception as e:  # noqa: BLE001 - report and exit non-zero
        print(f"ERROR: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"{action.upper()}: {msg}")


if __name__ == "__main__":
    cli()

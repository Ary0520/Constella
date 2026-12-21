"""Feeder entry point: one run = fetch, derive, gate, submit (or skip).

Environment:
  CONSTELLA_NETWORK   testnet | mainnet | local
  CONSTELLA_RPC_URL   optional RPC override
  CONSTELLA_ORACLE_ID oracle contract id (C...)
  FEEDER_SOURCE_ID    oracle source id this feeder owns (e.g. ECB_EURC)
  FEEDER_SECRET       the source's feeder secret key (S...) - env only, never logged
  FEEDER_KIND         ecb_eurc (default) | etherfuse | etherfuse_cost (step 20: dollar value, CETES/TESOURO) | redstone_mainnet | reflector_fx (step 20: test gold, REFLECTOR_ASSET)
  ECB_URL             optional (file:// for offline replay); default: ECB daily XML
  ETHERFUSE_SYMBOL    stablebond priced by an etherfuse feeder (USTRY; must be USD-priced)
  ETHERFUSE_URL       optional (file:// for replay); default: Etherfuse production Lookup API
  REDSTONE_FEED       feed relayed by a redstone_mainnet feeder (USTRY), cross-rated through RedStone USDC
  ETHERFUSE_COST_URL  optional (file:// for replay); default: Etherfuse /lookup/tokens/cost/{symbol}
  FEEDER_PROFILE      optional: the feed's sane range and largest jump (pricing.PROFILES); default from the feed's name
  REDSTONE_MAINNET_RPC optional mainnet RPC; REDSTONE_READ_SOURCE optional existing mainnet account for simulation
Exit codes: 0 submitted or nothing to do; 2 refused by a safety gate; 1 error.
"""
from __future__ import annotations

import os
import sys
import time

from stellar_sdk import Keypair

from . import ecb, etherfuse
from .redstone import MAINNET_ADAPTER, redstone_cross_usdc
from .reflector import REFLECTOR_FX_TESTNET, reflector_usd
from .chain import NETWORKS, OracleClient
from .pricing import MAX_JUMP_BPS, USTRY_MAX_JUMP_BPS, GateRejected, Update, decide, eurc_in_usdc, in_usdc, profile_for, ustry_in_usdc

# Step 20: RedStone feed id -> profile name, for relays of feeds that are not named after their asset.
FEED_PROFILE = {"XAUm_FUNDAMENTAL/USD": "GOLD", "XAUm_FUNDAMENTAL": "GOLD"}  # RedStone mainnet's id is the first (read 21 Dec)


def profile_name(env: dict[str, str]) -> str:
    if env.get("FEEDER_PROFILE"):
        return env["FEEDER_PROFILE"]
    if env.get("FEEDER_KIND") == "redstone_mainnet":
        feed = env.get("REDSTONE_FEED", "USTRY")
        return FEED_PROFILE.get(feed, feed)
    return env.get("ETHERFUSE_SYMBOL", "USTRY")


def decide_for(kind: str, update: Update, current, ledger_now: int, max_jump: int) -> str:
    """The relay's timestamp is its staler leg (USTRY). A new USDC leg under the same USTRY
    observation is not new information: keep the on-chain value (skip)."""
    if kind == "redstone_mainnet" and current is not None and update.timestamp == current.timestamp:
        return "skip"
    return decide(update, current, ledger_now, max_jump_bps=max_jump)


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
    if kind == "etherfuse_cost":
        symbol = env["ETHERFUSE_SYMBOL"]
        profile = profile_for(profile_name(env))
        bond = etherfuse.parse_token_cost(etherfuse.fetch(env.get("ETHERFUSE_COST_URL", etherfuse.COST_URL.format(symbol=symbol))), symbol)
        return in_usdc(bond, profile), f"Etherfuse {symbol} ${bond.price} at {bond.as_of_unix}", profile.max_jump_bps
    if kind == "reflector_fx":
        asset = env["REFLECTOR_ASSET"]
        profile = profile_for(profile_name(env))
        data, decimals = read_reflector_testnet(asset, env)
        return reflector_usd(data, decimals, profile), f"Reflector testnet FX {asset}/USD", profile.max_jump_bps
    if kind == "redstone_mainnet":
        feed = env.get("REDSTONE_FEED", "USTRY")
        profile = profile_for(profile_name(env))
        upd = redstone_cross_usdc(read_redstone_mainnet(feed, env), read_redstone_mainnet("USDC", env), profile)
        return upd, f"RedStone mainnet {feed}/USDC", profile.max_jump_bps
    raise ValueError(f"unknown FEEDER_KIND {kind!r}")


def read_redstone_mainnet(feed: str, env: dict[str, str]) -> dict | None:
    """Read-only simulation of the mainnet adapter's read_price_data_for_feed(feed)."""
    from stellar_sdk import Account, Network, SorobanServer, TransactionBuilder, scval
    from stellar_sdk.xdr import SCVal
    server = SorobanServer(env.get("REDSTONE_MAINNET_RPC", NETWORKS["mainnet"].rpc_url))
    # Any existing mainnet account works as a simulation source (nothing is signed or sent);
    # default: Circle's USDC issuer.
    source = Account(env.get("REDSTONE_READ_SOURCE", "GA5ZSEJYB37JRC5AVCIA5MOP4RHTM335X2KGX3IHOJAPP5RE34K4KZVN"), 0)
    tx = (TransactionBuilder(source, Network.PUBLIC_NETWORK_PASSPHRASE, base_fee=100)
          .append_invoke_contract_function_op(MAINNET_ADAPTER, "read_price_data_for_feed", [scval.to_string(feed)])
          .set_timeout(60).build())
    sim = server.simulate_transaction(tx)
    if sim.error or not sim.results:
        return None
    return scval.to_native(SCVal.from_xdr(sim.results[0].xdr))


def read_reflector_testnet(asset: str, env: dict[str, str]) -> tuple[dict | None, int]:
    """Read-only simulation of Reflector FX's lastprice(Other(asset)) and decimals() on testnet."""
    from stellar_sdk import Account, Network, SorobanServer, TransactionBuilder, scval
    from stellar_sdk.xdr import SCVal
    server = SorobanServer(env.get("REFLECTOR_TESTNET_RPC", NETWORKS["testnet"].rpc_url))
    # any existing testnet account works as a simulation source (nothing is signed or sent); default: Circle's testnet USDC issuer
    source = Account(env.get("REFLECTOR_READ_SOURCE", "GBBD47IF6LWK7P7MDEVSCWR7DPUWV3NY3DTQEVFL4NAT4AQH3ZLLFLA5"), 0)
    def call(fn, args):
        tx = (TransactionBuilder(source, Network.TESTNET_NETWORK_PASSPHRASE, base_fee=100)
              .append_invoke_contract_function_op(env.get("REFLECTOR_FX_CONTRACT", REFLECTOR_FX_TESTNET), fn, args).set_timeout(60).build())
        sim = server.simulate_transaction(tx)
        if sim.error or not sim.results:
            raise GateRejected(f"Reflector {fn} unreadable")
        return scval.to_native(SCVal.from_xdr(sim.results[0].xdr))
    other = scval.to_vec([scval.to_symbol("Other"), scval.to_symbol(asset)])
    return call("lastprice", [other]), int(call("decimals", []))


def run_once(env: dict[str, str]) -> tuple[str, str]:
    network = NETWORKS[env["CONSTELLA_NETWORK"]]
    client = OracleClient(network, env["CONSTELLA_ORACLE_ID"], env.get("CONSTELLA_RPC_URL"))
    feeder = Keypair.from_secret(env["FEEDER_SECRET"])
    source_id = env["FEEDER_SOURCE_ID"]

    update, what, max_jump = derive(env)
    current = client.get_source(feeder.public_key, source_id)
    action = decide_for(env.get("FEEDER_KIND", "ecb_eurc"), update, current, int(time.time()), max_jump)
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

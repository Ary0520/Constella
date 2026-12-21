#!/usr/bin/env python3
"""Step 20 (21 Dec 2026): the first shared basket on stack 2, "Constella World Reserve (testnet)". Testnet only; resumable.

Mix (owner approved the basket 21 Dec; the mix was checked by a separate agent and made more cautious): USDC 45% (40-55),
USTRY 10% (5-15), CETES 5% (0-10), TESOURO 5% (0-10), test gold 20% (15-25), test bitcoin 15% (10-20). Constella's default
limits, unchanged: 25% per asset, 30% per issuer (Etherfuse holds 20% here), 10% cash floor, 0.5% slippage, 2-point rebalance band.

The signed policy is the JSON file testnet/baskets/world_reserve_policy.json; its sha256 is the policy hash bound on chain,
so anyone can check the rules the basket enforces. (Stack 1's baskets got theirs from the AI engine, which can't yet write
rules for gold and bitcoin: phase 2.)
    python testnet/stack2_world.py           # plan
    python testnet/stack2_world.py --send    # create, seed $50 from lp, let the fee sponsor pay for its users
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

from stellar_sdk import Keypair, Network, scval

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "testnet"))
from stack2_deploy import stellar_secret  # noqa: E402

spec = importlib.util.spec_from_file_location("ld", ROOT / "localnet/deploy.py"); ld = importlib.util.module_from_spec(spec); spec.loader.exec_module(ld)
TESTNET = Network.TESTNET_NETWORK_PASSPHRASE
STATE = ROOT / "testnet/state/config.json"
POLICY_FILE = ROOT / "testnet/baskets/world_reserve_policy.json"
ONE = 10 ** 7
SEED_USD = 50

# asset id, target bps, min bps, max bps, signed label
MIX = [("USDC", 4500, 4000, 5500, "numeraire"), ("USTRY", 1000, 500, 1500, "usd_gov_fund"),
       ("CETES", 500, 0, 1000, "foreign_sovereign"), ("TESOURO", 500, 0, 1000, "foreign_sovereign"),
       ("TGOLD", 2000, 1500, 2500, "gold"), ("TBTC", 1500, 1000, 2000, "bitcoin")]
TERMS = {"min_liquidity_sleeve_bps": 1000, "max_single_asset_bps": 2500, "max_issuer_bps": 3000, "max_slippage_bps": 50,
         "rebalance_band_bps": 200}


def policy_doc() -> dict:
    assert sum(t for _, t, _, _, _ in MIX) == 10_000
    return {"basket": "Constella World Reserve (testnet)", "network": "Stellar testnet", "stack": 2, "written": "2026-12-21",
            "test_stand_ins": ["TGOLD", "TBTC"], "terms": TERMS,
            "sleeves": [{"asset_id": a, "target_weight_bps": t, "min_band_bps": lo, "max_band_bps": hi, "sleeve_type": k} for a, t, lo, hi, k in MIX]}


def canonical(doc: dict) -> bytes:
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def main() -> None:
    send = "--send" in sys.argv
    state = json.loads(STATE.read_text())
    if state["network"]["passphrase"] != TESTNET:
        raise SystemExit("refusing: testnet only")
    ct = state["contracts"]
    doc = policy_doc()
    raw = canonical(doc)
    h = hashlib.sha256(raw).digest()
    print(f"World Reserve: {', '.join(f'{a} {t / 100:g}%' for a, t, *_ in MIX)}; policy hash {h.hex()[:16]}…")
    if not send:
        return print("plan only: add --send")
    POLICY_FILE.parent.mkdir(parents=True, exist_ok=True)
    POLICY_FILE.write_bytes(raw + b"\n")
    keys = {k: Keypair.from_secret(v) for k, v in json.loads(Path(os.path.expanduser("~/.config/constella/testnet/keys.json")).read_text()).items() if stellar_secret(v)}
    admin, lp = keys["admin"], keys["lp"]
    net = ld.Net("https://soroban-testnet.stellar.org", "https://friendbot.stellar.org", TESTNET, allowed=(TESTNET,))
    A, U32, I128 = scval.to_address, scval.to_uint32, scval.to_int128
    f2 = ct["s2_vault_factory"]
    if not ct.get("s2_vault_world"):
        fee = int(net.view(f2, "get_settings", [], admin.public_key)["default_fee_bps"])
        who = A(admin.public_key)
        params = ld.struct({"admin": who, "pause_authority": who, "numeraire": A(state["assets"]["USDC"]), "performance_fee_bps": U32(fee),
                            "tvl_cap": I128(1_000_000 * ONE), "per_user_cap": I128(100_000 * ONE),
                            "name": scval.to_string("Constella World Reserve (testnet)"), "symbol": scval.to_string("CWRB"),
                            "salt": scval.to_bytes(hashlib.sha256(b"constella-world-reserve").digest())})
        terms = ld.struct({"policy_hash": scval.to_bytes(h), **{k: U32(v) for k, v in TERMS.items()},
                           "sleeves": scval.to_vec([ld.struct({"asset_id": scval.to_symbol(a), "target_weight_bps": U32(t), "min_band_bps": U32(lo),
                                                               "max_band_bps": U32(hi), "sleeve_type": scval.to_symbol(k)}) for a, t, lo, hi, k in MIX])})
        res = net.invoke(admin, f2, "create_vault_with_policy", [who, params, terms])
        ct["s2_vault_world"] = getattr(res, "address", str(res))
        STATE.write_text(json.dumps(state, indent=1))
        print("World Reserve", ct["s2_vault_world"])
    v = ct["s2_vault_world"]
    if not state.get("s2_world_seeded"):
        net.invoke(lp, v, "deposit", [I128(SEED_USD * ONE), A(lp.public_key), A(lp.public_key), A(lp.public_key)])
        state["s2_world_seeded"] = True
        STATE.write_text(json.dumps(state, indent=1))
        print(f"seeded ${SEED_USD} from lp")
    if not net.view(ct["fee_sponsor"], "is_whitelisted", [A(v)], admin.public_key):
        net.invoke(admin, ct["fee_sponsor"], "whitelist_contract", [A(v)])
        print("the fee sponsor now pays for its users")
    sl = net.view(v, "get_sleeves", [], admin.public_key)
    print("holds:", ", ".join(f"{s['asset_id']} kind {s['sleeve_type']} target {s['target_weight_bps'] / 100:g}%" for s in sl))


if __name__ == "__main__":
    main()

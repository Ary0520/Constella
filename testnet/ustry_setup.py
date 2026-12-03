#!/usr/bin/env python3
"""Step 16: Etherfuse USTRY (tokenized US Treasuries) on testnet.

Idempotent; resumes where it stopped. Testnet only.
  1. two feeder keys (one per price source, oracle O7a), funded by friendbot;
  2. oracle sleeve TBILL: deviation threshold 100 bps, 2 valid sources (the contract's floor);
  3. pushed sources for the USTRY testnet token:
       ETHERFUSE_USTRY  - Etherfuse's published bond value (production Lookup API), staleness 3 h
       REDSTONE_USTRY   - RedStone's mainnet USTRY price relayed to testnet, staleness 26 h
                          (RedStone updates on movement or daily; testnet has no RedStone USTRY feed)
  4. registry entry USTRY: issuer ETHERFUSE, US government fund, liquidity tier 1 (within 24 h),
     permissionless to hold (auth_required false), blocked for US persons (Etherfuse's rule);
  5. first price from each feeder.
Keys: ~/.config/constella/testnet/keys.json (secrets stay there). State: testnet/state/config.json (addresses only).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "localnet"))
from deploy import A, I128, SYM, U32, Net, struct  # noqa: E402
from stellar_sdk import Keypair, Network, scval  # noqa: E402

TESTNET = Network.TESTNET_NETWORK_PASSPHRASE
USTRY_TESTNET_SAC = "CCUGMX7HX6CH6T4XNPALQ7HCVU37RLUNHAYNSAIALTPFHFQVIRIHALBC"   # USTRY:GC3CW7…UPS4 (Etherfuse sandbox issuer)
USTRY_TESTNET_ISSUER = "GC3CW7EDYRTWQ635VDIGY6S4ZUF5L6TQ7AA4MWS7LEQDBLUSZXV7UPS4"
SOURCES = [("ETHERFUSE_USTRY", 3 * 3600, "feeder_ustry_ef", "etherfuse"),
           ("REDSTONE_USTRY", 26 * 3600, "feeder_ustry_rs", "redstone_mainnet")]


def main() -> None:
    kpath = Path(os.path.expanduser("~/.config/constella/testnet/keys.json"))
    raw = json.loads(kpath.read_text())
    for _, _, kname, _ in SOURCES:
        if kname not in raw:
            raw[kname] = Keypair.random().secret
            kpath.write_text(json.dumps(raw, indent=1)); os.chmod(kpath, 0o600)
    keys = {k: Keypair.from_secret(v) for k, v in raw.items()}
    net = Net("https://soroban-testnet.stellar.org", "https://friendbot.stellar.org", TESTNET, allowed=(TESTNET,))
    sfile = ROOT / "testnet/state/config.json"
    state = json.loads(sfile.read_text())
    c = state["contracts"]
    u = state.setdefault("ustry", {"token": USTRY_TESTNET_SAC, "issuer": USTRY_TESTNET_ISSUER})
    save = lambda: sfile.write_text(json.dumps(state, indent=2))
    admin = keys["admin"]
    for _, _, kname, _ in SOURCES:
        try:
            net.server.load_account(keys[kname].public_key)
        except Exception:
            net.fund(keys[kname]); print("funded", kname, keys[kname].public_key)

    oracle, registry = c["oracle"], c["registry"]
    if not u.get("sleeve"):
        net.invoke(admin, oracle, "configure_sleeve", [SYM("TBILL"), U32(100), U32(2)])
        u["sleeve"] = "TBILL"; save(); print("oracle sleeve TBILL: 100 bps, 2 sources")
    for sid, stale, kname, _ in SOURCES:
        if not u.get(sid):
            net.invoke(admin, oracle, "register_source", [struct({
                "source_id": SYM(sid), "asset": A(USTRY_TESTNET_SAC), "sleeve": SYM("TBILL"), "price": I128(0),
                "timestamp": scval.to_uint64(0), "staleness_limit_seconds": scval.to_uint64(stale),
                "min_liquidity_depth_usd": I128(0), "current_liquidity_depth_usd": I128(0),
                "is_active": scval.to_bool(True), "feeder": A(keys[kname].public_key)})])
            u[sid] = keys[kname].public_key; save(); print("registered source", sid)
    if not u.get("registry"):
        net.invoke(admin, registry, "add_asset", [struct({
            "contract_address": A(USTRY_TESTNET_SAC), "asset_id": SYM("USTRY"), "issuer": SYM("ETHERFUSE"),
            "sleeve_type": U32(1), "liquidity_tier": U32(1), "permissionless": scval.to_bool(True),
            "oracle_sources": scval.to_vec([SYM(s[0]) for s in SOURCES]),
            "eligible_jurisdictions": scval.to_vec([]), "blocked_jurisdictions": scval.to_vec([SYM("US")]),
            "investor_classes_required": scval.to_vec([]), "is_active": scval.to_bool(True), "added_at": scval.to_uint64(0)})])
        u["registry"] = True; save(); print("registry: USTRY added")

    feeder = str(Path(sys.executable).parent / "constella-feeder")
    for sid, _, kname, kind in SOURCES:
        env = {**os.environ, "CONSTELLA_NETWORK": "testnet", "CONSTELLA_ORACLE_ID": oracle, "FEEDER_KIND": kind,
               "ETHERFUSE_SYMBOL": "USTRY", "REDSTONE_FEED": "USTRY", "FEEDER_SOURCE_ID": sid, "FEEDER_SECRET": raw[kname]}
        p = subprocess.run([feeder], env=env, capture_output=True, text=True)
        print(sid, "->", (p.stdout or p.stderr).strip()[-200:])
    src = admin.public_key
    print("oracle USTRY price:", net.view(oracle, "asset_price", [A(USTRY_TESTNET_SAC)], src))
    print("registry USTRY:", net.view(registry, "get_asset", [SYM("USTRY")], src))


if __name__ == "__main__":
    main()

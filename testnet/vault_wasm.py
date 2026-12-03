#!/usr/bin/env python3
"""Roll a new basket (vault-strategy) WASM out on testnet (decision D-T: bounded pause).

Two timelocked paths, both 48 hours by design:
  - the basket factory deploys the new code for NEW baskets after propose_vault_wasm + 48 h;
  - the shared Cash Reserve upgrades itself via propose_upgrade + 48 h + execute_upgrade.
Users' own baskets are upgraded only by their owners (each user is their basket's admin).

    python testnet/vault_wasm.py status
    python testnet/vault_wasm.py propose     # uploads target/.../constella_vault_strategy.wasm, proposes on both
    python testnet/vault_wasm.py activate    # after the delays

Keys: ~/.config/constella/testnet/keys.json (admin). State: testnet/state/config.json.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("localnet_deploy", ROOT / "localnet/deploy.py")
_ld = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_ld)
from stellar_sdk import Keypair, Network, scval  # noqa: E402

TESTNET = Network.TESTNET_NETWORK_PASSPHRASE
WASM = ROOT / "contracts/target/wasm32v1-none/release/constella_vault_strategy.wasm"
STATE = ROOT / "testnet/state/config.json"


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    keys = json.loads(Path(os.path.expanduser("~/.config/constella/testnet/keys.json")).read_text())
    admin = Keypair.from_secret(keys["admin"])
    net = _ld.Net("https://soroban-testnet.stellar.org", "https://friendbot.stellar.org", TESTNET, allowed=(TESTNET,))
    cfg = json.loads(STATE.read_text())
    factory, shared = cfg["contracts"]["vault_factory"], cfg["contracts"]["vault"]
    v = lambda c, fn: net.view(c, fn, [], admin.public_key)

    def status() -> None:
        s = v(factory, "get_settings")
        print("factory deploys:", bytes(s["vault_wasm_hash"]).hex())
        p = v(factory, "get_pending_vault_wasm")
        if p:
            eta = int(p.get("effective_at", p.get("executable_at", 0)))
            print("factory pending:", bytes(p["wasm_hash"]).hex(), f"(in {max(0, eta - int(time.time()))} s)")
        u = net.view(shared, "get_pending_upgrade", [], admin.public_key)
        if u:
            print("shared basket pending upgrade:", bytes(u["wasm_hash"]).hex(), f"(in {max(0, int(u['executable_at']) - int(time.time()))} s)")
        try:
            print("shared basket pause_state:", v(shared, "pause_state"))
        except Exception:
            print("shared basket: old code (no pause_state yet)")

    if cmd == "propose":
        h = net.upload(admin, WASM)
        print("uploaded vault wasm:", h.hex())
        net.invoke(admin, factory, "propose_vault_wasm", [scval.to_bytes(h)])
        net.invoke(admin, shared, "propose_upgrade", [scval.to_bytes(h)])
        cfg.setdefault("pending_wasm", {})["vault_strategy"] = h.hex()
        STATE.write_text(json.dumps(cfg, indent=1))
    elif cmd == "activate":
        net.invoke(admin, factory, "activate_vault_wasm", [])
        net.invoke(admin, shared, "execute_upgrade", [])
        new = cfg.get("pending_wasm", {}).pop("vault_strategy", None)
        if new:
            cfg["wasm_hashes"]["vault_strategy"] = new
        STATE.write_text(json.dumps(cfg, indent=1))
    status()


if __name__ == "__main__":
    main()

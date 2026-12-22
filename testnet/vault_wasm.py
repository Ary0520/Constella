#!/usr/bin/env python3
"""Roll a new basket (vault-strategy) WASM out on testnet.

Two timelocked paths, both 48 hours by design:
  - the basket factory deploys the new code for NEW baskets after propose_vault_wasm + 48 h;
  - the shared baskets (Cash Reserve, Treasury Reserve) upgrade themselves via propose_upgrade + 48 h + execute_upgrade.
Users' own baskets are upgraded only by their owners (each user is their basket's admin).

    python testnet/vault_wasm.py status
    python testnet/vault_wasm.py propose [WASM]   # uploads it (default target/.../constella_vault_strategy.wasm), proposes everywhere
    python testnet/vault_wasm.py activate         # after the delays; safe to run again, skips what is done
    python testnet/vault_wasm.py prepay [DAYS] [--fund N]   # pays the waiting code's rent ahead (default 35 days)
    python testnet/vault_wasm.py cancel           # withdraws every pending change

`activate` refuses unless every code it switches on has 30 days of rent (22 Dec 2026: code switched on with 4.6 days froze the
shared baskets while testnet's rent was high). `prepay` pays it from the admin account in steps one transaction can carry;
`--fund N` first adds N x 10,000 test XLM from friendbot.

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

sys.path.insert(0, str(ROOT / "testnet"))
import code_rent  # noqa: E402
from constella_keeper.chain import Chain, code_key  # noqa: E402  (code_rent put this checkout's keeper first on the path)

TESTNET = Network.TESTNET_NETWORK_PASSPHRASE
WASM = ROOT / "contracts/target/wasm32v1-none/release/constella_vault_strategy.wasm"
STATE = ROOT / "testnet/state/config.json"


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    keys = json.loads(Path(os.path.expanduser("~/.config/constella/testnet/keys.json")).read_text())
    admin = Keypair.from_secret(keys["admin"])
    net = _ld.Net("https://soroban-testnet.stellar.org", "https://friendbot.stellar.org", TESTNET, allowed=(TESTNET,))
    cfg = json.loads(STATE.read_text())
    factory = cfg["contracts"]["vault_factory"]
    shared = {n: cfg["contracts"][k] for n, k in (("Cash Reserve", "vault"), ("Treasury Reserve", "vault_treasury")) if cfg["contracts"].get(k)}
    v = lambda c, fn: net.view(c, fn, [], admin.public_key)
    rent = lambda h: code_rent.code_days_left(net.server, h)
    days = lambda h: f"{rent(h):.1f} days of rent" if rent(h) is not None else "NOT LIVE"

    def waiting() -> dict:
        """{where: wasm hash} of every code waiting to be switched on."""
        out = {}
        p = v(factory, "get_pending_vault_wasm")
        if p:
            out["basket factory"] = bytes(p["wasm_hash"])
        for name, vault in shared.items():
            u = v(vault, "get_pending_upgrade")
            if u:
                out[name] = bytes(u["wasm_hash"])
        return out

    def status() -> None:
        s = v(factory, "get_settings")
        print("factory deploys:", bytes(s["vault_wasm_hash"]).hex(), f"({days(bytes(s['vault_wasm_hash']))})")
        p = v(factory, "get_pending_vault_wasm")
        if p:
            eta = int(p.get("effective_at", p.get("executable_at", 0)))
            print("factory pending:", bytes(p["wasm_hash"]).hex(), f"(in {max(0, eta - int(time.time()))} s; {days(bytes(p['wasm_hash']))})")
        for name, vault in shared.items():
            u = v(vault, "get_pending_upgrade")
            try:
                v(vault, "trade_loss")
                code = "new code (step 19)"
            except Exception:
                code = "old code"
            left = max(0, int(u["executable_at"]) - int(time.time())) if u else 0
            print(f"{name}: {code}" + (f", pending {bytes(u['wasm_hash']).hex()[:16]}… (in {left // 3600} h {left % 3600 // 60} min)" if u else ""))

    if cmd == "propose":
        h = net.upload(admin, Path(sys.argv[2]) if len(sys.argv) > 2 else WASM)
        print("uploaded vault wasm:", h.hex())
        net.invoke(admin, factory, "propose_vault_wasm", [scval.to_bytes(h)])
        for vault in shared.values():
            net.invoke(admin, vault, "propose_upgrade", [scval.to_bytes(h)])
        cfg.setdefault("pending_wasm", {})["vault_strategy"] = h.hex()
        STATE.write_text(json.dumps(cfg, indent=1))
    elif cmd == "activate":
        def switch_on() -> None:
            if v(factory, "get_pending_vault_wasm"):
                net.invoke(admin, factory, "activate_vault_wasm", [])
            for vault in shared.values():
                if v(vault, "get_pending_upgrade"):
                    net.invoke(admin, vault, "execute_upgrade", [])
            new = cfg.get("pending_wasm", {}).pop("vault_strategy", None)
            if new:
                cfg["wasm_hashes"]["vault_strategy"] = new
            STATE.write_text(json.dumps(cfg, indent=1))
        why = code_rent.guarded_activation(waiting(), rent, switch_on)
        if why:
            sys.exit(f"refused, nothing sent: {why}")
    elif cmd == "prepay":
        args = [a for a in sys.argv[2:] if not a.startswith("--")]
        target = float(args[0]) if args else code_rent.PREPAY_DAYS
        if "--fund" in sys.argv:
            code_rent.fund_from_friendbot(TESTNET, admin, int(sys.argv[sys.argv.index("--fund") + 1]))
        payer = Chain("https://soroban-testnet.stellar.org", TESTNET, keys["admin"])
        for where, h in waiting().items():
            print(f"{where}: code {h.hex()[:8]}…, {days(h)}; paying ahead to {target:g} days")
            done = code_rent.prepay(payer.extend, lambda: rent(h), code_key(h), target, print)
            print(f"  {'done' if done['reached'] else 'stopped: ' + done['why']}: {done['days']} days, {done['spent_xlm']:.0f} XLM")
    elif cmd == "cancel":
        if v(factory, "get_pending_vault_wasm"):
            net.invoke(admin, factory, "cancel_vault_wasm", [])
        for vault in shared.values():
            if v(vault, "get_pending_upgrade"):
                net.invoke(admin, vault, "cancel_upgrade", [])
        cfg.get("pending_wasm", {}).pop("vault_strategy", None)
        STATE.write_text(json.dumps(cfg, indent=1))
    status()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""C6 (STEP-20): room on the fee sponsor for stack 2's factory, with no basket losing free transactions.

The sponsor trusts at most 4 vault factories (MAX_TRUSTED_FACTORIES) and all 4 are taken: today's factory, v1, v2 and v3 (read
21 Dec 2026). v1 and v2 cannot list their baskets (no vault_count) and v1 made the Cash Reserve, so the one to retire is v3: it
lists all 5 of its baskets, each is whitelisted on its own first, then v3 is untrusted and stack 2's factory trusted. Stack 2's
factory is also whitelisted itself, so creating a basket on it can be sponsored (as today's factory is).

Plan only by default; --send sends one admin call at a time and checks the chain after each. Testnet only.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
MAX_TRUSTED_FACTORIES = 4  # contracts/fee-sponsor/src/lib.rs
Step = Tuple[str, str]


class RoomError(Exception):
    pass


def plan(trusted: Sequence[str], direct: Iterable[str], baskets_of: Dict[str, Optional[List[str]]], retire: Optional[str],
         trust: str, extra: Sequence[str], max_trusted: int = MAX_TRUSTED_FACTORIES) -> List[Step]:
    """Ordered admin calls. Every basket of `retire` is whitelisted on its own before `retire` is untrusted."""
    direct = set(direct)
    steps: List[Step] = []
    want = list(extra)
    if retire is not None:
        baskets = baskets_of.get(retire)
        if baskets is None:
            raise RoomError(f"{retire} cannot list its baskets, so retiring it could cut some off")
        missing = [b for b in baskets if b not in direct]
        if retire not in trusted:
            if missing:
                raise RoomError(f"{retire} is not trusted, yet {len(missing)} of its baskets are not whitelisted on their own")
        else:
            want = baskets + want
    for a in dict.fromkeys(want):
        if a not in direct:
            steps.append(("whitelist_contract", a))
    after = [f for f in trusted if f != retire]
    if retire is not None and retire in trusted:
        steps.append(("untrust_factory", retire))
    if trust not in trusted:
        if len(after) + 1 > max_trusted:
            raise RoomError(f"the trusted list is full ({len(after)} of {max_trusted}); retire a factory first")
        steps.append(("trust_factory", trust))
    return steps


def main() -> None:  # pragma: no cover - talks to testnet
    from stellar_sdk import Keypair, Network, scval
    sys.path.insert(0, str(ROOT / "testnet"))
    from stack2_deploy import stellar_secret

    spec = importlib.util.spec_from_file_location("ld", ROOT / "localnet/deploy.py")
    ld = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ld)
    testnet = Network.TESTNET_NETWORK_PASSPHRASE
    state = json.loads((ROOT / "testnet/state/config.json").read_text())
    if state["network"]["passphrase"] != testnet:
        raise SystemExit("refusing: testnet only")
    ct = state["contracts"]
    keys = {k: Keypair.from_secret(v) for k, v in
            json.loads(Path(os.path.expanduser("~/.config/constella/testnet/keys.json")).read_text()).items() if stellar_secret(v)}
    admin = keys["admin"]
    net = ld.Net("https://soroban-testnet.stellar.org", "https://friendbot.stellar.org", testnet, allowed=(testnet,))
    A = scval.to_address
    fs = ct["fee_sponsor"]
    s = lambda x: str(getattr(x, "address", x))
    view = lambda c, fn, args=(): net.view(c, fn, list(args), admin.public_key)
    names = {v: k for k, v in ct.items()}

    retire, trust = ct["vault_factory_v3"], ct["s2_vault_factory"]
    live = [ct[k] for k in ("vault", "vault_treasury", "vault_blend", "s2_vault_world")]  # the app's shared baskets + Blend's

    def read():
        trusted = [s(x) for x in view(fs, "get_trusted_factories")]
        direct = {s(x) for x in view(fs, "get_whitelisted_contracts")}
        n = int(view(retire, "vault_count"))
        baskets = [s(view(retire, "vault_at", [scval.to_uint32(i)])) for i in range(n)]
        return trusted, direct, baskets

    def covered(addrs):
        return {a: bool(view(fs, "is_whitelisted", [A(a)])) for a in addrs}

    trusted, direct, baskets = read()
    print("trusted:", [names.get(f, f) for f in trusted])
    print(f"v3 baskets ({len(baskets)}):", baskets)
    before = covered(live + baskets)
    if not all(before.values()):
        raise SystemExit(f"refusing: not covered before the change: {[names.get(a, a) for a, ok in before.items() if not ok]}")
    steps = plan(trusted, direct, {retire: baskets}, retire, trust, extra=[trust])
    for fn, a in steps:
        print(f"  {fn}({names.get(a, a)})")
    if not steps:
        return print("nothing to do")
    if "--send" not in sys.argv:
        return print("plan only: add --send")
    for fn, a in steps:
        net.invoke(admin, fs, fn, [A(a)])
        trusted, direct, _ = read()
        ok = {"whitelist_contract": a in direct, "untrust_factory": a not in trusted, "trust_factory": a in trusted}[fn]
        if not ok:
            raise SystemExit(f"stopped: {fn}({a}) did not take effect")
        lost = [names.get(x, x) for x, c in covered(live + baskets).items() if not c]
        if lost:
            raise SystemExit(f"stopped after {fn}: no longer covered: {lost}")
        print(f"  done {fn}({names.get(a, a)}); every live basket and every v3 basket still covered")
        if fn == "untrust_factory":  # so testnet/deploy.py never tries to trust it again
            state["sponsor_retired_factories"] = sorted(set(state.get("sponsor_retired_factories", [])) | {a})
            (ROOT / "testnet/state/config.json").write_text(json.dumps(state, indent=1))
    print("trusted now:", [names.get(f, f) for f in read()[0]])
    print("stack 2 factory covered:", covered([trust])[trust])


if __name__ == "__main__":
    main()

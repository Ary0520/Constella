#!/usr/bin/env python3
"""Step 19 live proof on Stellar testnet, with the NEW vault code on a fresh basket (no 48 h wait: nobody's money is in it yet).

A customer puts money in, the basket fills in steps on a thin market, they take out what they can in dollars, the basket sells in
steps, and then they leave with everything - also when a token can't be sent to them at first.

    python testnet/e2e_step19.py WASM [--deposit 160]

Uses its own factory and its own throwaway keeper, so the live services are not involved. Signed rules: the same as the shared
Treasury Reserve. Prints every transaction.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "testnet"), str(ROOT / "services/keeper/src")]
from pool_tender import tend  # noqa: E402
from ustry_pool import A, I128, ONE, TESTNET, USDC_CLASSIC, USDC_SAC, USTRY_CLASSIC, USTRY_SAC, Keypair, Net, scval  # noqa: E402
from deploy import STR, SYM, U32, struct  # noqa: E402

from constella_keeper import main as keeper  # noqa: E402
from constella_keeper.chain import Chain  # noqa: E402

SWAP = "CCJUD55AG6W5HAI5LRVNKAE5WDP5XGZBUDS5WNTIVDU7O264UZZE7BRD"


def main() -> None:
    wasm, dep = Path(sys.argv[1]), float(sys.argv[sys.argv.index("--deposit") + 1]) if "--deposit" in sys.argv else 160.0
    st = json.loads((ROOT / "testnet/state/config.json").read_text())
    ct = st["contracts"]
    keys = json.loads(Path(os.path.expanduser("~/.config/constella/testnet/keys.json")).read_text())
    admin, till = Keypair.from_secret(keys["admin"]), Keypair.from_secret(keys["faucet"])
    net = Net("https://soroban-testnet.stellar.org", "https://friendbot.stellar.org", TESTNET, allowed=(TESTNET,))
    say = lambda *a: print(*a, flush=True)
    addr = lambda a: getattr(a, "address", str(a))
    user, bot = Keypair.random(), Keypair.random()
    for k in (user, bot):
        net.fund(k)
    net.classic(user, lambda b: b.append_change_trust_op(USDC_CLASSIC))  # no Treasuries trustline on purpose
    net.classic(till, lambda b: b.append_payment_op(user.public_key, USDC_CLASSIC, f"{dep:.7f}"))
    me = [A(user.public_key)] * 3
    look = lambda c, fn, *a: net.view(c, fn, list(a), user.public_key)

    h = net.upload(admin, wasm)
    say("new vault code", h.hex())
    factory = net.deploy(admin, net.upload(admin, ROOT / "contracts/target/wasm32v1-none/release/constella_vault_factory.wasm"), [
        A(admin.public_key), scval.to_bytes(h), A(ct["registry"]), A(ct["oracle"]), A(ct["policy"]), A(admin.public_key),
        I128(1_000_000 * ONE), U32(1000), A(bot.public_key), A(SWAP)])
    cfg = look(ct["policy"], "get_policy_config", A(ct["vault_treasury"]))
    rules = look(ct["policy"], "get_sleeve_targets", A(ct["vault_treasury"]))
    txt = lambda x: x.decode() if isinstance(x, bytes) else str(x)
    terms = struct({"policy_hash": scval.to_bytes(bytes(cfg["policy_hash"])),
                    **{k: U32(int(cfg[k])) for k in ("min_liquidity_sleeve_bps", "max_single_asset_bps", "max_issuer_bps", "max_slippage_bps", "rebalance_band_bps")},
                    "sleeves": scval.to_vec([struct({"asset_id": SYM(txt(t["asset_id"])), "target_weight_bps": U32(int(t["target_weight_bps"])),
                                                     "min_band_bps": U32(int(t["min_band_bps"])), "max_band_bps": U32(int(t["max_band_bps"])),
                                                     "sleeve_type": SYM(txt(t["sleeve_type"]))}) for t in rules])})
    params = struct({"admin": A(user.public_key), "pause_authority": A(user.public_key), "numeraire": A(USDC_SAC), "performance_fee_bps": U32(1000),
                     "tvl_cap": I128(25_000 * ONE), "per_user_cap": I128(25_000 * ONE), "name": STR("Step 19 proof"), "symbol": STR("CPRF"),
                     "salt": scval.to_bytes(os.urandom(32))})
    vault = addr(net.invoke(user, factory, "create_vault_with_policy", [A(user.public_key), params, terms]))
    say("basket", vault, "| signed limits", {txt(t["asset_id"]): (int(t["min_band_bps"]), int(t["max_band_bps"])) for t in rules})

    chain, state = Chain("https://soroban-testnet.stellar.org", TESTNET, bot.secret), {}

    def mix() -> dict:
        v = {s.asset_id: s.held * s.price / 1e14 for s in chain.vault_state(vault)["sleeves"]}
        t = sum(v.values())
        return {k: (round(x, 2), f"{x / t * 100:.1f}%") for k, x in v.items()} if t else {}

    def steps(what: str, selling: bool) -> int:
        for n in range(1, 13):
            say("  market:", tend(12.0 if selling else 25.0, selling=selling))
            out = keeper.rebalance_vault(chain, vault, False, 300, state, now=time.time() + n * 3600)  # no waiting for the hourly limit here
            say(f"  {what} step {n}:", out["action"], out.get("hash", out.get("reason", "")), mix())
            if out["action"] == "none":
                return n - 1
            assert out["action"] == "rebalanced", out
            time.sleep(6)
        raise SystemExit("did not get there in 12 steps")

    usdc = lambda: int(look(USDC_SAC, "balance", A(user.public_key)))
    net.invoke(user, vault, "deposit", [I128(int(dep * ONE)), *me])
    say(f"1. put in ${dep:g}", mix())
    assert steps("filling", False) >= 2, "this was meant to need more than one step"
    got = usdc()
    free = int(look(vault, "max_redeem", A(user.public_key)))
    net.invoke(user, vault, "redeem", [I128(free), *me])
    say(f"2. took out ${(usdc() - got) / 1e7:.2f} in dollars at once", mix())
    assert steps("emptying", True) >= 1
    got, left = usdc(), int(look(vault, "balance", A(user.public_key)))
    net.invoke(user, vault, "redeem_in_kind", [I128(left), *me])
    owed = int(look(vault, "get_owed_in_kind", A(user.public_key), A(USTRY_SAC)))
    say(f"3. left with everything: ${(usdc() - got) / 1e7:.2f} in dollars; {owed / 1e7:.4f} Treasuries kept (this account can't hold them yet)")
    assert int(look(vault, "total_supply")) == 0 and owed > 0
    net.classic(user, lambda b: b.append_change_trust_op(USTRY_CLASSIC))
    net.invoke(user, vault, "collect_in_kind", [A(user.public_key), A(USTRY_SAC), I128(owed), A(user.public_key)])
    tsy, px = int(look(USTRY_SAC, "balance", A(user.public_key))), int(look(ct["oracle"], "asset_price", A(USTRY_SAC))["price"])
    total = usdc() / 1e7 + tsy / 1e7 * px / 1e7
    say(f"4. collected them. In hand: ${usdc() / 1e7:.2f} + {tsy / 1e7:.4f} Treasuries = ${total:.2f} of ${dep:g} put in")
    say("   left in the basket:", {s.asset_id: s.held for s in chain.vault_state(vault)["sleeves"]}, "| lost to trading", look(vault, "trade_loss"))
    assert tsy == owed and dep * 0.99 < total <= dep * 1.001
    say("market back:", tend(25.0))
    say("STEP 19 PROOF OK", vault)


if __name__ == "__main__":
    main()

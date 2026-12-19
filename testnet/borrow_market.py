#!/usr/bin/env python3
"""Step 18: the lending market where a shared basket can be borrowed against (docs/plans/STEP-18-BORROWING.md).

Our own copy of Blend v2 on testnet: the same published contracts (already installed on the network), with a test BLND we
issue ourselves. Resumable: every step is saved in testnet/state/config.json under "borrow", and a finished step is skipped.

  A  a shared Treasury basket, filled and listed in the Passport feed
  B  test BLND, its BLND/USDC pool token, backstop, factory, pool
  C  USDC, and both baskets as collateral ONLY (l_factor 0: nobody may borrow shares others have locked; Blend never
     allows setting it to 0 later). Must happen before activation: afterwards every change waits a week
  D  backstop deposit, activate, supply USDC to lend
  E  the fee sponsor may pay for `submit` on this pool

    python testnet/borrow_market.py            # run / resume
    python testnet/borrow_market.py --status
"""
from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

from stellar_sdk import Address, Asset, StrKey, xdr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ustry_pool import A, I128, ONE, ROOT, TESTNET, USDC_SAC, Keypair, Net, env_secret, scval  # noqa: E402
from deploy import STR, U32, struct  # noqa: E402  (localnet/deploy.py, on the path through ustry_pool)

WASM = {  # Blend's published builds, checked against mainnet (contracts/testkit/testdata/blend/README.md)
    "comet": "8abc28913035c07411ed5d134e6bfeab4723d97ddd4d1a22a0605d35c94d1a36",
    "backstop": "c1f4502a757e25c611f5a159bc1ab0eef64085adac6c68123dca66e87faffbc2",
    "factory": "31328050548831f63d2b72e37bcfd0bb7371b7907135755dbe09ed434d755ca9",
    "pool": "a41fc53d6753b6c04eb15b021c55052366a4c8e0e21bc72700f461264ec1350e",
}
BLND, SEED_BLND, SEED_USDC = "TBLND", 2_000_000, 30  # Blend activates a pool at BLND^4 x USDC >= 1e25
LEND_USDC, TREASURY_SEED = 2_000, 60
POOL_NAME = "Constella Baskets (testnet)"
THESIS = "Keep a quarter ready any day, in dollars; the rest earns in US Treasuries; lend a little."
SUPPLY = 0


def salt(name: str) -> bytes:
    return hashlib.sha256(f"constella-borrow-1:{name}".encode()).digest()


def predicted(deployer: str, name: str) -> str:
    """The address a contract gets from this deployer and salt, known before it exists."""
    pre = xdr.ContractIDPreimage(type=xdr.ContractIDPreimageType.CONTRACT_ID_PREIMAGE_FROM_ADDRESS,
                                 from_address=xdr.ContractIDPreimageFromAddress(address=Address(deployer).to_xdr_sc_address(), salt=xdr.Uint256(salt(name))))
    h = xdr.HashIDPreimage(type=xdr.EnvelopeType.ENVELOPE_TYPE_CONTRACT_ID, contract_id=xdr.HashIDPreimageContractID(
        network_id=xdr.Hash(hashlib.sha256(TESTNET.encode()).digest()), contract_id_preimage=pre))
    return StrKey.encode_contract(hashlib.sha256(h.to_xdr_bytes()).digest())


def reserve(c_factor: int, l_factor: int) -> object:
    # A steady rate people can understand: 4% when idle, 8% when 80% is lent, steep above. Reactivity 0 keeps Blend's
    # modifier still, so the rate only follows how much is borrowed.
    return struct({"index": U32(0), "decimals": U32(7), "c_factor": U32(c_factor), "l_factor": U32(l_factor), "util": U32(8_000_000),
                   "max_util": U32(9_500_000), "r_base": U32(400_000), "r_one": U32(400_000), "r_two": U32(2_000_000),
                   "r_three": U32(10_000_000), "reactivity": U32(0), "supply_cap": I128(1_000_000 * ONE), "enabled": scval.to_bool(True)})


def api(url: str, body: dict) -> dict:
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "User-Agent": "constella-deploy"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def main() -> None:
    f = ROOT / "testnet/state/config.json"
    st = json.loads(f.read_text())
    ct, b = st["contracts"], st.setdefault("borrow", {})
    keys = json.loads((Path.home() / ".config/constella/testnet/keys.json").read_text())
    lp, admin = Keypair.from_secret(env_secret("FAUCET_SECRET")), Keypair.from_secret(keys["admin"])
    net = Net(st["network"]["rpc_url"], st["network"]["friendbot"], TESTNET, allowed=(TESTNET,))
    me = lp.public_key
    addr = lambda v: getattr(v, "address", str(v))
    view = lambda c, fn, *a: net.view(c, fn, list(a), me)
    if "--status" in sys.argv:
        return status(ct, b, view)

    def step(name: str, fn):
        if not b.get(name):
            b[name] = fn() or True
            f.write_text(json.dumps(st, indent=2))
            print(f"{name}: {b[name]}", flush=True)
        return b[name]

    def create(name: str, args: list) -> str:
        want = predicted(me, name)
        got = addr(net.soroban(lp, lambda t: t.append_create_contract_op(bytes.fromhex(WASM[name]), me, args, salt=salt(name))))
        assert got == want, f"{name}: {got} is not the address computed in advance, {want}"
        return got

    # A ------------------------------------------------------------------ the shared Treasury basket
    def treasury() -> str:
        cfg = json.loads((ROOT / "app/config.testnet.json").read_text())
        d = api(cfg["services"]["thesis_api"] + "/thesis", {"text": THESIS, "jurisdiction": "DE", "investor_class": "retail",
                                                          "use_llm": False, "owner": admin.public_key})
        t = d["bind_policy"]
        mix = {s["asset_id"]: s["target_weight_bps"] for s in t["sleeves"]}
        assert mix == {"USDC": 6000, "BLEND_USDC_SUPPLY": 1500, "USTRY": 2500}, mix
        who = A(admin.public_key)
        params = struct({"admin": who, "pause_authority": who, "numeraire": A(USDC_SAC),
                         "performance_fee_bps": U32(int(view(ct["vault_factory"], "get_settings")["default_fee_bps"])),
                         "tvl_cap": I128(1_000_000 * ONE), "per_user_cap": I128(100_000 * ONE),
                         "name": STR("Constella Treasury Reserve (testnet)"), "symbol": STR("CTRB"), "salt": scval.to_bytes(salt("treasury"))})
        terms = struct({"policy_hash": scval.to_bytes(bytes.fromhex(d["policy_hash"])),
                        **{k: U32(t[k]) for k in ("min_liquidity_sleeve_bps", "max_single_asset_bps", "max_issuer_bps", "max_slippage_bps", "rebalance_band_bps")},
                        "sleeves": scval.to_vec([struct({"asset_id": scval.to_symbol(s["asset_id"]), "target_weight_bps": U32(s["target_weight_bps"]),
                                                         "min_band_bps": U32(s["min_band_bps"]), "max_band_bps": U32(s["max_band_bps"]),
                                                         "sleeve_type": scval.to_symbol(s["sleeve_type"])}) for s in t["sleeves"]])})
        return addr(net.invoke(admin, ct["vault_factory"], "create_vault_with_policy", [who, params, terms]))
    ct["vault_treasury"] = step("treasury_basket", treasury)
    step("treasury_filled", lambda: net.invoke(lp, ct["vault_treasury"], "deposit", [I128(TREASURY_SEED * ONE), A(me), A(me), A(me)]))
    step("treasury_in_feed", lambda: net.invoke(admin, ct["collateral_oracle"], "list_vault", [A(ct["vault_treasury"])]))

    # B ------------------------------------------------------------------ the market's contracts
    tok = Asset(BLND, me)

    def token() -> str:
        return addr(net.soroban(lp, lambda t: t.append_create_stellar_asset_contract_from_asset_op(tok)))
    blnd = step("blnd", token)
    comet = step("comet", lambda: create("comet", []))
    step("comet_ready", lambda: net.invoke(lp, comet, "init", [A(me), scval.to_vec([A(blnd), A(USDC_SAC)]), scval.to_vec([I128(8_000_000), I128(2_000_000)]),
                                                              scval.to_vec([I128(SEED_BLND * ONE), I128(SEED_USDC * ONE)]), I128(30_000)]))
    # The backstop and the factory each store the other's address, so both are known before either exists.
    fac = predicted(me, "factory")
    backstop = step("backstop", lambda: create("backstop", [A(comet), A(me), A(blnd), A(USDC_SAC), A(fac), scval.to_vec([])]))
    step("factory", lambda: create("factory", [struct({"backstop": A(backstop), "blnd_id": A(blnd), "pool_hash": scval.to_bytes(bytes.fromhex(WASM["pool"]))})]))
    pool = step("pool", lambda: addr(net.invoke(lp, fac, "deploy", [A(me), STR(POOL_NAME), scval.to_bytes(salt("pool")), A(ct["collateral_oracle"]),
                                                                   U32(1_000_000), U32(6), I128(ONE)])))

    if "--until-setup" in sys.argv:
        return print("stopped before listing anything: the pool is in setup")

    # C ------------------------------------------------------------------ what can be borrowed and what can be locked
    assert int(view(pool, "get_config")["status"]) == 6 or b.get("active"), "reserves must be added during setup"

    def add(asset: str, cfg) -> None:
        net.invoke(lp, pool, "queue_set_reserve", [A(asset), cfg])
        net.invoke(lp, pool, "set_reserve", [A(asset)])
    step("usdc_listed", lambda: add(USDC_SAC, reserve(0, 10_000_000)))
    for name in ("vault_blend", "vault_treasury"):
        ltv = int(view(ct[name], "get_listing_kit")["recommended_ltv_bps"])
        step(f"{name}_listed", lambda n=name, x=ltv: add(ct[n], reserve(x * 1_000, 0)))
        got = view(pool, "get_reserve", A(ct[name]))["config"]
        assert int(got["l_factor"]) == 0 and 0 < int(got["c_factor"]) <= ltv * 1_000, got

    # D ------------------------------------------------------------------ switch it on
    step("backstopped", lambda: net.invoke(lp, backstop, "deposit", [A(me), A(pool), I128(int(view(comet, "balance", A(me))))]))
    step("active", lambda: net.invoke(lp, pool, "set_status", [U32(0)]))
    step("lent", lambda: net.invoke(lp, pool, "submit", [A(me)] * 3 + [scval.to_vec([struct({"address": A(USDC_SAC), "amount": I128(LEND_USDC * ONE), "request_type": U32(SUPPLY)})])]) and True)

    # E ------------------------------------------------------------------ no network fees for the borrower
    step("sponsored", lambda: net.invoke(admin, ct["fee_sponsor"], "whitelist_contract", [A(pool)]))
    ct["borrow_pool"] = pool
    f.write_text(json.dumps(st, indent=2))
    status(ct, b, view)


def status(ct: dict, b: dict, view) -> None:
    pool = b["pool"]
    print("\npool", pool, "status", view(pool, "get_config")["status"], "(0 = open)")
    for n, a in (("USDC", USDC_SAC), ("Cash Reserve", ct["vault_blend"]), ("Treasury Reserve", ct["vault_treasury"])):
        r = view(pool, "get_reserve", A(a))
        c, d = r["config"], r["data"]
        print(f"  {n:17s} limit {int(c['c_factor']) / 1e5:g}%  borrowable {'yes' if int(c['l_factor']) else 'no '}  "
              f"supplied {int(d['b_supply']) * int(d['b_rate']) / 1e19:,.2f}  borrowed {int(d['d_supply']) * int(d['d_rate']) / 1e19:,.2f}")


if __name__ == "__main__":
    main()

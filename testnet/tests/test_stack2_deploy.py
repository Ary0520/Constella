"""Tests for testnet/stack2_deploy.py. Nothing here touches a network: the chain is a recording fake, and the plan is pure."""
import json
import re
import sys
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from stellar_sdk import Address, Asset, Keypair, StrKey

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import stack2_deploy as S  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
ORACLE = "CCQEPZH4HFEBARYSKXBY7TTQXMI4I4OSLDX7XXFD5Y7QNKSGHDPZAL74"
OLD_FACTORY = "CCXPHBOIRWZRSYUQOCPRUPN62GT4WDPSPK3U454ZVGQHLEN2XK3Q3QOW"
OLD_PAIR = "CD2TAYCQZEY7U5CTUOV5QSGWHJNN4ZRPRUSMN2KRM2ZE6ZGX5TNU76H2"
KEEPER = "GBKNQYLZAZGAJQO3GPPDAWED3TISRVBHVYZUKPFVCRYJZVVMIZ2RL4TK"


def base_state() -> dict:
    return {"contracts": {"oracle": ORACLE, "vault_factory": OLD_FACTORY},
            "network": {"passphrase": S.TESTNET}, "accounts": {"admin": Keypair.random().public_key, "keeper": KEEPER}}


# ---------------------------------------------------------------- a recording fake of the chain
class FakeBuilder:
    def __init__(self, log):
        self.log = log

    def __getattr__(self, name):
        def op(*a, **k):
            self.log.append(("builder", name, a, k))
            return self
        return op

    def build(self):
        return self


class FakeNet:
    """Records every call in order. view() answers from `views`; deploys return valid fresh contract ids."""
    def __init__(self, hashes=None):
        self.calls, self.sacs = [], set()
        self.server = SimpleNamespace(load_account=lambda pub: None)
        self.settings = {"oracle": SimpleNamespace(address=ORACLE), "treasury": SimpleNamespace(address=KEEPER), "keeper": SimpleNamespace(address=KEEPER),
                         "default_fee_bps": 1000, "max_tvl_cap": 10_000_000_000_000, "router": SimpleNamespace(address=S.ROUTER)}
        self.pair_reserves = (Decimal("64.37"), Decimal("5276.75"))   # (USDC, CETES) in the old pair

    def rec(self, kind, *a):
        self.calls.append((kind, *a))

    def fund(self, kp):
        self.rec("fund")

    def upload(self, src, path):
        self.rec("upload", Path(path).name)
        import hashlib
        return hashlib.sha256(Path(path).read_bytes()).digest()

    def deploy(self, src, wasm_hash, args=None):
        self.rec("deploy", bytes(wasm_hash).hex()[:8], len(list(args or [])))
        self.deploy_args = getattr(self, "deploy_args", []) + [list(args or [])]
        return StrKey.encode_contract(__import__("os").urandom(32))

    def invoke(self, src, contract, fn, args=(), signers=None):
        self.rec("invoke", contract, fn)
        if fn == "add_liquidity":
            self.made = True
        return None

    def soroban(self, src, build, signers=None):
        log = []
        build(FakeBuilder(log))
        name = log[0][1]
        self.rec("soroban", name)
        if name == "append_create_stellar_asset_contract_from_asset_op":
            asset = log[0][2][0]
            self.sacs.add(asset.contract_id(S.TESTNET))
            return SimpleNamespace(address=asset.contract_id(S.TESTNET))

    def classic(self, src, build, signers=None):
        log = []
        build(FakeBuilder(log))
        self.rec("classic", log[0][1], log[0][2])

    def view(self, contract, fn, args=(), source=None):
        self.rec("view", contract, fn)
        if fn == "name":
            if contract in self.sacs or contract in (S.CETES_SAC, S.TESOURO_SAC, S.USTRY_SAC):
                return "x"
            raise RuntimeError("no such contract")
        if fn in ("get_source", "get_pending_source"):
            return None
        if fn == "get_settings":
            return self.settings
        if fn == "get_pair":
            if getattr(self, "made", False):
                return SimpleNamespace(address=StrKey.encode_contract(b"\x07" * 32))
            raise RuntimeError("Error(Contract, #205)")
        raise AssertionError(f"unexpected view {fn}")


def make_ctx(tmp_path, state=None, net=None, cfg=None, price_for=None, feeder=None, log=None):
    """A Ctx over fakes. `price_for(code)` returns the oracle price (Decimal) or None."""
    state = state if state is not None else base_state()
    net = net or FakeNet()
    keys = {n: Keypair.random() for n in ["admin", "lp", "keeper"] + S.FEEDER_KEYS}
    out = []
    saved = []
    horizon_flags = {"auth_required": False, "auth_revocable": False, "auth_immutable": False, "auth_clawback_enabled": False}

    def horizon(path):
        pub = path.split("/")[2]
        if pub == keys["lp"].public_key:
            return {"balances": [{"asset_code": "USDC", "asset_issuer": S.USDC_ISSUER, "balance": "1583.25", "asset_type": "x"}, {"balance": "1994", "asset_type": "native"}]}
        return {"flags": horizon_flags, "balances": []}

    def price_view(contract, fn, args=(), source=None):
        net.rec("view", contract, fn)
        if fn == "asset_price":
            addr = Address.from_xdr_sc_address(args[0].address).address
            code = next((c for c in S.ASSETS if S.ASSETS[c].sac == addr), None) or next(
                (c for c, v in state.get("s2_assets", {}).items() if v["sac"] == addr), None)
            p = price_for(code) if price_for and code else None
            return {"price": int(p * S.ONE), "source": "x", "timestamp": 1} if p else None
        return FakeNet.view(net, contract, fn, args, source)

    net.view = price_view
    ctx = S.Ctx(state, lambda: saved.append(json.dumps(state)), net, keys, horizon, feeder or (lambda env, key: (0, "SUBMIT")), cfg or S.Cfg(),
                log=lambda *a: out.append(" ".join(map(str, a))), wasm_dir=tmp_path / "wasm", keys_path=tmp_path / "keys.json", sleep=lambda s: None)
    ctx.out, ctx.saved = out, saved
    return ctx


def write_wasms(d: Path, registry_ok=True):
    d.mkdir(parents=True, exist_ok=True)
    for n, f in S.WASMS.items():
        (d / f).write_bytes(b"\0asm" + n.encode() + (b"set_issuer_powers" if n == "registry" and registry_ok else b""))


# ---------------------------------------------------------------- the plan
def test_an_empty_state_gives_every_step_in_order_and_sends_nothing():
    plan = S.build_plan(base_state())
    steps = [a.step for a in plan]
    assert [s for s in S.STEPS if s in steps] == list(dict.fromkeys(steps)) == S.STEPS
    assert not any(a.done for a in plan)
    assert S.next_step(plan) == "code"
    assert [a.id for a in plan if a.step == "code"] == [f"code:upload:{n}" for n in ("registry", "policy", "vault_strategy", "vault_factory")]
    assert len({a.id for a in plan}) == len(plan), "action ids must be unique"
    assert all(a.op in S.EXECUTORS for a in plan)


def test_policy_and_factory_are_bound_to_the_existing_oracle_and_nothing_deploys_a_second_oracle():
    ids = [a.id for a in S.build_plan(base_state())]
    assert "policy:deploy" in ids and "factory:deploy" in ids
    assert not any("collateral" in i or "pool2" in i or "oracle:deploy" in i for i in ids)


def test_resume_after_a_partial_state_marks_what_is_done_and_points_at_the_next_step():
    st = base_state()
    st["s2_done"] = {f"code:upload:{n}": True for n in S.WASMS}
    st["s2_done"].update({f"keys:create:{k}": True for k in S.FEEDER_KEYS[:3]})
    plan = S.build_plan(st)
    assert S.step_complete(plan, "code") and not S.step_complete(plan, "keys")
    assert S.next_step(plan) == "keys"
    assert [a.id for a in plan if a.step == "keys" and not a.done] == [f"keys:create:{k}" for k in S.FEEDER_KEYS[3:]]


def test_the_plan_is_the_same_text_twice_and_names_no_secret():
    a, b = S.render_plan(base_state(), S.Cfg()), S.render_plan(base_state(), S.Cfg())
    assert a == b
    assert not S.SECRET_RE.search(a)


def test_registry_kinds_and_issuers():
    kinds = {c: S.ASSETS[c].kind for c in S.ASSETS}
    assert kinds == {"USDC": 0, "USTRY": 1, "CETES": 9, "TESOURO": 9, "TGOLD": 7, "TBTC": 8}
    assert S.REGISTRY_ORDER == ["USDC", "USTRY", "CETES", "TESOURO", "TGOLD", "TBTC"]


def test_gold_and_bitcoin_pause_at_300_bps_and_the_bonds_at_100():
    assert {c: S.ASSETS[c].gap_bps for c in S.NEW_PRICED} == {"TGOLD": 300, "TBTC": 300, "CETES": 100, "TESOURO": 100}


def test_every_registry_source_name_is_a_source_the_script_registers_on_the_oracle():
    plan = {a.id: a for a in S.build_plan(base_state())}
    for code in ("CETES", "TESOURO", "TGOLD", "TBTC"):
        listed = plan[f"registry:add:{code}"].params["sources"]
        registered = [s.source_id for s in S.SOURCES if s.asset == code]
        assert listed == registered and len(registered) == 2


def test_source_ids_sleeves_and_key_names_fit_what_the_contracts_accept():
    ids = [s.source_id for s in S.SOURCES]
    assert len(set(ids)) == len(ids)
    for name in ids + [a.sleeve for a in S.ASSETS.values() if a.sleeve] + list(S.ASSETS):
        assert re.fullmatch(r"[A-Za-z0-9_]{1,32}", name), name
    assert len(set(S.FEEDER_KEYS)) == len(S.FEEDER_KEYS)
    # a new source id never collides with stack 1's
    assert not set(ids) & {"EURC_REFLECTOR", "EURC_ECB", "ETHERFUSE_USTRY", "REDSTONE_USTRY"}


def test_a_feeder_key_exists_for_exactly_the_relayed_sources_and_never_for_direct_ones():
    for s in S.SOURCES:
        assert (s.how == "relay") == bool(s.feeder_key), s.source_id
    assert set(S.FEEDER_KEYS) == {"test_assets_issuer"} | {s.feeder_key for s in S.SOURCES if s.how == "relay"}


def test_every_source_of_an_asset_is_registered_before_any_first_price_in_the_plan():
    plan = [a.id for a in S.build_plan(base_state())]
    last_source = max(i for i, a in enumerate(plan) if a.startswith("oracle:source:"))
    first_price = min(i for i, a in enumerate(plan) if a.startswith("oracle:price:"))
    assert last_source < first_price
    assert max(i for i, a in enumerate(plan) if a.startswith("oracle:sleeve:")) < min(i for i, a in enumerate(plan) if a.startswith("oracle:source:"))


def test_the_feeder_kinds_and_profiles_the_relays_name_exist_in_services_feeder():
    main = (REPO / "services/feeder/src/constella_feeder/main.py").read_text()
    pricing = (REPO / "services/feeder/src/constella_feeder/pricing.py").read_text()
    built = set(re.findall(r'kind == "(\w+)"', main))
    assert S.SUPPORTED_FEEDER_KINDS <= built | {"ecb_eurc"}
    for s in S.SOURCES:
        if s.how == "relay" and not s.blocked_by:
            assert s.relay_env["FEEDER_KIND"] in built, s.source_id
        profile = s.relay_env.get("FEEDER_PROFILE") or s.relay_env.get("ETHERFUSE_SYMBOL") or s.relay_env.get("REDSTONE_FEED")
        if s.how == "relay" and profile:
            assert f'"{profile}": Profile' in pricing, f"{s.source_id}: no relay profile {profile}"
    blocked = [s.source_id for s in S.SOURCES if s.blocked_by]
    assert blocked == [], "21 Dec: the Reflector FX relay was written, so nothing waits for a feeder kind"
    assert "reflector_fx" in built


# ---------------------------------------------------------------- testnet only
@pytest.mark.parametrize("network", ["mainnet", "public", "futurenet", ""])
def test_any_network_but_testnet_is_refused(network):
    with pytest.raises(SystemExit) as e:
        S.require_testnet(S.TESTNET, S.DEFAULT_RPC, {}, network)
    assert "REFUSED" in str(e.value)


def test_the_mainnet_passphrase_a_mainnet_rpc_and_a_mainnet_state_file_are_refused():
    from stellar_sdk import Network
    with pytest.raises(SystemExit):
        S.require_testnet(Network.PUBLIC_NETWORK_PASSPHRASE, S.DEFAULT_RPC)
    for rpc in ("https://mainnet.sorobanrpc.com", "https://rpc.lightsail.network", "https://soroban-rpc.mainnet.stellar.gateway.fm"):
        with pytest.raises(SystemExit):
            S.require_testnet(S.TESTNET, rpc)
    with pytest.raises(SystemExit):
        S.require_testnet(S.TESTNET, S.DEFAULT_RPC, {"network": {"passphrase": Network.PUBLIC_NETWORK_PASSPHRASE}})
    S.require_testnet(S.TESTNET, S.DEFAULT_RPC, base_state())


def test_the_command_line_refuses_mainnet_before_reading_anything_else(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "Net", lambda *a, **k: pytest.fail("a chain connection was made"))
    with pytest.raises(SystemExit) as e:
        S.main(["--network", "mainnet", "--state", str(tmp_path / "nope.json")])
    assert "testnet" in str(e.value)
    monkeypatch.setenv("RPC_URL", "https://mainnet.sorobanrpc.com")
    with pytest.raises(SystemExit):
        S.main(["--state", str(tmp_path / "nope.json")])


def test_plan_mode_is_the_default_writes_nothing_and_never_connects(tmp_path, monkeypatch, capsys):
    state_file = tmp_path / "config.json"
    state_file.write_text(json.dumps(base_state()))
    before = state_file.read_text()
    monkeypatch.setattr(S, "Net", lambda *a, **k: pytest.fail("a chain connection was made"))
    monkeypatch.setattr(S, "atomic_write", lambda *a, **k: pytest.fail("a file was written"))
    write_wasms(tmp_path / "wasm")
    assert S.main(["--state", str(state_file), "--keys", str(tmp_path / "keys.json"), "--wasm-dir", str(tmp_path / "wasm")]) == 0
    assert state_file.read_text() == before
    assert not (tmp_path / "keys.json").exists()
    assert "Nothing is sent" in capsys.readouterr().out


def test_sending_needs_a_known_step_name(tmp_path):
    f = tmp_path / "c.json"
    f.write_text(json.dumps(base_state()))
    with pytest.raises(SystemExit):
        S.main(["--send", "everything", "--state", str(f)])
    with pytest.raises(SystemExit):
        S.main(["--send", "code,keys", "--state", str(f)])


def test_a_step_refuses_while_the_steps_it_needs_are_not_done(tmp_path):
    ctx = make_ctx(tmp_path)
    for step in ("registry", "factory", "markets"):
        with pytest.raises(SystemExit) as e:
            S.run_step(ctx, step)
        assert "needs step" in str(e.value)
    assert ctx.net.calls == []


# ---------------------------------------------------------------- wasm
def test_a_missing_wasm_refuses_before_anything_is_uploaded(tmp_path):
    write_wasms(tmp_path / "wasm")
    (tmp_path / "wasm" / S.WASMS["vault_factory"]).unlink()
    ctx = make_ctx(tmp_path)
    with pytest.raises(SystemExit) as e:
        S.run_step(ctx, "code")
    assert "wasm missing" in str(e.value)
    assert ctx.net.calls == []


def test_a_registry_wasm_without_issuer_powers_is_not_the_step_20_build(tmp_path):
    write_wasms(tmp_path / "wasm", registry_ok=False)
    with pytest.raises(SystemExit) as e:
        S.wasm_info(tmp_path / "wasm")
    assert "step 20" in str(e.value)


def test_code_step_uploads_four_and_records_their_hashes_and_resumes(tmp_path):
    write_wasms(tmp_path / "wasm")
    ctx = make_ctx(tmp_path)
    assert S.run_step(ctx, "code") == 0
    assert [c[1] for c in ctx.net.calls if c[0] == "upload"] == list(S.WASMS.values())
    assert set(ctx.state["s2_wasm_hashes"]) == set(S.WASMS)
    ctx.net.calls.clear()
    S.run_step(ctx, "code")
    assert ctx.net.calls == [], "a finished step sends nothing the second time"


# ---------------------------------------------------------------- issuer powers
def test_the_issuer_powers_table_says_what_the_issuers_flags_allow():
    ef, usdc = S.ASSETS["CETES"].powers, S.ASSETS["USDC"].powers
    assert (ef.can_freeze, ef.can_claw_back, ef.can_pause, ef.can_upgrade) == (True, True, False, False)
    assert (usdc.can_freeze, usdc.can_claw_back) == (True, False)
    for c in ("USTRY", "CETES", "TESOURO"):
        assert S.ASSETS[c].powers == ef
    assert S.ASSETS["TGOLD"].powers is None and S.ASSETS["TBTC"].powers is None, "ours are read from Horizon, never assumed"
    for p in (ef, usdc):
        assert 0 < len(p.source.encode()) <= 200 and "21 Dec 2026" in p.source


def test_powers_from_our_own_issuers_flags():
    none = {"auth_required": False, "auth_revocable": False, "auth_immutable": False, "auth_clawback_enabled": False}
    assert S.powers_from_flags(none, "s") == S.Powers(False, False, False, False, "s")
    assert S.powers_from_flags({**none, "auth_revocable": True}, "s").can_freeze
    assert S.powers_from_flags({**none, "auth_clawback_enabled": True}, "s").can_claw_back
    src = S.own_powers_source(Keypair.random().public_key, none, "21 Dec 2026")
    assert len(src.encode()) <= 200 and "none" in src


def test_the_registry_step_writes_our_issuers_real_flags_not_a_guess(tmp_path):
    write_wasms(tmp_path / "wasm")
    ctx = make_ctx(tmp_path)
    for step in ("code", "keys", "test_assets"):
        S.run_step(ctx, step)
    flags = {"auth_required": False, "auth_revocable": True, "auth_immutable": False, "auth_clawback_enabled": False}
    real = ctx.horizon
    ctx.horizon = lambda path: {**real(path), "flags": flags} if path.split("/")[2] == ctx.state["s2_assets"]["TGOLD"]["issuer"] else real(path)
    seen = []
    orig = S.powers_from_flags
    S.powers_from_flags = lambda f, s: (seen.append(f), orig(f, s))[1]
    try:
        S.run_step(ctx, "registry")
    finally:
        S.powers_from_flags = orig
    assert flags in seen


# ---------------------------------------------------------------- pools and USDC
def test_default_pools_are_1250_a_side_so_baskets_can_trade_and_need_usdc_bought_first():
    # 21 Dec: $150 a side absorbed about $1 per trade; $1,250 lets the keeper's $2+ steps through. lp holds about 1,584 USDC,
    # so about 6,000 more is bought with friendbot XLM first (testnet/buy_test_usdc.py).
    fix = S.get_fix(S.Cfg())
    pools = S.size_pools(S.Cfg().pool_usd, S.REF_PRICE, fix)
    assert {p.code: p.usdc_side for p in pools} == {"TGOLD": 1250, "TBTC": 1250, "TESOURO": 1250, "CETES": 1250}
    exp, worst = S.usdc_total(pools, fix)
    assert Decimal("7200") < exp < Decimal("7300") and exp < worst < Decimal("7500")
    assert worst * S.HEADROOM > Decimal("1584"), "more than lp holds: buy test USDC first"


def test_the_total_is_pool_sides_plus_book_buys_plus_the_cetes_fix():
    fix = S.get_fix(S.Cfg())
    pools = S.size_pools(S.Cfg().pool_usd, S.REF_PRICE, fix)
    tes = next(p for p in pools if p.code == "TESOURO")
    assert tes.from_book == tes.token_amount and tes.book_cost_expected == tes.token_amount * S.ORDER_BOOK_ASK["TESOURO"]
    exp, _ = S.usdc_total(pools, fix)
    # At $1,250 a side the CETES fix (about 2,900 CETES) no longer fills the CETES side, so CETES is also bought on the book.
    assert exp == 4 * 1250 + fix.usdc_in + sum(p.book_cost_expected for p in pools)
    assert next(p for p in pools if p.code == "CETES").from_book > 0


def test_test_stand_ins_are_minted_not_bought_and_cost_no_usdc_beyond_their_side():
    pools = S.size_pools({"TGOLD": 150, "TBTC": 150, "TESOURO": 0, "CETES": 0}, S.REF_PRICE, None)
    assert [(p.code, p.from_mint == p.token_amount, p.book_cost_worst) for p in pools] == [("TGOLD", True, 0), ("TBTC", True, 0)]
    assert S.usdc_total(pools, None) == (300, 300)


def test_pool_size_is_a_flag_and_zero_skips_a_pool():
    cfg = S.cfg_from(S.parse(["--pool-tgold", "500", "--pool-tbtc", "0", "--pool-cetes", "0"]))
    assert cfg.pool_usd == {"TGOLD": 500, "TBTC": 0, "TESOURO": 1250, "CETES": 0}
    ids = [a.id for a in S.build_plan(base_state(), cfg)]
    assert "market:TGOLD:liquidity" in ids and "market:TBTC:liquidity" not in ids and "market:CETES:liquidity" not in ids
    assert "cetes_fix:swap" not in ids, "no CETES pool, no reason to touch the old pair"
    text = S.render_plan(base_state(), cfg)
    assert "TBTC/USDC pool" not in text and "500.00 USDC" in text
    with pytest.raises(SystemExit):
        S.cfg_from(S.parse(["--pool-tgold", "-1"]))


def test_the_plan_prints_the_usdc_total_before_any_step():
    text = S.render_plan(base_state(), S.Cfg())
    assert text.index("USDC the liquidity account") < text.index("STEP 1")
    assert re.search(r"about 7,?24\d\.\d\d expected", text), text[:400]


def test_a_pool_that_is_too_thin_for_baskets_is_said_out_loud():
    assert S.trade_capacity(Decimal(150), 100) == Decimal(150) * Decimal("0.007")
    assert S.trade_capacity(Decimal(150), 30) == 0
    assert "Baskets cannot trade" in S.render_plan(base_state(), S.Cfg())


# ---------------------------------------------------------------- the CETES fix
def test_the_old_cetes_pair_is_brought_to_the_oracle_price_by_one_swap():
    fix = S.cetes_fix(Decimal("64.37"), Decimal("5276.75"), Decimal("0.0596"))
    y, x = Decimal("64.37") + fix.usdc_in, Decimal("5276.75") - fix.cetes_out
    assert abs(y / x / Decimal("0.0596") - 1) < Decimal("0.002")
    assert Decimal("70") < fix.usdc_in < Decimal("90") and fix.net_value > 0


def test_a_pair_already_at_the_oracle_price_needs_no_fix_and_one_above_it_is_refused():
    assert S.cetes_fix(Decimal("300"), Decimal("5000"), Decimal("0.0596")) is None
    with pytest.raises(SystemExit):
        S.cetes_fix(Decimal("500"), Decimal("5000"), Decimal("0.0596"))


def test_the_fix_refuses_to_spend_more_than_the_flag_allows(tmp_path):
    ctx = make_ctx(tmp_path, price_for=lambda c: Decimal("0.0596"), cfg=S.Cfg(fix_max_usdc=Decimal("10")))
    orig = S.pair_reserves
    S.pair_reserves = lambda c: (OLD_PAIR, Decimal("64.37"), Decimal("5276.75"))
    try:
        with pytest.raises(SystemExit) as e:
            S.op_cetes_fix(ctx, S.Action("cetes_fix:swap", "cetes_fix", "", "cetes_fix"))
    finally:
        S.pair_reserves = orig
    assert "above --fix-max-usdc" in str(e.value)
    assert not [c for c in ctx.net.calls if c[0] == "invoke"]


# ---------------------------------------------------------------- the oracle step, run against the fake chain
def run_to_oracle(tmp_path, feeder=None, price_for=None):
    write_wasms(tmp_path / "wasm")
    ctx = make_ctx(tmp_path, feeder=feeder, price_for=price_for)
    for step in ("code", "keys", "test_assets"):
        S.run_step(ctx, step)
    return ctx


def test_every_source_is_registered_on_the_fake_chain_before_the_first_price_is_pushed(tmp_path):
    events = []
    ctx = run_to_oracle(tmp_path, feeder=lambda env, key: (events.append(("price", env["FEEDER_SOURCE_ID"])) or 0, "SUBMIT"))
    n_before = len(ctx.net.calls)
    left = S.run_step(ctx, "oracle")
    calls = ctx.net.calls[n_before:]
    fns = [c[2] for c in calls if c[0] == "invoke"]
    assert fns[:4] == ["configure_sleeve"] * 4
    assert fns[4:] == ["register_redstone_source", "register_reflector_source", "register_source", "register_source", "register_redstone_source",
                       "register_source", "register_source", "register_source"]
    assert [e[1] for e in events] == ["TGOLD_REDSTONE", "TGOLD_REFLECTOR", "CETES_ETHERFUSE", "TESOURO_REDSTONE", "TESOURO_ETHERFUSE"]
    assert left == 0
    done = ctx.state["s2_done"]
    assert all(done.get(f"oracle:source:{s.source_id}") for s in S.SOURCES)
    assert done.get("oracle:price:TGOLD_REFLECTOR")


def test_a_first_price_refuses_if_a_sibling_source_is_not_registered(tmp_path):
    ctx = run_to_oracle(tmp_path)
    ctx.state.setdefault("s2_done", {})["oracle:source:TESOURO_REDSTONE"] = True
    with pytest.raises(SystemExit) as e:
        S.op_first_price(ctx, S.Action("oracle:price:TESOURO_REDSTONE", "oracle", "", "first_price", {"source": "TESOURO_REDSTONE"}))
    assert "TESOURO_ETHERFUSE is not registered yet" in str(e.value)


def test_a_source_already_on_the_oracle_is_marked_done_and_never_registered_twice(tmp_path):
    ctx = run_to_oracle(tmp_path)
    real = ctx.net.view
    ctx.net.view = lambda c, fn, a=(), s=None: {"source_id": "x"} if fn == "get_source" else real(c, fn, a, s)
    n = len(ctx.net.calls)
    S.op_source(ctx, S.Action("oracle:source:TBTC_REDSTONE", "oracle", "", "source", {"source": "TBTC_REDSTONE"}))
    assert not [c for c in ctx.net.calls[n:] if c[0] == "invoke"]
    assert ctx.state["s2_done"]["oracle:source:TBTC_REDSTONE"]


def test_a_failed_feeder_stops_the_action_and_leaves_it_undone(tmp_path):
    ctx = run_to_oracle(tmp_path, feeder=lambda env, key: (2, "REFUSED: outside sanity band"))
    with pytest.raises(RuntimeError):
        S.run_step(ctx, "oracle")
    assert not ctx.state["s2_done"].get("oracle:price:TGOLD_REDSTONE")
    assert ctx.state["s2_done"]["oracle:source:TESOURO_ETHERFUSE"], "what was registered stays recorded"


def test_the_oracle_step_never_deploys_or_replaces_the_oracle(tmp_path):
    ctx = run_to_oracle(tmp_path)
    S.run_step(ctx, "oracle")
    assert not [c for c in ctx.net.calls if c[0] == "deploy"], "no contract is deployed in the oracle step"
    assert all(c[1] == ORACLE for c in ctx.net.calls if c[0] == "invoke" and c[2] in ("configure_sleeve", "register_source", "register_redstone_source", "register_reflector_source"))


def test_no_secret_reaches_the_log_or_the_saved_state(tmp_path):
    ctx_secret = [Keypair.random().secret]
    ctx = run_to_oracle(tmp_path, feeder=lambda env, key: (0, "SUBMIT " + ctx_secret[0]))
    S.run_step(ctx, "oracle")
    blob = "\n".join(ctx.out + ctx.saved)
    assert not S.SECRET_RE.search(blob)
    assert not any(kp.secret in blob for kp in ctx.keys.values())
    assert S.scrub("boom " + ctx_secret[0]) == "boom [secret removed]"


def test_the_feeder_gets_the_secret_by_environment_only_and_the_state_keeps_public_keys(tmp_path):
    seen = {}
    ctx = run_to_oracle(tmp_path, feeder=lambda env, key: (seen.update({key: env}) or 0, "SUBMIT"))
    S.run_step(ctx, "oracle")
    assert all("FEEDER_SECRET" not in env for env in seen.values()), "the runner adds the secret itself; the plan never holds it"
    assert all(env["CONSTELLA_NETWORK"] == "testnet" and env["CONSTELLA_ORACLE_ID"] == ORACLE for env in seen.values())
    assert set(ctx.state["s2_keys"]) == set(S.FEEDER_KEYS)
    assert all(v.startswith("G") for v in ctx.state["s2_keys"].values())


# ---------------------------------------------------------------- keys and test assets
def test_the_keys_step_creates_named_keys_in_a_mode_600_file_and_prints_only_public_keys(tmp_path):
    write_wasms(tmp_path / "wasm")
    ctx = make_ctx(tmp_path)
    ctx.keys.clear()
    ctx.net.server.load_account = lambda pub: (_ for _ in ()).throw(RuntimeError("no account"))
    S.run_step(ctx, "keys")
    f = tmp_path / "keys.json"
    assert (f.stat().st_mode & 0o777) == 0o600
    raw = json.loads(f.read_text())
    assert set(raw) == set(S.FEEDER_KEYS)
    assert not S.SECRET_RE.search("\n".join(ctx.out + ctx.saved))
    assert [c for c in ctx.net.calls if c[0] == "fund"] and len([c for c in ctx.net.calls if c[0] == "fund"]) == len(S.FEEDER_KEYS)
    before = f.read_text()
    ctx.state["s2_done"] = {}
    S.run_step(ctx, "keys")
    assert f.read_text() == before, "an existing key is never replaced"


def test_test_assets_get_their_own_issuer_contract_and_label_and_no_flags_are_set(tmp_path):
    ctx = run_to_oracle(tmp_path)
    iss = ctx.keys["test_assets_issuer"].public_key
    for code in ("TGOLD", "TBTC"):
        want = Asset(code, iss).contract_id(S.TESTNET)
        assert ctx.state["s2_assets"][code]["sac"] == want and want in ctx.net.sacs
    ops = [c[1] for c in ctx.net.calls if c[0] == "classic"]
    assert "append_set_options_op" not in ops and "append_manage_data_op" in ops
    assert ops.count("append_change_trust_op") == 4, "lp trusts TGOLD, TBTC, CETES and TESOURO before anything is sent to it"


# ---------------------------------------------------------------- policy and factory
def test_factory_2_copies_todays_settings_and_binds_the_existing_oracle(tmp_path):
    write_wasms(tmp_path / "wasm")
    ctx = make_ctx(tmp_path)
    for step in ("code", "keys", "test_assets", "registry", "policy", "factory"):
        S.run_step(ctx, step)
    assert {"s2_registry", "s2_policy", "s2_vault_factory"} <= set(ctx.c)
    assert ctx.state["s2_factory_settings_copied"] == {"fee_bps": 1000, "max_tvl_cap": 10_000_000_000_000}
    deploys = [c for c in ctx.net.calls if c[0] == "deploy"]
    assert [d[2] for d in deploys] == [1, 2, 10], "registry(admin), policy(admin, oracle), factory(10 settings)"


def test_factory_refuses_when_todays_factory_is_bound_to_another_oracle(tmp_path):
    write_wasms(tmp_path / "wasm")
    ctx = make_ctx(tmp_path)
    for step in ("code", "keys", "test_assets", "registry", "policy"):
        S.run_step(ctx, step)
    ctx.net.settings["oracle"] = SimpleNamespace(address=S.ROUTER)
    with pytest.raises(SystemExit):
        S.run_step(ctx, "factory")
    assert "s2_vault_factory" not in ctx.c


# ---------------------------------------------------------------- the markets step
def test_markets_skip_what_has_no_oracle_price_yet_and_stop_for_no_one_else(tmp_path):
    write_wasms(tmp_path / "wasm")
    ctx = make_ctx(tmp_path, price_for=lambda c: {"TBTC": Decimal("45700")}.get(c))
    for step in ("code", "keys", "test_assets"):
        S.run_step(ctx, step)
    ctx.state["s2_done"]["cetes_fix:swap"] = True
    ctx.horizon = lambda path: {"balances": [{"asset_code": "USDC", "asset_issuer": S.USDC_ISSUER, "balance": "1583", "asset_type": "x"}, {"asset_code": "TBTC", "asset_issuer": ctx.kp("test_assets_issuer").public_key, "balance": "1", "asset_type": "x"}]}
    left = S.run_step(ctx, "markets")
    done = ctx.state["s2_done"]
    assert done.get("market:TBTC:mint") and done.get("market:TBTC:liquidity")
    assert not done.get("market:TGOLD:mint") and not done.get("market:TESOURO:buy") and not done.get("market:CETES:liquidity")
    assert left == 6, "TGOLD (2 actions), TESOURO (2) and CETES (2: a book buy, then the pool) wait for a price"
    assert ctx.state["s2_pools"]["TBTC"]["usdc"] == "1250"


def test_an_existing_pair_far_from_the_oracle_price_blocks_seeding_it(tmp_path):
    ctx = make_ctx(tmp_path, price_for=lambda c: Decimal("0.0596"))
    ctx.state["s2_assets"] = {}
    orig = S.pair_reserves
    S.pair_reserves = lambda c: (OLD_PAIR, Decimal("64.37"), Decimal("5276.75"))
    ctx.net.pairs = {S.CETES_SAC: OLD_PAIR}
    real = ctx.net.view
    ctx.net.view = lambda c, fn, a=(), s=None: OLD_PAIR if fn == "get_pair" else real(c, fn, a, s)
    ctx.horizon = lambda path: {"balances": [{"asset_code": "USDC", "asset_issuer": S.USDC_ISSUER, "balance": "1583", "asset_type": "x"}, {"asset_code": "CETES", "asset_issuer": S.ETHERFUSE_ISSUER, "balance": "9999", "asset_type": "x"}]}
    try:
        with pytest.raises(SystemExit) as e:
            S.op_liquidity(ctx, S.Action("market:CETES:liquidity", "markets", "", "liquidity", {"code": "CETES"}))
    finally:
        S.pair_reserves = orig
    assert "bring it to the oracle price first" in str(e.value)
    assert not [c for c in ctx.net.calls if c[0] == "invoke"]


def test_spending_steps_refuse_when_the_lp_account_cannot_cover_them(tmp_path):
    ctx = make_ctx(tmp_path)
    ctx.horizon = lambda path: {"balances": [{"asset_code": "USDC", "asset_issuer": S.USDC_ISSUER, "balance": "100", "asset_type": "x"}]}
    with pytest.raises(SystemExit) as e:
        S.need_usdc(ctx, Decimal("150"))
    assert "holds 100.00 USDC" in str(e.value)
    S.need_usdc(ctx, Decimal("90"))


def addr_of(v):
    return Address.from_xdr_sc_address(v.address).address


def test_policy_2_and_factory_2_take_the_existing_oracle_and_the_new_registry_and_policy(tmp_path):
    write_wasms(tmp_path / "wasm")
    ctx = make_ctx(tmp_path)
    for step in ("code", "keys", "test_assets", "registry", "policy", "factory"):
        S.run_step(ctx, step)
    reg_args, pol_args, fac_args = ctx.net.deploy_args
    assert addr_of(pol_args[1]) == ORACLE
    assert [addr_of(fac_args[i]) for i in (2, 3, 4)] == [ctx.c["s2_registry"], ORACLE, ctx.c["s2_policy"]]
    assert addr_of(fac_args[8]) == KEEPER and addr_of(fac_args[9]) == S.ROUTER, "the same keeper and router as today's factory"


def test_a_resumed_markets_step_does_not_count_a_pool_that_is_already_seeded(tmp_path):
    ctx = make_ctx(tmp_path, price_for=lambda c: Decimal("45700"))
    ctx.state["s2_assets"] = {"TBTC": {"sac": S.Asset("TBTC", Keypair.random().public_key).contract_id(S.TESTNET)}}
    ctx.state["s2_done"] = {"market:TBTC:liquidity": True}
    ctx.horizon = lambda path: {"balances": []}
    ctx.cfg = S.Cfg(pool_usd={"TGOLD": 0, "TBTC": 150, "TESOURO": 0, "CETES": 0})
    prices, pools = S.market_plan(ctx)
    assert pools == [] and prices == {}


def test_the_lp_account_trusts_the_bonds_before_the_cetes_swap_needs_to_receive_them():
    plan = [a.id for a in S.build_plan(base_state())]
    assert plan.index("assets:trust:CETES") < plan.index("cetes_fix:swap")
    assert "assets:trust:TESOURO" in plan and plan.index("assets:trust:TESOURO") < plan.index("market:TESOURO:buy")


def test_keys_json_entries_that_are_not_stellar_seeds_are_ignored_and_never_echoed():
    # 21 Dec 2026: an API token in keys.json was parsed as a seed and its value appeared in the error.
    assert S.stellar_secret(Keypair.random().secret)
    for v in ("KW6AQ-not-a-seed", "", None, 42, "SNOTVALID"):
        assert not S.stellar_secret(v)


def test_balances_are_read_by_code_and_issuer(tmp_path):
    # 21 Dec 2026: lp holds Circle's USDC and Blend's test USDC; matching the code alone read the empty one.
    ctx = make_ctx(tmp_path)
    ctx.horizon = lambda path: {"balances": [
        {"asset_code": "USDC", "asset_issuer": "GATALTGTWIOT6BUDBCZM3Q4OQ4BO2COLOAZ7IYSKPLC2PMSOPPGF5V56", "balance": "0", "asset_type": "x"},
        {"asset_code": "USDC", "asset_issuer": S.USDC_ISSUER, "balance": "23583.2588487", "asset_type": "x"},
        {"asset_type": "native", "balance": "141901"}]}
    assert ctx.balance("GLP", "USDC") == Decimal("23583.2588487")
    assert ctx.balance("GLP", "XLM") == Decimal("141901")
    assert ctx.balance("GLP", "CETES") == 0



def test_each_test_asset_gets_its_own_label_key():
    # Found 21 Dec 2026 (grant-forms agent): both labels were written to one key on the shared issuer, so test bitcoin's label
    # replaced test gold's on chain.
    written = []

    class Builder:
        def append_manage_data_op(self, name, value):
            written.append((name, value))
            return self

    class Net:
        def classic(self, kp, build):
            build(Builder())

    ctx = SimpleNamespace(kp=lambda name: "KP", net=Net(), mark=lambda i: None)
    for code in ("TGOLD", "TBTC"):
        S.op_label(ctx, SimpleNamespace(id=f"assets:label:{code}", params={"code": code}))
    names = [n for n, _ in written]
    assert len(set(names)) == 2 and "TGOLD" in names[0] and "TBTC" in names[1]
    assert all(len(n) <= 64 and len(v) <= 64 for n, v in written)

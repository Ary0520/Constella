"""Step 20 P2-A (21 Dec 2026): the engine knows stack 2's assets. Each new asset carries its own exposure "currency" (CETES MXN,
TESOURO BRL, test gold XAU, test bitcoin BTC), so the optimizer's hard rule "a currency the thesis did not ask for gets 0%"
keeps each one out unless the person asks for it. Entries are in the exact shape stack 2's registry returns (read 21 Dec)."""
import pytest

from src.api import Engine
from src.optimizer import InfeasibleAllocation, optimize_portfolio
from src.parser import parse_thesis
from src.registry_sync import candidates_from_entries
from src.retriever import AssetRegistry, retrieve_candidates
from tests.fixtures import entry, fixture_address

USDC_TESTNET = "CBIELTK6YBZJU5UP2WWQEUCYKLPU6AUNZ2BQ4WWFEIE3USCIHMXQDAMA"


def stack2_entries():
    return [
        entry("USDC", "CIRCLE", 0, USDC_TESTNET),
        entry("USTRY", "ETHERFUSE", 1, fixture_address("USTRY"), tier=1, blocked=["US"]),
        entry("CETES", "ETHERFUSE", 9, fixture_address("CETES"), tier=1, blocked=["US"]),
        entry("TESOURO", "ETHERFUSE", 9, fixture_address("TESOURO"), tier=1, blocked=["US"]),
        entry("TGOLD", "CONSTELLA_TEST_GOLD", 7, fixture_address("TGOLD"), tier=1),
        entry("TBTC", "CONSTELLA_TEST_BTC", 8, fixture_address("TBTC"), tier=1),
    ]


def stack2_registry() -> AssetRegistry:
    reg = AssetRegistry.from_entries(stack2_entries())
    for a in reg.list_assets():
        a.current_yield_pct = {"USTRY": 3.6}.get(a.asset_id, 0.0)
    return reg


def build(exposure, **draft):
    d = parse_thesis("Keep my savings safe.", jurisdiction="DE").model_copy(update={"currency_exposure": exposure, **draft})
    cands = retrieve_candidates(d, stack2_registry())
    return optimize_portfolio(d, cands, numeraire="USDC")


def test_every_stack2_asset_is_known_with_its_own_exposure():
    cands, skipped = candidates_from_entries(stack2_entries())
    assert skipped == []
    cur = {c.asset_id: c.currency for c in cands}
    assert cur == {"USDC": "USD", "USTRY": "USD", "CETES": "MXN", "TESOURO": "BRL", "TGOLD": "XAU", "TBTC": "BTC"}


def test_the_test_stand_ins_say_so_in_their_name():
    names = {c.asset_id: c.display_name for c in candidates_from_entries(stack2_entries())[0]}
    assert "test" in names["TGOLD"].lower() and "test" in names["TBTC"].lower()
    assert "mex" in names["CETES"].lower() and "bra" in names["TESOURO"].lower()


def test_a_dollar_basket_on_stack_2_holds_none_of_the_new_assets():
    opt = build({"USD": 1.0})
    held = {a for a, w in opt.weights_bps.items() if w > 0}
    assert held <= {"USDC", "USTRY"}


def test_twenty_percent_gold_puts_gold_in_and_nothing_else_new():
    opt = build({"USD": 0.8, "XAU": 0.2})
    w = opt.weights_bps
    assert 1500 <= w.get("TGOLD", 0) <= 2500
    assert not any(w.get(a, 0) for a in ("TBTC", "CETES", "TESOURO"))


def test_a_request_with_no_dollars_still_has_dollar_cash_and_answers_with_the_nearest_mix():
    # Review 21 Dec: "100% gold" failed before any solve ("no eligible cash asset in XAU can be the vault currency").
    d = parse_thesis("Keep my savings safe.", jurisdiction="DE").model_copy(update={"currency_exposure": {"XAU": 1.0}})
    cands = retrieve_candidates(d, stack2_registry())
    assert "USDC" in {c.asset_id for c in cands}, "the vault's dollar cash is always a candidate"
    with pytest.raises(InfeasibleAllocation) as e:
        optimize_portfolio(d, cands, numeraire="USDC")
    near = e.value.nearest
    assert near is not None
    assert near.weights_bps.get("TGOLD", 0) <= 2500 and near.weights_bps.get("USDC", 0) >= 1000


def test_the_three_etherfuse_assets_share_one_issuer_cap():
    with pytest.raises(InfeasibleAllocation) as e:
        build({"USD": 0.6, "MXN": 0.2, "BRL": 0.2})
    assert any("ETHERFUSE" in r for r in e.value.reasons)


def test_engine_on_stack_2_builds_a_gold_basket_end_to_end():
    eng = Engine(stack2_registry, stack=2)
    status, out = eng.thesis({"text": "80% in dollars and 20% in gold.", "jurisdiction": "DE", "investor_class": "retail"})
    assert status == 200, out
    assert out["stack"] == 2 and out["allocation"]["weights_bps"].get("TGOLD", 0) >= 1500


def test_switching_euros_off_moves_only_the_euro_share_to_dollars():
    # Review 21 Dec: the reset to all dollars wiped the gold share ("20% in euros and 20% in gold" -> USDC 75 / USTRY 25).
    eng = Engine(stack2_registry, stack=2, assets_off=("EURC",))
    status, out = eng.thesis({"text": "20% in euros, 20% in gold.", "jurisdiction": "DE", "investor_class": "retail"})
    assert status == 200, out
    assert out["allocation"]["weights_bps"].get("TGOLD", 0) >= 1500


def test_stack_one_still_reads_gold_as_nothing_it_holds():
    from tests.fixtures import fixture_registry
    status, out = Engine(fixture_registry).thesis({"text": "Savings in dollars, 20% in gold.", "jurisdiction": "DE",
                                                   "investor_class": "retail"})
    assert status == 200 and "XAU" not in out["draft"]["currency_exposure"]


def test_at_most_ten_percent_bitcoin_never_builds_more_than_ten_percent():
    # Review 21 Dec: "at most 10% in bitcoin" built 12.5% (a target with 5% either side).
    status, out = Engine(stack2_registry, stack=2).thesis({"text": "At most 10% in bitcoin, the rest in dollars.",
                                                           "jurisdiction": "DE", "investor_class": "retail"})
    assert status == 200, out
    assert 0 < out["allocation"]["weights_bps"].get("TBTC", 0) <= 1000


def test_stack_one_with_euros_switched_off_builds_as_before():
    # Review 2, 21 Dec: with the live ASSETS_OFF=EURC these returned INFEASIBLE; on main they built all-dollar baskets.
    from tests.fixtures import fixture_registry
    eng = Engine(fixture_registry, assets_off=("EURC",))
    for text in ("Park 18 months of runway safe, 70% dollar T-bill funds, 20% euro T-bills for payroll, 10% instant liquidity.",
                 "60% in dollars, 20% in euros, keep 20% instant cash."):
        status, out = eng.thesis({"text": text, "jurisdiction": "DE", "investor_class": "retail"})
        assert status == 200, (text, out.get("reasons"))
        assert out["draft"]["currency_exposure"] == {"USD": 1.0}


def test_euros_on_stack_2_go_to_dollars_and_say_so():
    # Review 2: "Savings in euros, 10% in gold" built 90% dollars with no message; "20% in euros and 10% in gold" failed.
    eng = Engine(stack2_registry, stack=2)
    for text in ("Savings in euros, 10% in gold.", "Keep 20% in euros and 10% in gold."):
        status, out = eng.thesis({"text": text, "jurisdiction": "DE", "investor_class": "retail"})
        assert status == 200, (text, out.get("reasons"))
        assert any(d["what"] == "euro" for d in out["differences"]), text
        assert out["allocation"]["weights_bps"].get("TGOLD", 0) >= 900


def test_an_asset_left_out_for_want_of_a_share_says_how_to_add_it():
    status, out = Engine(stack2_registry, stack=2).thesis({"text": "Savings in dollars, some gold.", "jurisdiction": "DE",
                                                           "investor_class": "retail", "asked": {"gold": 10}})
    gold = [d for d in out["differences"] if d["what"] == "gold"]
    assert gold and "isn't available" not in gold[0]["why"] and "%" in gold[0]["why"]


# P2-G (owner, 21 Dec 2026): "at MOST 15%" bitcoin in one basket. A halving then costs a basket at most about 7.5%.
def thesis2(text):
    return Engine(stack2_registry, stack=2).thesis({"text": text, "jurisdiction": "DE", "investor_class": "retail"})


def test_fifteen_percent_bitcoin_is_allowed():
    status, out = thesis2("15% in bitcoin, the rest in dollars.")
    assert status == 200 and out["allocation"]["weights_bps"]["TBTC"] == pytest.approx(1500, abs=10)


def test_more_bitcoin_than_fifteen_percent_is_never_built_and_the_reason_says_why():
    status, out = thesis2("20% in bitcoin, the rest in dollars.")
    assert status == 200 and out["allocation"]["weights_bps"]["TBTC"] <= 1500
    btc = [d for d in out["differences"] if d["what"] == "bitcoin"]
    assert btc and "15%" in btc[0]["why"]
    status, out = thesis2("30% in bitcoin, the rest in dollars.")
    assert status == 422 and out["nearest"]["weights_bps"].get("TBTC", 0) <= 1500
    assert any("15%" in r and "bitcoin" in r.lower() for r in out["reasons"])


def test_raising_the_per_asset_limit_does_not_raise_the_bitcoin_limit():
    status, out = thesis2("Up to 40% per asset and 40% per company; 15% in bitcoin; 30% in gold.")
    assert status == 200, out.get("reasons")
    w = out["allocation"]["weights_bps"]
    assert w["TBTC"] <= 1500 and w["TGOLD"] >= 2500


# P2-F: every built basket carries its past range (or says why not), and each holding's worst year as a stress.
def _history(with_btc=True):
    import pandas as pd
    from src.history import History, load_open
    f = load_open()
    if with_btc:
        f["btc_usd"] = [40000.0 * (1.01 ** k) for k in range(len(f))]
    return History(f, ["test"])


def test_a_built_basket_carries_its_best_and_worst_year():
    eng = Engine(stack2_registry, stack=2, history=lambda: _history())
    status, out = eng.thesis({"text": "20% in gold, 10% in bitcoin.", "jurisdiction": "DE", "investor_class": "retail"})
    assert status == 200
    h = out["history"]
    assert h["best"]["pct"] > h["worst"]["pct"] and "not a forecast" in h["note"]
    assert h["stress"]["basket_pct"] <= 0 and set(h["stress"]["by_asset"]) >= {"TGOLD", "TBTC"}


def test_without_bitcoin_history_a_bitcoin_basket_shows_no_figure_but_says_why():
    eng = Engine(stack2_registry, stack=2, history=lambda: _history(with_btc=False))
    status, out = eng.thesis({"text": "10% in bitcoin.", "jurisdiction": "DE", "investor_class": "retail"})
    assert status == 200 and out["history"]["best"] is None and out["history"]["without_history"] == ["TBTC"]


def test_no_history_provider_means_no_history_field_value():
    status, out = Engine(stack2_registry, stack=2).thesis({"text": "20% in gold.", "jurisdiction": "DE", "investor_class": "retail"})
    assert status == 200 and out["history"] is None


def test_a_missing_history_file_never_stops_the_engine(monkeypatch):
    import src.history as H
    from src.api import history_provider
    monkeypatch.setattr(H, "DATA_FILE", H.DATA_FILE.parent / "missing.csv")
    monkeypatch.setattr(H, "load_open", lambda path=H.DATA_FILE: (_ for _ in ()).throw(FileNotFoundError("missing.csv")))
    assert history_provider({"HISTORY_BTC": "0"})() is None

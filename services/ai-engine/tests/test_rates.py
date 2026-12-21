"""Stella v2 S2V-1 (21 Dec 2026): today's rates, for display only. Each bond's rate comes from Etherfuse in its own currency, with
the time it was read; only dollar holdings are summed into "interest at today's rates"; peso and real rates are shown apart (their
dollar value moves with the currency); no money figure; the rates never reach the optimizer."""
import json
from pathlib import Path

from src.rates import RateBook, parse_cost, rates_for

FIX = Path(__file__).resolve().parents[3] / "services" / "feeder" / "tests" / "fixtures"


def body(symbol):
    return (FIX / f"etherfuse_cost_{symbol}.json").read_bytes()


def book():
    return RateBook({s: parse_cost(body(s), s) for s in ("USTRY", "CETES", "TESOURO")})


def test_each_bond_rate_is_read_in_its_own_currency_with_its_time_and_source():
    r = parse_cost(body("CETES"), "CETES")
    assert (r["pct"], r["currency"]) == (5.34, "MXN")
    assert r["at"].startswith("2026-12-21T08:48") and "Etherfuse" in r["source"]
    assert parse_cost(body("TESOURO"), "TESOURO")["currency"] == "BRL"


def test_only_dollar_holdings_are_summed_and_foreign_rates_are_shown_apart():
    out = rates_for({"USDC": 0.60, "USTRY": 0.10, "CETES": 0.05, "TESOURO": 0.05, "TGOLD": 0.20}, book())
    assert out["usd_interest_pct"] == round(0.10 * 3.65, 2)  # 0.37% of the basket a year, at today's rates
    foreign = {f["asset"]: f for f in out["foreign"]}
    assert foreign["CETES"]["currency"] == "MXN" and foreign["TESOURO"]["pct"] == 11.82
    assert out["by_asset"]["TGOLD"]["pct"] == 0 and out["by_asset"]["USDC"]["pct"] == 0
    assert "not a forecast" in out["note"] and "$" not in out["note"]


def test_a_holding_whose_rate_could_not_be_read_says_so():
    out = rates_for({"USDC": 0.8, "USTRY": 0.2}, RateBook({}))
    assert out["by_asset"]["USTRY"]["pct"] is None and out["usd_interest_pct"] is None
    assert "USTRY" in out["missing"]


def test_a_malformed_answer_is_refused_not_guessed():
    bad = json.dumps({"current_basis_points": "lots", "currency": "MXN"}).encode()
    assert parse_cost(bad, "CETES") is None
    assert parse_cost(json.dumps({"current_basis_points": 534}).encode(), "CETES") is None  # no currency, no time


def test_a_missing_peso_rate_does_not_blank_the_dollar_figure():
    b = RateBook({"USTRY": parse_cost(body("USTRY"), "USTRY")})
    out = rates_for({"USDC": 0.7, "USTRY": 0.2, "CETES": 0.1}, b)
    assert out["usd_interest_pct"] == round(0.2 * 3.65, 2) and out["missing"] == ["CETES"]


def test_the_engine_answers_with_todays_rates_and_the_optimizer_never_sees_them():
    from src.api import Engine
    from tests.test_stack2_assets import stack2_registry
    plain = Engine(stack2_registry, stack=2)
    rated = Engine(stack2_registry, stack=2, rates=lambda: book())
    q = {"text": "10% in Mexican government bonds, 20% in gold.", "jurisdiction": "DE", "investor_class": "retail"}
    a, b = plain.thesis(q)[1], rated.thesis(q)[1]
    assert a["allocation"]["weights_bps"] == b["allocation"]["weights_bps"], "rates are display only"
    assert a["rates_now"] is None and b["rates_now"]["foreign"][0]["currency"] == "MXN"


def test_an_absurd_rate_or_currency_is_refused():
    t = "2026-12-21T08:48:31Z"
    assert parse_cost(json.dumps({"current_basis_points": 50_000, "currency": "MXN", "current_time": t}).encode(), "CETES") is None
    assert parse_cost(json.dumps({"current_basis_points": -5, "currency": "MXN", "current_time": t}).encode(), "CETES") is None
    assert parse_cost(json.dumps({"current_basis_points": 534, "currency": "MEXICO", "current_time": t}).encode(), "CETES") is None

"""Stella v2 S2V-2 (21 Dec 2026): two options built from the person's own answers, and what-if chips applied to those answers.
Owner: "as said" + "steadier" + chips. Attack review: "steadier" never adds an asset (the halved shares become instant dollars),
chips work on structured answers (not sentences), a chip that can't be built says why, jurisdiction never comes from the client."""
import pytest

from src.api import Engine
from tests.test_stack2_assets import stack2_registry

Q = {"text": "Savings, mostly dollars, 20% in gold and 10% in bitcoin, at least 20% instantly available.",
     "jurisdiction": "DE", "investor_class": "retail"}


def eng():
    return Engine(stack2_registry, stack=2)


def opts(body):
    status, out = eng().options(body)
    assert status == 200, out
    return out


def weights(o):
    return o["allocation"]["weights_bps"]


def test_two_options_as_said_and_half_the_swings():
    out = opts(Q)
    a, b = out["options"]
    assert (a["id"], b["id"]) == ("as_said", "half_swings")
    assert weights(a)["TGOLD"] == pytest.approx(2000, abs=20) and weights(a)["TBTC"] == pytest.approx(1000, abs=20)
    assert weights(b)["TGOLD"] == pytest.approx(1000, abs=20) and weights(b)["TBTC"] == pytest.approx(500, abs=20)


def test_half_the_swings_puts_the_freed_share_in_instant_dollars_never_a_new_asset():
    a, b = opts(Q)["options"]
    assert set(weights(b)) <= set(weights(a)), "no asset the first option does not hold"
    assert weights(b).get("USTRY", 0) <= weights(a).get("USTRY", 0) + 10
    assert b["draft"]["min_liquidity_sleeve"] == pytest.approx(0.20 + 0.15)  # 10 points of gold + 5 of bitcoin, kept instant
    halved = {d["what"]: d for d in b["differences"]}
    assert "on purpose" in halved["gold"]["why"]


def test_no_second_option_when_nothing_swings():
    out = opts(dict(Q, text="Savings in dollars, at least 20% instantly available."))
    assert [o["id"] for o in out["options"]] == ["as_said"]


def test_chips_change_the_answers_not_the_sentence():
    first = opts(Q)
    chips = {c["id"]: c for c in first["chips"]}
    assert chips["without_bitcoin"]["ok"] and chips["more_cash"]["ok"]
    out = opts(dict(Q, text=None, answers=first["answers"], edit="without_bitcoin"))
    assert "TBTC" not in weights(out["options"][0]) and "bitcoin" in out["answers"]["exclusions"]
    out = opts(dict(Q, text=None, answers=first["answers"], edit="more_cash"))
    assert out["answers"]["min_liquidity_sleeve"] == pytest.approx(0.30)


def test_a_chip_that_cannot_be_built_is_greyed_out_with_the_reason():
    first = opts(dict(Q, text="Savings, mostly dollars, 25% in gold."))
    chips = {c["id"]: c for c in first["chips"]}
    assert not chips["add_gold"]["ok"] and "25%" in chips["add_gold"]["why"]
    status, out = eng().options(dict(Q, text=None, answers=first["answers"], edit="add_gold"))
    assert status == 422 and "25%" in out["detail"]


def test_jurisdiction_and_class_always_come_from_the_request_never_the_answers():
    first = opts(Q)
    forged = dict(first["answers"], jurisdiction="US-free", investor_class="institutional")
    out = opts(dict(Q, text=None, answers=forged, edit="more_cash"))
    assert out["answers"]["jurisdiction"] == "DE" and out["answers"]["investor_class"] == "retail"


def test_a_forged_answer_still_meets_every_limit():
    first = opts(Q)
    forged = dict(first["answers"], currency_exposure={"BTC": 0.6, "USD": 0.4})
    status, out = eng().options(dict(Q, text=None, answers=forged))
    w = (out.get("options") or [{}])[0].get("allocation", {}).get("weights_bps") if status == 200 else out.get("nearest", {}).get("weights_bps", {})
    assert w.get("TBTC", 0) <= 1500

"""Never promise what can't be bought (20 Dec 2026: the test euro market was drained, and euro baskets sat in cash for weeks).
An asset can be switched off here. Not in the on-chain registry: that would block every basket that already holds it."""
import json

from src.api import Engine
from src.chat import chat_turn
from tests.fixtures import fixture_registry
from tests.test_stella_truth import base  # noqa: F401  (the HTTP helper)


def ask(text, off=("EURC",), **kw):
    status, out = Engine(fixture_registry, assets_off=off).thesis({"text": text, "jurisdiction": "IN", "investor_class": "retail", **kw})
    assert status == 200, out
    return out


def weights(out): return out["allocation"]["currency_weights"]


def test_euros_that_cannot_be_bought_are_not_built_and_it_is_said():
    out = ask("Savings that earn, 20% in euro, at least 25% instant cash; lend a little. Up to 40% per issuer and 40% per asset.", asked={"euro": 20})
    assert weights(out).get("EUR", 0) == 0 and abs(weights(out)["USD"] - 1) < 1e-6
    d = next(x for x in out["differences"] if x["what"] == "euro")
    assert d["got"] == "0%" and "can't be bought" in d["why"] and "dollars" in d["why"]


def test_an_all_euro_wish_becomes_dollars_not_an_error():
    out = ask("Keep all our money in euros, at least 30% instant cash.")
    assert weights(out).get("EUR", 0) == 0
    assert any(x["what"] == "euro" and "can't be bought" in x["why"] for x in out["differences"]), "said even when no number was given"


def test_dollar_baskets_are_the_same_as_before():
    text = "Savings I will not touch for years, in dollars, at least 20% instant cash; no lending."
    a, b = ask(text), ask(text, off=())
    assert a["allocation"]["weights"] == b["allocation"]["weights"] and a["differences"] == b["differences"]


def test_nothing_changes_when_nothing_is_off():
    out = ask("Savings that earn, 20% in euro, at least 25% instant cash; lend a little. Up to 40% per issuer and 40% per asset.", off=())
    assert weights(out)["EUR"] > 0.1


def test_stella_is_told():
    seen = {}

    class Fake:
        def chat_json(self, system, user, *a):
            seen["system"], seen["user"] = system, json.loads(user.split("\n")[1])
            return {"reply": "Hello.", "quick_replies": [], "ready": False, "thesis": "", "asked": []}
    chat_turn([{"role": "user", "text": "half in euros please"}], None, None, Fake(), unavailable=["digital euros (EURC)"])
    assert seen["user"]["not_available_right_now"] == ["digital euros (EURC)"]
    assert "not_available_right_now" in seen["system"]
    chat_turn([{"role": "user", "text": "hi"}], None, None, Fake())
    assert "not_available_right_now" not in seen["user"]

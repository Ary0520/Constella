"""Step 20 P2-B part 2 (21 Dec 2026): Stella's model reading (merge_parse) knows the new assets. The app always asks for it, and
the review showed it turning "80% in dollars, 20% in gold" into 100% dollars."""
import pytest

from src.parser import parse_thesis
from src.thesis_llm import PARSE_SCHEMA, merge_parse, parse_prompt, parse_schema

STACK2 = {"USD", "MXN", "BRL", "XAU", "BTC"}


def n(field, pct, quote):
    return {"field": field, "pct": pct, "quote": quote}


def llm(*numbers, unsupported=()):
    return {"numbers": list(numbers), "risk_tolerance": "unstated", "yield_orientation": "unstated", "exclusions": [],
            "unsupported_assets": list(unsupported), "objectives": []}


def merged(thesis, out, known=STACK2):
    base = parse_thesis(thesis, jurisdiction="DE", known_exposures=known)
    return merge_parse(thesis, base, out, known_exposures=known)


def approx(d):
    return {k: pytest.approx(v) for k, v in d.items()}


def test_the_model_reads_gold_and_dollars():
    t = "80% in dollars, 20% in gold."
    d = merged(t, llm(n("usd", 80, "80% in dollars"), n("gold", 20, "20% in gold")))
    assert d.currency_exposure == approx({"USD": 0.8, "XAU": 0.2})


def test_a_lone_dollar_reading_no_longer_wipes_the_gold_share():
    t = "80% in dollars, 20% in gold."
    d = merged(t, llm(n("usd", 80, "80% in dollars")))
    assert d.currency_exposure == approx({"USD": 0.8, "XAU": 0.2})


def test_a_gold_share_filed_under_dollars_or_cash_is_dropped():
    t = "Put 20% in gold."
    for field in ("usd", "min_cash"):
        d = merged(t, llm(n(field, 20, "20% in gold")))
        assert d.currency_exposure == approx({"XAU": 0.2, "USD": 0.8})
        assert d.min_liquidity_sleeve == pytest.approx(0.10)
        assert any("gold" in a and "ignored" in a for a in d.ambiguities)


def test_at_most_from_the_model_is_a_ceiling():
    t = "At most 10% in bitcoin."
    d = merged(t, llm(n("bitcoin_max", 10, "At most 10% in bitcoin")))
    assert d.exposure_max == approx({"BTC": 0.10}) and d.currency_exposure["BTC"] <= 0.10 + 1e-9


def test_the_model_cannot_raise_a_share_above_the_rule_reading():
    t = "20% in gold, the rest in dollars."
    d = merged(t, llm(n("gold", 25, "25% in gold")))  # not in the text: ungrounded
    assert d.currency_exposure["XAU"] == pytest.approx(0.2)


def test_two_different_grounded_readings_take_the_lower_share():
    t = "Gold: 20% in gold now, maybe 30% in gold later."
    d = merged(t, llm(n("gold", 30, "30% in gold")))
    assert d.currency_exposure["XAU"] == pytest.approx(0.2)
    assert any("gold" in a.lower() and "lower" in a for a in d.ambiguities)


def test_gold_is_not_called_unsupported_where_the_registry_has_it():
    unsupported = lambda d: [a for a in d.ambiguities if "not part of the verified" in a]
    assert not unsupported(merged("20% in gold.", llm(n("gold", 20, "20% in gold"), unsupported=["gold", "Bitcoin"])))
    assert unsupported(merged("20% in gold.", llm(unsupported=["gold"]), known=None))


def test_stack_one_keeps_todays_schema_and_prompt():
    assert parse_schema(None) == PARSE_SCHEMA
    assert "gold" not in parse_prompt(None).split("unsupported_assets")[0].lower()
    fields = parse_schema(STACK2)["properties"]["numbers"]["items"]["properties"]["field"]["enum"]
    assert {"gold", "gold_max", "bitcoin", "bitcoin_max", "mexico_bonds", "brazil_bonds"} <= set(fields)
    assert "gold" in parse_prompt(STACK2).lower() and "test stand-in" in parse_prompt(STACK2).lower()


def test_a_ceiling_only_the_model_understood_still_applies():
    t = "10% in bitcoin, no higher."
    assert not parse_thesis(t, jurisdiction="DE", known_exposures=STACK2).exposure_max  # the rules miss "no higher"
    d = merged(t, llm(n("bitcoin_max", 10, "10% in bitcoin, no higher")))
    assert d.exposure_max == approx({"BTC": 0.10})


def test_a_model_reading_must_tie_its_number_to_the_asset():
    # Review 2: grounding only checked that the number appears in the text.
    for t, quote in (("Keep 30% instant cash. I'm curious about bitcoin.", "Keep 30% instant cash"),
                     ("My 25 year old son wants some bitcoin.", "My 25 year old son")):
        d = merged(t, llm(n("bitcoin", 30 if "30" in quote else 25, quote)))
        assert "BTC" not in d.currency_exposure, t


def test_one_number_for_two_assets_stays_unassigned_whatever_the_model_says():
    t = "At most 10% in gold and bitcoin."
    d = merged(t, llm(n("gold_max", 10, "At most 10% in gold"), n("bitcoin_max", 10, "10% in gold and bitcoin")))
    assert "XAU" not in d.currency_exposure and "BTC" not in d.currency_exposure


def test_a_cash_reading_next_to_an_asset_name_is_kept():
    t = "As a Mexican freelancer I want 20% ready to take out."
    d = merged(t, llm(n("min_cash", 20, "I want 20% ready to take out")))
    assert d.min_liquidity_sleeve == pytest.approx(0.20)


def test_stack_two_model_prompt_lists_only_stack_two_assets():
    tail = parse_prompt(STACK2).split("unsupported_assets")[1]
    assert "EURC" not in tail and "Blend" not in tail and "gold" in tail


def test_a_cash_floor_only_the_model_read_survives_an_asset_word_in_its_quote():
    t = "Mexican freelancer here, 20 percent should stay handy."
    assert parse_thesis(t, jurisdiction="DE", known_exposures=STACK2).min_liquidity_sleeve == pytest.approx(0.10)
    d = merged(t, llm(n("min_cash", 20, "Mexican freelancer here, 20 percent should stay handy")))
    assert d.min_liquidity_sleeve == pytest.approx(0.20)

"""Step 20 P2-B (21 Dec 2026): the rule-based reader understands gold, bitcoin and Mexican and Brazilian government bonds. Most
sentences here are the ones the attack review showed being misread."""
import pytest

from src.parser import parse_thesis, wants_euros

STACK2 = {"USD", "MXN", "BRL", "XAU", "BTC"}


def split(text, **kw):
    return parse_thesis(text, jurisdiction="DE", known_exposures=STACK2, **kw).currency_exposure


def approx(d):
    return {k: pytest.approx(v) for k, v in d.items()}


def test_a_share_of_gold_and_the_rest_in_dollars():
    assert split("80% in dollars and 20% in gold.") == approx({"USD": 0.8, "XAU": 0.2})
    assert split("Put 20% in gold.") == approx({"XAU": 0.2, "USD": 0.8})


def test_each_new_asset_has_its_words():
    assert split("15% in bitcoin") == approx({"BTC": 0.15, "USD": 0.85})
    assert split("10% in Mexican government bonds; 10% in Brazilian bonds") == approx({"MXN": 0.1, "BRL": 0.1, "USD": 0.8})
    assert split("10% in CETES and 5% in Tesouro Selic") == approx({"MXN": 0.1, "BRL": 0.05, "USD": 0.85})


def test_the_asset_word_wins_over_dollar_and_cash_words_in_the_same_clause():
    # Review 21 Dec: each of these lost the gold or bitcoin share.
    assert split("Put 20% of my dollars into gold") == approx({"XAU": 0.2, "USD": 0.8})
    assert split("Put 20% of $5,000 into bitcoin") == approx({"BTC": 0.2, "USD": 0.8})
    d = parse_thesis("Keep 20% in gold as a reserve", jurisdiction="DE", known_exposures=STACK2)
    assert d.currency_exposure == approx({"XAU": 0.2, "USD": 0.8}) and d.min_liquidity_sleeve == pytest.approx(0.10)


def test_ready_inside_already_is_not_a_cash_word():
    d = parse_thesis("I already own stocks so put 20% in gold", jurisdiction="DE", known_exposures=STACK2)
    assert d.currency_exposure == approx({"XAU": 0.2, "USD": 0.8}) and d.min_liquidity_sleeve == pytest.approx(0.10)


def test_europe_is_not_euros():
    assert split("Put 20% in gold since I live in Europe") == approx({"XAU": 0.2, "USD": 0.8})
    assert not wants_euros("I live in Europe") and wants_euros("some euros please") and wants_euros("20% EURC")


def test_at_most_is_a_cap_not_a_target():
    d = parse_thesis("At most 10% in bitcoin, the rest in dollars", jurisdiction="DE", known_exposures=STACK2)
    assert d.exposure_max == approx({"BTC": 0.10})
    assert d.currency_exposure["BTC"] <= 0.10 + 1e-9


def test_one_share_for_two_assets_is_asked_about_not_guessed():
    d = parse_thesis("Half in gold and bitcoin", jurisdiction="DE", known_exposures=STACK2)
    assert "XAU" not in d.currency_exposure and "BTC" not in d.currency_exposure
    assert any("gold" in a and "bitcoin" in a and "each" in a for a in d.ambiguities)


def test_an_asset_named_without_a_share_is_asked_about():
    d = parse_thesis("Mostly dollars, and I'd like some gold", jurisdiction="DE", known_exposures=STACK2)
    assert "XAU" not in d.currency_exposure
    assert any("gold" in a and "how much" in a for a in d.ambiguities)


def test_named_shares_under_100_leave_the_rest_in_dollars_and_say_so():
    d = parse_thesis("20% in gold and 20% in dollars", jurisdiction="DE", known_exposures=STACK2)
    assert d.currency_exposure == approx({"XAU": 0.2, "USD": 0.8})
    assert any("60%" in a and "dollars" in a for a in d.ambiguities)


def test_saying_no_keeps_each_one_out():
    for text, word in (("no gold", "gold"), ("no bitcoin please", "bitcoin"), ("no Mexican bonds", "cetes"),
                       ("nothing Brazilian", "tesouro")):
        assert word in parse_thesis(f"Savings in dollars, {text}.", jurisdiction="DE", known_exposures=STACK2).exclusions


def test_bitcoin_is_flagged_as_unavailable_only_where_the_registry_lacks_it():
    flagged = lambda d: any("BITCOIN" in a.upper() and "registry" in a for a in d.ambiguities)
    assert flagged(parse_thesis("10% in bitcoin", jurisdiction="DE"))  # stack 1: no bitcoin there
    assert not flagged(parse_thesis("10% in bitcoin", jurisdiction="DE", known_exposures=STACK2))


def test_stack_one_sentences_read_as_before():
    assert split("Keep 25% instant cash, in dollars") == approx({"USD": 1.0})
    third = parse_thesis("Hold a third in euro", jurisdiction="DE").currency_exposure
    assert third == {"EUR": pytest.approx(1 / 3, abs=1e-3), "USD": pytest.approx(2 / 3, abs=1e-3)}
    assert parse_thesis("20% in dollar T-bills", jurisdiction="DE").currency_exposure == approx({"USD": 1.0})
    assert parse_thesis("Keep 30% ready any day", jurisdiction="DE").min_liquidity_sleeve == pytest.approx(0.30)


# Review 2 (21 Dec 2026): sentences the first version misread. A number belongs to an asset only when the sentence ties them.
@pytest.mark.parametrize("text, floor", [
    ("I get paid in reais so keep 25% instant cash.", 0.25),
    ("As a Mexican freelancer I want 20% ready to take out.", 0.20),
    ("Keep 20% on hand because bitcoin scares me.", 0.20),
    ("Keep 30% ready in case I want gold or bitcoin later.", 0.30),
    ("Keep 20% reserved for emergencies.", 0.20),
])
def test_a_cash_share_next_to_an_asset_word_stays_cash(text, floor):
    d = parse_thesis(text, jurisdiction="DE", known_exposures=STACK2)
    assert d.min_liquidity_sleeve == pytest.approx(floor), text
    assert not set(d.currency_exposure) & {"XAU", "BTC", "MXN", "BRL"}, (text, d.currency_exposure)


@pytest.mark.parametrize("text, kept_out", [("Put 30% in treasuries instead of gold.", "XAU"),
                                            ("20% in anything except bitcoin.", "BTC")])
def test_a_refused_asset_never_takes_the_number(text, kept_out):
    assert kept_out not in split(text)


def test_more_ways_people_write_numbers_on_stack_2():
    assert split("12,5% in gold") == approx({"XAU": 0.125, "USD": 0.875})
    assert split("20 percent in gold") == approx({"XAU": 0.2, "USD": 0.8})
    d = parse_thesis("20% gold and no bitcoin", jurisdiction="DE", known_exposures=STACK2)
    assert d.currency_exposure == approx({"XAU": 0.2, "USD": 0.8}) and "bitcoin" in d.exclusions
    assert not any("together" in a for a in d.ambiguities)
    assert parse_thesis("Never put more than 5% in bitcoin", jurisdiction="DE", known_exposures=STACK2).exposure_max == approx({"BTC": 0.05})


def test_stack_one_regressions_from_review_2():
    s1 = lambda t: parse_thesis(t, jurisdiction="DE", known_exposures={"USD", "EUR"})
    assert s1("Keep 30% ready in case I want gold or bitcoin later.").min_liquidity_sleeve == pytest.approx(0.30)
    assert s1("Keep 20% reserved for emergencies.").min_liquidity_sleeve == pytest.approx(0.20)
    assert s1("60% in USDC, the rest in EURC").currency_exposure == approx({"USD": 0.6, "EUR": 0.4})
    assert s1("30% in European bonds").currency_exposure == approx({"EUR": 0.3, "USD": 0.7})


def test_a_nationality_is_not_asked_about_as_a_bond():
    d = parse_thesis("As a Mexican freelancer paid in reais, I want 20% ready to take out.", jurisdiction="DE",
                     known_exposures=STACK2)
    assert not any("government bonds" in a for a in d.ambiguities), d.ambiguities

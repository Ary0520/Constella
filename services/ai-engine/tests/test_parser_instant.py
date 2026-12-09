"""Plain phrasings of the instant-cash floor (live 2 Dec: '25% instant' was read as the 10% default)."""
import pytest

from src.parser import parse_thesis


@pytest.mark.parametrize("text", [
    "An emergency cushion of 4 to 5 months, in dollars. 25% instant. Yes, lend a small part.",
    "Keep 25% available instantly, in dollars.",
    "Savings in dollars; 25% I can take out right away.",
    "In dollars, with 25% accessible any time.",
])
def test_everyday_words_set_the_instant_floor(text):
    assert parse_thesis(text, jurisdiction="IN").min_liquidity_sleeve == pytest.approx(0.25)


def test_a_non_floor_percent_is_not_mistaken_for_it():
    d = parse_thesis("Keep 18 months of runway safe, 20% in euro, at least 10% instant cash; lend a little.", jurisdiction="IN")
    assert d.min_liquidity_sleeve == pytest.approx(0.10)


# 6 Dec 2026: the launch film's own sentence ("Keep a quarter ready. Let the rest earn.") was read as the 10% default,
# and "earn"/"Treasuries" did not count as wanting yield.
@pytest.mark.parametrize("text,floor", [
    ("Keep a quarter ready. Let the rest earn.", 0.25),
    ("Keep 30% ready any day, the rest in US Treasuries", 0.30),
    ("Half on hand, the rest earning", 0.50),
])
def test_ready_and_on_hand_set_the_instant_floor(text, floor):
    assert abs(parse_thesis(text).min_liquidity_sleeve - floor) < 1e-9


@pytest.mark.parametrize("text", ["Keep a quarter ready. Let the rest earn.", "Put my USDC to work in US Treasuries",
                                  "I want some yield on my dollars", "Earn interest, keep 20% instant"])
def test_earning_words_ask_for_yield(text):
    assert parse_thesis(text).target_yield_orientation in ("secondary", "maximize")


def test_plain_cash_wish_still_wants_no_yield():
    assert parse_thesis("A reserve I may need any time, in dollars, at least 50% instant cash; no lending.").target_yield_orientation == "none"

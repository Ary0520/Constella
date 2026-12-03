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

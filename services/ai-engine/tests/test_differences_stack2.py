"""Step 20 P2-B part 3 (21 Dec 2026): the differences list knows gold, bitcoin and foreign bonds. The review found "30% bitcoin"
built as 25% with nothing said, and "Mexican government bonds" counted as US Treasuries."""
from src.api import Engine
from src.differences import asked_from_text, clean_asked
from tests.test_stack2_assets import stack2_registry


def test_each_new_asset_is_read_from_the_text():
    assert asked_from_text("30% in bitcoin") == {"bitcoin": 30.0}
    assert asked_from_text("20% in gold") == {"gold": 20.0}
    assert asked_from_text("10% in Brazilian bonds") == {"brazil_bonds": 10.0}


def test_mexican_government_bonds_are_not_us_treasuries():
    assert asked_from_text("10% in Mexican government bonds") == {"mexico_bonds": 10.0}
    assert asked_from_text("20% in US government bonds") == {"treasuries": 20.0}


def test_the_model_may_report_the_new_fields():
    assert clean_asked([{"field": "bitcoin", "pct": 30}, {"field": "gold", "pct": 15}, {"field": "shares", "pct": 5}]) == \
        {"bitcoin": 30.0, "gold": 15.0}


def build(text):
    status, out = Engine(stack2_registry, stack=2).thesis({"text": text, "jurisdiction": "DE", "investor_class": "retail"})
    assert status == 200, out
    return out


def test_an_asset_built_below_what_was_asked_is_said_with_the_reason():
    # Bitcoin has its own 15% limit (P2-G, tested in test_stack2_assets); gold shows the general 25% per-asset limit.
    d = {x["what"]: x for x in build("30% in gold, the rest in dollars.")["differences"]}
    assert "gold" in d and d["gold"]["got"] == "25%"
    assert "25%" in d["gold"]["why"]


def test_an_asset_built_as_asked_is_not_listed():
    assert not any(x["what"] == "gold" for x in build("20% in gold, the rest in dollars.")["differences"])

"""Step 20 (21 Dec 2026): every relayed feed has its own sane range and largest jump (the gates were built for USTRY alone),
and Mexican and Brazilian bonds are read in dollars from Etherfuse's token-cost endpoint, whose five exchange-rate sources
must agree."""
import json
from decimal import Decimal
from pathlib import Path

import pytest

from constella_feeder import etherfuse, main
from constella_feeder.pricing import PROFILES, GateRejected, OnChain, Update, decide, in_usdc, profile_for, ustry_in_usdc
from constella_feeder.redstone import redstone_cross_usdc

FIX = Path(__file__).parent / "fixtures"


def body(symbol: str) -> bytes:
    return (FIX / f"etherfuse_cost_{symbol}.json").read_bytes()


def edited(symbol: str, change) -> bytes:
    doc = json.loads(body(symbol))
    change(doc)
    return json.dumps(doc).encode()


def test_bond_prices_are_read_in_dollars_and_dated_by_their_oldest_source():
    p = etherfuse.parse_token_cost(body("CETES"), "CETES")
    assert (p.symbol, p.currency, p.price) == ("CETES", "USD", Decimal("0.059676"))
    assert p.as_of_unix == 1797842867
    t = etherfuse.parse_token_cost(body("TESOURO"), "TESOURO")
    assert t.currency == "USD" and Decimal("0.2") < t.price < Decimal("0.3")


def test_a_bond_price_needs_three_agreeing_exchange_rate_sources():
    def one_off(doc):
        k = next(iter(doc["sources"]))
        doc["sources"][k]["token_cost_in_usd"] = "0.061000"  # 2.2% away from the others
    with pytest.raises(etherfuse.EtherfuseError, match="disagree"):
        etherfuse.parse_token_cost(edited("CETES", one_off), "CETES")

    def two_left(doc):
        for k in list(doc["sources"])[2:]:
            del doc["sources"][k]
    with pytest.raises(etherfuse.EtherfuseError, match="sources"):
        etherfuse.parse_token_cost(edited("CETES", two_left), "CETES")

    def headline_off(doc):
        doc["token_cost_in_usd"] = "0.070000"
    with pytest.raises(etherfuse.EtherfuseError, match="disagree"):
        etherfuse.parse_token_cost(edited("CETES", headline_off), "CETES")


def test_the_wrong_token_or_a_broken_reply_is_refused():
    with pytest.raises(etherfuse.EtherfuseError):
        etherfuse.parse_token_cost(body("CETES"), "TESOURO")
    with pytest.raises(etherfuse.EtherfuseError):
        etherfuse.parse_token_cost(b"<html>", "CETES")
    with pytest.raises(etherfuse.EtherfuseError):
        etherfuse.parse_token_cost(edited("CETES", lambda d: d.update(token_cost_in_usd="-1")), "CETES")


def test_each_feed_has_its_own_range():
    cetes = etherfuse.parse_token_cost(body("CETES"), "CETES")
    assert in_usdc(cetes, profile_for("CETES")).price == 596760
    with pytest.raises(GateRejected, match="outside"):
        in_usdc(cetes, profile_for("USTRY"))
    gold = etherfuse.BondPrice("GOLD", "USD", Decimal("3680.1"), 1797842867)
    assert in_usdc(gold, profile_for("GOLD")).price == 36_801_000_000
    with pytest.raises(GateRejected, match="outside"):
        in_usdc(gold, profile_for("TESOURO"))
    with pytest.raises(KeyError):
        profile_for("DOGE")  # an unknown feed has no profile: refused, never a default


def test_the_treasury_gates_are_unchanged():
    p = profile_for("USTRY")
    assert (p.low, p.high, p.max_jump_bps) == (Decimal("0.90"), Decimal("1.50"), 50)
    assert ustry_in_usdc(etherfuse.BondPrice("USTRY", "USD", Decimal("1.084281"), 1)).price == 10842810


def test_jumps_are_judged_per_feed():
    now = 1797842900
    before = OnChain(price=600_000, timestamp=now - 600)
    assert decide(Update(price=618_000, timestamp=now - 60), before, now, profile_for("CETES").max_jump_bps) == "submit"  # 3.0%
    with pytest.raises(GateRejected, match="jump"):
        decide(Update(price=621_600, timestamp=now - 60), before, now, profile_for("CETES").max_jump_bps)          # 3.6%
    with pytest.raises(GateRejected, match="jump"):
        decide(Update(price=603_600, timestamp=now - 60), before, now, profile_for("USTRY").max_jump_bps)          # 0.6%


def test_a_relayed_gold_price_uses_the_gold_profile():
    leg = lambda price: {"price": price, "package_timestamp": 1797842867000}
    u = redstone_cross_usdc(leg(368_010_000_000), leg(100_000_000), profile_for("GOLD"))
    assert u.price == 36_801_000_000
    with pytest.raises(GateRejected):
        redstone_cross_usdc(leg(368_010_000_000), leg(100_000_000))  # without a profile: the USTRY range, as before


def test_the_feeder_runs_the_new_kind_end_to_end_from_a_saved_reply():
    env = {"FEEDER_KIND": "etherfuse_cost", "ETHERFUSE_SYMBOL": "TESOURO",
           "ETHERFUSE_COST_URL": (FIX / "etherfuse_cost_TESOURO.json").as_uri()}
    update, what, jump = main.derive(env)
    assert jump == profile_for("TESOURO").max_jump_bps and "TESOURO" in what
    assert 2_000_000 < update.price < 3_000_000
    env["FEEDER_KIND"], env["REDSTONE_FEED"] = "redstone_mainnet", "XAUm_FUNDAMENTAL"
    assert main.profile_name(env) == "GOLD"


def test_every_profile_is_sane():
    for name, p in PROFILES.items():
        assert Decimal(0) < p.low < p.high, name
        assert 0 < p.max_jump_bps <= 1000, name


def test_a_stale_exchange_rate_source_is_ignored_not_counted():
    """Attack review, 21 Dec: one source a year old used to date the price a year back, so every later run was refused."""
    def one_old(doc):
        k = next(iter(doc["sources"]))
        doc["sources"][k]["updated_at"] -= 365 * 86400
    p = etherfuse.parse_token_cost(edited("CETES", one_old), "CETES")
    fresh = sorted(v["updated_at"] for v in json.loads(body("CETES"))["sources"].values())[1:]
    assert p.as_of_unix >= min(fresh) and p.as_of_unix > 1797842867 - 3600

    def three_old(doc):
        for k in list(doc["sources"])[:3]:
            doc["sources"][k]["updated_at"] -= 2 * 3600
    with pytest.raises(etherfuse.EtherfuseError, match="sources"):
        etherfuse.parse_token_cost(edited("CETES", three_old), "CETES")


def test_a_broken_number_is_a_refusal_not_a_crash():
    def nan(doc):
        k = next(iter(doc["sources"]))
        doc["sources"][k]["token_cost_in_usd"] = "NaN"
    with pytest.raises(etherfuse.EtherfuseError):
        etherfuse.parse_token_cost(edited("CETES", nan), "CETES")
    with pytest.raises(etherfuse.EtherfuseError):
        etherfuse.parse_token_cost(edited("CETES", lambda d: d.update(token_cost_in_usd="NaN")), "CETES")


def test_a_relayed_bitcoin_price_uses_the_bitcoin_profile():
    leg = lambda price: {"price": price, "package_timestamp": 1797842867000}
    assert redstone_cross_usdc(leg(4_925_541_090_000), leg(99_970_000), profile_for("BTC")).price == 492_701_919_575
    with pytest.raises(GateRejected):
        redstone_cross_usdc(leg(4_925_541_090_000), leg(99_970_000), profile_for("GOLD"))
    now = 1797842900
    with pytest.raises(GateRejected, match="jump"):
        decide(Update(price=5_600_000, timestamp=now - 60), OnChain(price=5_000_000, timestamp=now - 600), now, profile_for("BTC").max_jump_bps)

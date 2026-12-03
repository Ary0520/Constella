"""Etherfuse stablebond price (step 16): the fixture is a real response from
https://api.etherfuse.com/lookup/stablebonds, saved 3 Dec 2026 14:30 UTC.
The price is the bond's published value (never exchange trades: YieldBlox, Feb 2026)."""
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from constella_feeder.etherfuse import EtherfuseError, parse_bond_price
from constella_feeder.pricing import GateRejected, OnChain, Update, decide, ustry_in_usdc, USTRY_MAX_JUMP_BPS

FIXTURE = Path(__file__).parent / "fixtures" / "etherfuse_stablebonds_20261203.json"


def test_reads_ustry_and_its_time_from_the_real_response():
    p = parse_bond_price(FIXTURE.read_bytes(), "USTRY")
    assert p.symbol == "USTRY" and p.currency == "USD"
    assert p.price == Decimal("1.082420")
    assert p.as_of_unix == int(datetime(2026, 12, 3, 14, 30, 38, tzinfo=timezone.utc).timestamp())


def test_a_bond_that_is_not_in_dollars_is_refused_for_a_usdc_price():
    with pytest.raises(EtherfuseError):
        parse_bond_price(FIXTURE.read_bytes(), "CETES", expect_currency="USD")


@pytest.mark.parametrize("body", [
    b"not json", b"{}", b'{"calculatedAt": "2026-12-03T14:30:38Z", "stablebonds": []}',
    json.dumps({"calculatedAt": "2026-12-03T14:30:38Z", "stablebonds": [{"symbol": "USTRY", "bondCurrency": "USD", "tokenPriceDecimal": "-1"}]}).encode(),
    json.dumps({"calculatedAt": "2026-12-03T14:30:38Z", "stablebonds": [{"symbol": "USTRY", "bondCurrency": "USD", "tokenPriceDecimal": "abc"}]}).encode(),
    json.dumps({"calculatedAt": "garbage", "stablebonds": [{"symbol": "USTRY", "bondCurrency": "USD", "tokenPriceDecimal": "1.08"}]}).encode(),
])
def test_malformed_or_missing_data_is_refused(body):
    with pytest.raises(EtherfuseError):
        parse_bond_price(body, "USTRY")


def test_converts_to_oracle_units_rounding_down():
    p = parse_bond_price(FIXTURE.read_bytes(), "USTRY")
    u = ustry_in_usdc(p)
    assert u == Update(price=10_824_200, timestamp=p.as_of_unix)


@pytest.mark.parametrize("bad", ["0.89", "1.51"])
def test_a_price_outside_the_sanity_band_is_never_published(bad):
    p = parse_bond_price(json.dumps({"calculatedAt": "2026-12-03T14:30:38Z", "stablebonds": [
        {"symbol": "USTRY", "bondCurrency": "USD", "tokenPriceDecimal": bad}]}).encode(), "USTRY")
    with pytest.raises(GateRejected):
        ustry_in_usdc(p)


def test_a_bond_jump_over_half_a_percent_needs_a_human():
    """A Treasury token's value moves ~0.01% a day; 50 bps is already extreme."""
    assert USTRY_MAX_JUMP_BPS == 50
    cur = OnChain(price=10_824_200, timestamp=100)
    assert decide(Update(price=10_878_000, timestamp=200), cur, 300, max_jump_bps=USTRY_MAX_JUMP_BPS) == "submit"  # +0.49%
    with pytest.raises(GateRejected):
        decide(Update(price=10_880_000, timestamp=200), cur, 300, max_jump_bps=USTRY_MAX_JUMP_BPS)  # +0.51%


def test_the_euro_feeder_keeps_its_own_limit():
    cur = OnChain(price=11_000_000, timestamp=100)
    assert decide(Update(price=11_300_000, timestamp=200), cur, 300) == "submit"  # +2.7% is fine for EUR/USD

"""Etherfuse stablebond prices from the public Lookup API (no key).

The value is the bond's published price (`tokenPriceDecimal`, the token's value
in its bond currency, cached ~5 min by Etherfuse), NOT an exchange price: thin
DEX markets are what made the Feb 2026 YieldBlox exploit possible.
Docs: https://docs.etherfuse.com/price-feeds (GET /lookup/stablebonds).
"""
from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

LOOKUP_URL = "https://api.etherfuse.com/lookup/stablebonds"
# Step 20: the token's value already in US dollars, with the exchange-rate sources behind it (CETES, TESOURO, USTRY).
COST_URL = "https://api.etherfuse.com/lookup/tokens/cost/{symbol}"
MIN_FX_SOURCES = 3
MAX_FX_SPREAD = Decimal("0.005")  # every source and the headline within 0.5% of the sources' median
MAX_FX_LAG_S = 3600  # a source more than an hour behind the newest one is stale (bond feeders run every 30 minutes)


class EtherfuseError(ValueError):
    pass


@dataclass(frozen=True)
class BondPrice:
    symbol: str
    currency: str
    price: Decimal
    as_of_unix: int


def parse_bond_price(body: bytes, symbol: str, expect_currency: str | None = "USD") -> BondPrice:
    try:
        doc = json.loads(body)
        bonds = doc["stablebonds"]
        at = doc["calculatedAt"]
    except (ValueError, KeyError, TypeError) as e:
        raise EtherfuseError(f"unexpected Lookup API response ({type(e).__name__})") from None
    match = [b for b in bonds if isinstance(b, dict) and b.get("symbol") == symbol]
    if len(match) != 1:
        raise EtherfuseError(f"{symbol} not found exactly once in the Lookup API response")
    b = match[0]
    currency = str(b.get("bondCurrency", ""))
    if expect_currency and currency != expect_currency:
        raise EtherfuseError(f"{symbol} is priced in {currency}, expected {expect_currency}")
    try:
        price = Decimal(str(b["tokenPriceDecimal"]))
    except (KeyError, InvalidOperation):
        raise EtherfuseError(f"{symbol} has no readable price") from None
    if not price.is_finite() or price <= 0:
        raise EtherfuseError(f"{symbol} price {price} is not positive")
    try:
        # e.g. 2026-12-03T14:30:38.611346638+00:00 (nanoseconds: trim to micro)
        head, _, tz = str(at).partition("+")
        if "." in head:
            base, frac = head.split(".", 1)
            head = f"{base}.{frac[:6]}"
        stamp = datetime.fromisoformat(head.rstrip("Z") + "+" + (tz or "00:00"))
    except ValueError:
        raise EtherfuseError(f"unreadable calculatedAt {at!r}") from None
    return BondPrice(symbol=symbol, currency=currency, price=price, as_of_unix=int(stamp.timestamp()))


def fetch(url: str = LOOKUP_URL, timeout: float = 20.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "constella-feeder", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def parse_token_cost(body: bytes, symbol: str) -> BondPrice:
    """Step 20: `/lookup/tokens/cost/{symbol}`: the dollar value, accepted only when at least MIN_FX_SOURCES exchange-rate
    sources agree within MAX_FX_SPREAD; dated by the oldest source (the cautious choice)."""
    try:
        doc = json.loads(body)
        got = str(doc["token_symbol"])
        headline = Decimal(str(doc["token_cost_in_usd"]))
        sources = [(Decimal(str(v["token_cost_in_usd"])), int(v["updated_at"])) for v in doc["sources"].values()]
    except (ValueError, KeyError, TypeError, AttributeError, InvalidOperation) as e:
        raise EtherfuseError(f"unexpected token-cost response ({type(e).__name__})") from None
    if got != symbol:
        raise EtherfuseError(f"asked for {symbol}, got {got}")
    if not headline.is_finite() or not all(p.is_finite() for p, _ in sources):
        raise EtherfuseError(f"{symbol}: a price is not a number")
    # Attack review, 21 Dec: a source that stopped updating is ignored, never counted (it would date the price back and
    # every later run would be refused as older than the price on chain).
    if sources:
        newest = max(t for _, t in sources)
        sources = [(p, t) for p, t in sources if newest - t <= MAX_FX_LAG_S]
    if len(sources) < MIN_FX_SOURCES:
        raise EtherfuseError(f"{symbol}: {len(sources)} fresh exchange-rate sources, need {MIN_FX_SOURCES}")
    prices = sorted(p for p, _ in sources)
    if headline <= 0 or prices[0] <= 0:
        raise EtherfuseError(f"{symbol} price is not positive")
    median = prices[len(prices) // 2]
    if any(abs(p - median) > median * MAX_FX_SPREAD for p in prices + [headline]):
        raise EtherfuseError(f"{symbol}: exchange-rate sources disagree ({prices[0]} to {prices[-1]}, headline {headline})")
    return BondPrice(symbol=symbol, currency="USD", price=headline, as_of_unix=min(t for _, t in sources))

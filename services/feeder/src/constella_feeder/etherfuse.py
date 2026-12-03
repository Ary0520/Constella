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

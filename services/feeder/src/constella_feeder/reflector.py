"""Reflector FX price read from Reflector's TESTNET contract and relayed by a feeder key (step 20, 21 Dec 2026).

Used for test gold's second price: our oracle reads Reflector directly only through a USDC key in the same feed, and Reflector
FX quotes in USD with no USDC key. USD is taken 1:1 as USDC (Circle redeems USDC 1:1 for USD), as for the Etherfuse relay.
The value is Reflector's own (SEP-40 `lastprice`, `decimals()` digits), dated by Reflector's timestamp, rounded DOWN."""
from __future__ import annotations

from decimal import ROUND_DOWN, Decimal

from .pricing import ORACLE_DECIMALS, GateRejected, Profile, Update

REFLECTOR_FX_TESTNET = "CCSSOHTBL3LEWUCBBEB5NJFC2OKFRC74OWEIJIZLRJBGAAU4VMU5NV4W"   # XAU, MXN, BRL keys (read 21 Dec 2026)


def reflector_usd(data: dict | None, decimals: int, profile: Profile) -> Update:
    if not data:
        raise GateRejected("Reflector has no price for this asset")
    raw, ts = int(data.get("price", 0)), int(data.get("timestamp", 0))
    if raw <= 0 or ts <= 0:
        raise GateRejected("Reflector price is not positive")
    value = Decimal(raw) / (Decimal(10) ** decimals)
    if not (profile.low <= value <= profile.high):
        raise GateRejected(f"Reflector price {value} outside sanity band [{profile.low}, {profile.high}]")
    units = (Decimal(raw) * (Decimal(10) ** ORACLE_DECIMALS) / (Decimal(10) ** decimals)).to_integral_value(rounding=ROUND_DOWN)
    return Update(price=int(units), timestamp=ts)

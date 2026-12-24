"""EURC price in USDC from the ECB rate, and the safety gates applied before
anything is pushed on-chain.

Methodology (a *fundamental* price, independent of market feeds): Circle
redeems EURC 1:1 for EUR and USDC 1:1 for USD (circle.com/eurc, /usdc), so the
par value of 1 EURC in USDC equals USD per EUR. A depeg of either coin makes
market sources diverge from this value, which the oracle's cross-source
deviation breaker then turns into a halt.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

from .ecb import EcbRate
from .etherfuse import BondPrice

ORACLE_DECIMALS = 7

# EUR/USD has traded between ~0.82 (2000) and ~1.60 (2008) since 1999.
# Anything outside a wider band is a data error, never a price to publish.
SANE_MIN = Decimal("0.70")
SANE_MAX = Decimal("1.80")
# Largest accepted move versus the price already on-chain. EUR/USD daily moves
# above 2-3% are exceptional; a bigger jump needs a human look, so the feeder
# refuses and the source goes stale (fail closed) instead of pushing it.
MAX_JUMP_BPS = 500


class GateRejected(Exception):
    """A safety gate refused the update; nothing must be submitted."""


@dataclass(frozen=True)
class Update:
    price: int        # oracle units (7 decimals)
    timestamp: int    # unix seconds of the data
    liquidity_depth_usd: int = 0  # fundamental source: no market depth


def eurc_in_usdc(rate: EcbRate) -> Update:
    """Convert to oracle units, rounding DOWN (never overstates value)."""
    if not (SANE_MIN <= rate.usd_per_eur <= SANE_MAX):
        raise GateRejected(f"EUR/USD {rate.usd_per_eur} outside sanity band [{SANE_MIN}, {SANE_MAX}]")
    units = (rate.usd_per_eur * (Decimal(10) ** ORACLE_DECIMALS)).to_integral_value(rounding=ROUND_DOWN)
    return Update(price=int(units), timestamp=rate.reference_unix)


@dataclass(frozen=True)
class OnChain:
    price: int
    timestamp: int


# USTRY (Etherfuse US Treasury stablebond, step 16). Its value accrues the bond
# yield slowly (~0.01%/day): it launched near 1.00 in 2025 and reads 1.0824 on
# 3 Dec 2026. Outside [0.90, 1.50] is a data error; a move above 50 bps between
# runs needs a human (the source then goes stale and the sleeve fails closed).
USTRY_SANE_MIN = Decimal("0.90")
USTRY_SANE_MAX = Decimal("1.50")
USTRY_MAX_JUMP_BPS = 50


@dataclass(frozen=True)
class Profile:
    """Step 20: what is sane for one relayed feed, in US dollars: outside [low, high] is a data error; a move above
    max_jump_bps between runs needs a human (the source goes stale and the sleeve fails closed)."""
    low: Decimal
    high: Decimal
    max_jump_bps: int


# Step 20 (21 Dec 2026). USTRY's gates are unchanged. CETES (about $0.0597) and TESOURO (about $0.228) carry their
# currency's moves against the dollar; gold (about $3,650 an ounce) moved at most a few percent a day in 2020-2026.
# Ranges are wide enough for years of moves and narrow enough to catch a wrong unit or a decimal slip.
PROFILES = {
    "USTRY": Profile(USTRY_SANE_MIN, USTRY_SANE_MAX, USTRY_MAX_JUMP_BPS),
    "CETES": Profile(Decimal("0.03"), Decimal("0.12"), 300),
    "TESOURO": Profile(Decimal("0.10"), Decimal("0.50"), 300),
    "GOLD": Profile(Decimal("1000"), Decimal("10000"), 400),
    # Bitcoin (24 Dec 2026, about $49,000) is relayed every 5 minutes; 10% between two runs needs a human.
    "BTC": Profile(Decimal("5000"), Decimal("500000"), 1000),
}


def profile_for(name: str) -> Profile:
    """The profile of a feed; a feed without one is refused (KeyError), never given a default."""
    return PROFILES[name]


def in_usdc(p: BondPrice, profile: Profile) -> Update:
    """A dollar price in oracle units under the feed's profile; USDC redeems 1:1 for USD. Round DOWN."""
    if p.currency != "USD":
        raise GateRejected(f"{p.symbol} is priced in {p.currency}, not USD")
    if not (profile.low <= p.price <= profile.high):
        raise GateRejected(f"{p.symbol} {p.price} outside sanity band [{profile.low}, {profile.high}]")
    units = (p.price * (Decimal(10) ** ORACLE_DECIMALS)).to_integral_value(rounding=ROUND_DOWN)
    return Update(price=int(units), timestamp=p.as_of_unix)


def ustry_in_usdc(p: BondPrice) -> Update:
    """USTRY is priced in USD; USDC redeems 1:1 for USD (as for EURC). Round DOWN."""
    return in_usdc(p, PROFILES["USTRY"])


def decide(update: Update, current: OnChain | None, ledger_now: int, max_jump_bps: int = MAX_JUMP_BPS) -> str:
    """Return "submit" or "skip"; raise GateRejected when unsafe.

    * skip when the same data is already on-chain (idempotent re-runs)
    * reject data older than what is on-chain or dated in the future
    * reject a jump larger than MAX_JUMP_BPS versus the on-chain price
    """
    if update.timestamp > ledger_now:
        raise GateRejected(f"data timestamp {update.timestamp} is after ledger time {ledger_now}")
    if current is not None:
        if update.timestamp == current.timestamp:
            if update.price != current.price:
                raise GateRejected("same data timestamp but a different price than on-chain")
            return "skip"
        if update.timestamp < current.timestamp:
            raise GateRejected("data older than the price already on-chain")
        if current.price > 0:
            jump_bps = abs(update.price - current.price) * 10_000 // current.price
            if jump_bps > max_jump_bps:
                raise GateRejected(f"jump of {jump_bps} bps exceeds {max_jump_bps} bps; needs human review")
    return "submit"

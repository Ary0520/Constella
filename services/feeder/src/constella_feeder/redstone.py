"""RedStone price, read from RedStone's MAINNET adapter (prices there were
verified on chain against RedStone's 3-of-5 signers) and relayed to another
network by a feeder key. Used on testnet, where RedStone has no USTRY feed and a
contract cannot read mainnet. On mainnet the oracle reads the adapter directly
(register_redstone_source); no relay.

Conversion matches the oracle's on-chain RedStone source (O7c): price(asset) /
price(USDC) from the same adapter (both 8 decimals), rounded DOWN, timestamped
with the staler leg."""
from __future__ import annotations

from decimal import ROUND_DOWN, Decimal

from .pricing import ORACLE_DECIMALS, USTRY_SANE_MAX, USTRY_SANE_MIN, GateRejected, Update

MAINNET_ADAPTER = "CA526Y2NQWGWVVQ7RFFPGAZMU66PSYJ3UC2MTVAV4ZU7OM5BOPHDXUSG"


def redstone_cross_usdc(asset: dict | None, usdc: dict | None) -> Update:
    if not asset or not usdc:
        raise GateRejected("RedStone leg missing")
    a, u = int(asset.get("price", 0)), int(usdc.get("price", 0))
    if a <= 0 or u <= 0:
        raise GateRejected("RedStone price is not positive")
    value = (Decimal(a) / Decimal(u))
    if not (USTRY_SANE_MIN <= value <= USTRY_SANE_MAX):
        raise GateRejected(f"RedStone cross price {value} outside sanity band [{USTRY_SANE_MIN}, {USTRY_SANE_MAX}]")
    units = (Decimal(a) * (Decimal(10) ** ORACLE_DECIMALS) / Decimal(u)).to_integral_value(rounding=ROUND_DOWN)
    ts = min(int(asset["package_timestamp"]), int(usdc["package_timestamp"])) // 1000
    return Update(price=int(units), timestamp=ts)

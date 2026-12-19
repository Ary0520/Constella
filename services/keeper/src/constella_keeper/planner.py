"""
Rebalance planner (pure; no network).

Mirrors the vault's own valuation exactly (vault-strategy `sleeve_value`):
the cash sleeve (only ever the vault currency) is worth its units; any other
sleeve is units x oracle `asset_price` / 10^decimals, rounded down. Holdings
are min(booked, real) like `sleeve_holdings`.

Trades go through the vault currency (hub): overweight sleeves are sold for
it, underweight sleeves are bought with it, sells first. Every leg's
minimum output is the ORACLE value of what goes in, less the policy's
maximum slippage - so a pool trading away from the oracle makes the plan
fail here instead of trading at a bad price. The keeper never decides what
is allowed: the policy contract validates the proposal and the vault
re-checks its actual holdings after the trades.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple

ROUTE_SOROSWAP = 1
ROUTE_BLEND = 4
# The vault rejects a holding above its signed cap to the last unit (error 27). Aim this far under it, so a price that
# moves between planning and trading cannot tip it over.
CAP_MARGIN_BPS = 10


class PlanError(RuntimeError):
    pass


@dataclass(frozen=True)
class Sleeve:
    asset_id: str
    address: str
    target_bps: int
    band_bps: int
    held: int                 # min(booked, real) units
    price: Optional[int]      # oracle asset_price (scaled; the vault currency = 1.0); None = unpriced
    is_cash: bool             # the vault currency
    is_blend: bool = False
    decimals: int = 7         # token decimals (a Blend position: its underlying's)


@dataclass
class Trade:
    asset_in: str
    asset_out: str
    amount_in: int
    min_amount_out: int
    route: int


@dataclass
class Plan:
    operations: List[Trade]
    weights_after: List[Tuple[str, int]]
    drift_bps: dict = field(default_factory=dict)


def value(s: Sleeve, scale: int) -> int:
    if s.is_cash:
        return s.held
    if s.held == 0:
        return 0
    if s.price is None or s.price <= 0:
        raise PlanError(f"{s.asset_id} has no valid oracle price")
    return s.held * s.price // scale


def to_bps(values: List[int]) -> List[int]:
    """Largest-remainder rounding to exactly 10000 (0s if empty)."""
    total = sum(values)
    if total <= 0:
        return [0] * len(values)
    raw = [v * 10000 for v in values]
    out = [r // total for r in raw]
    rest = 10000 - sum(out)
    order = sorted(range(len(values)), key=lambda i: -(raw[i] % total))
    for i in order[:rest]:
        out[i] += 1
    return out


def weights(sleeves: List[Sleeve], scale: int) -> List[int]:
    return to_bps([value(s, scale) for s in sleeves])


def needs_rebalance(sleeves: List[Sleeve], scale: int, default_band_bps: int) -> dict:
    """{asset_id: drift_bps} for sleeves outside their band (empty = in band)."""
    if sum(value(s, scale) for s in sleeves) == 0:
        return {}
    out = {}
    for s, w in zip(sleeves, weights(sleeves, scale)):
        band = s.band_bps if s.band_bps > 0 else default_band_bps
        if abs(w - s.target_bps) > band:
            out[s.asset_id] = w - s.target_bps
    return out


Quote = Callable[[str, str, int], int]


def min_out_for(s_in: Sleeve, s_out: Sleeve, amount_in: int, max_slippage_bps: int) -> int:
    """Smallest min_amount_out the policy accepts (policy step 9, exact):
    floor(m * p_out / 10^d_out) * 10000 >= floor(amount_in * p_in / 10^d_in) * (10000 - slip)."""
    for leg_s in (s_in, s_out):
        if leg_s.price is None or leg_s.price <= 0:
            raise PlanError(f"{leg_s.asset_id} has no valid oracle price")
    keep = 10000 - max_slippage_bps
    need = amount_in * s_in.price // 10 ** s_in.decimals * keep  # = required min_value_out * 10000
    min_value_out = -(-need // 10000)
    # m = ceil(min_value_out * 10^d / p) gives m * p / 10^d >= min_value_out
    # exactly, so its floor is >= the integer min_value_out, which is
    # ceil(need / 10000); and m - 1 falls short. Exact, no search needed.
    m = -(-min_value_out * 10 ** s_out.decimals // s_out.price)
    if (m * s_out.price // 10 ** s_out.decimals) * 10000 < need:  # unreachable (proof above)
        raise PlanError("internal rounding error")
    return m


def plan(sleeves: List[Sleeve], scale: int, default_band_bps: int, max_slippage_bps: int,
         quote: Quote, min_trade_value: int = 1, cap_bps: Optional[int] = None) -> Optional[Plan]:
    """A proposal that brings every sleeve to its target, or None when all
    sleeves are within their bands. `quote(asset_in, asset_out, amount_in)`
    returns the AMM's expected output (Soroswap legs only). `cap_bps` is the
    signed limit on any one non-cash holding: the plan never aims above it, and
    buys less when the pool pays more than the oracle value."""
    drift = needs_rebalance(sleeves, scale, default_band_bps)
    if not drift:
        return None
    cash = [s for s in sleeves if s.is_cash]
    if len(cash) != 1:
        raise PlanError("exactly one cash (vault currency) sleeve is required")
    hub = cash[0]
    if not 0 <= max_slippage_bps < 10000:
        raise PlanError("invalid slippage limit")
    total = sum(value(s, scale) for s in sleeves)

    def leg(s_in: Sleeve, s_out: Sleeve, amount_in: int, blend: bool) -> Trade:
        min_out = min_out_for(s_in, s_out, amount_in, max_slippage_bps)
        if min_out <= 0:
            raise PlanError(f"{s_in.asset_id}->{s_out.asset_id}: trade too small")
        if not blend:
            q = quote(s_in.address, s_out.address, amount_in)
            if q < min_out:
                raise PlanError(f"{s_in.asset_id}->{s_out.asset_id}: pool quote {q} is below the oracle minimum {min_out}; "
                                "not trading against an off-oracle pool")
        return Trade(s_in.address, s_out.address, amount_in, min_out, ROUTE_BLEND if blend else ROUTE_SOROSWAP)

    # Flow netting (step 6; EXECUTION.md Steps 1-2, RISKS R04): trade only the
    # residual. Deposits/withdrawals land in cash; sleeves more than HALF their
    # band from target go back to target (cash absorbs it); leftover excess cash
    # buys the most underweight sleeves, a leftover shortfall sells the most
    # overweight ones. Sleeves within half their band are left alone: slippage
    # (<= max_slippage_bps of the traded value) cannot push them out of band.
    band_of = lambda s: s.band_bps if s.band_bps > 0 else default_band_bps
    goal = {s.asset_id: total * s.target_bps // 10000 for s in sleeves}
    want = {s.asset_id: value(s, scale) for s in sleeves}
    beyond_half = lambda s, v: abs(v * 10000 - total * s.target_bps) * 2 > band_of(s) * total
    others = [s for s in sleeves if not s.is_cash]
    ceiling = total if cap_bps is None else total * max(cap_bps - CAP_MARGIN_BPS, 0) // 10000
    for s in others:
        goal[s.asset_id] = min(goal[s.asset_id], ceiling)
    over_cap = lambda s: cap_bps is not None and want[s.asset_id] * 10000 > total * cap_bps
    for s in others:
        if beyond_half(s, want[s.asset_id]) or over_cap(s):
            want[s.asset_id] = goal[s.asset_id]
    cash_after = total - sum(want[s.asset_id] for s in others)
    if beyond_half(hub, cash_after):
        gap = cash_after - goal[hub.asset_id]
        if gap > 0:   # deposits: fill the most underweight first
            order = sorted((s for s in others if want[s.asset_id] < goal[s.asset_id]),
                           key=lambda s: want[s.asset_id] - goal[s.asset_id])
            for s in order:
                step = min(gap, goal[s.asset_id] - want[s.asset_id])
                want[s.asset_id] += step
                gap -= step
        else:         # withdrawals: drain the most overweight first
            short = -gap
            order = sorted((s for s in others if want[s.asset_id] > goal[s.asset_id]),
                           key=lambda s: goal[s.asset_id] - want[s.asset_id])
            for s in order:
                step = min(short, want[s.asset_id] - goal[s.asset_id])
                want[s.asset_id] -= step
                short -= step

    sells: List[Trade] = []
    buys: List[Tuple[Sleeve, int]] = []
    after = {s.asset_id: value(s, scale) for s in sleeves}
    cash_in = 0
    for s in sleeves:
        if s.is_cash:
            continue
        delta = want[s.asset_id] - value(s, scale)
        if abs(delta) < min_trade_value:
            continue
        if delta < 0:
            units = min((-delta) * scale // s.price, s.held)
            if units <= 0:
                continue
            out_value = units * s.price // scale
            t = leg(s, hub, units, s.is_blend)
            sells.append(t)
            cash_in += t.min_amount_out
            after[s.asset_id] -= out_value
            after[hub.asset_id] += out_value
        else:
            buys.append((s, delta))

    # Buys are paid from the cash the vault will surely have (sells at their
    # minimum), scaled down pro rata if short.
    available = hub.held + cash_in
    wanted = sum(d for _, d in buys)
    ratio_num, ratio_den = (available, wanted) if wanted > available else (1, 1)
    ops = list(sells)
    for s, d in buys:
        amount = d * ratio_num // ratio_den
        if amount < min_trade_value:
            continue
        if s.price is None or s.price <= 0:
            raise PlanError(f"{s.asset_id} has no valid oracle price")
        if cap_bps is not None and not s.is_blend:
            room = ceiling - after[s.asset_id]
            for _ in range(3):  # a smaller order gets a slightly better price, so check again
                got = quote(hub.address, s.address, amount) * s.price // 10 ** s.decimals
                if got <= room or amount <= 0:
                    break
                amount = amount * max(room, 0) // got
            if amount < max(min_trade_value, 1):
                continue
        ops.append(leg(hub, s, amount, s.is_blend))
        after[s.asset_id] += amount
        after[hub.asset_id] -= amount
    if not ops:
        return None
    ids = [s.asset_id for s in sleeves]
    return Plan(ops, list(zip(ids, to_bps([after[i] for i in ids]))), drift)


def plan_raise_cash(sleeves: List[Sleeve], scale: int, max_slippage_bps: int, quote: Quote, need: int,
                    prefer: Optional[str] = None) -> Plan:
    """A proposal that turns non-cash holdings into at least `need` units of
    the vault currency (audit A5: claims are paid in cash). Sells `prefer`
    (the claim's own asset) first, then the largest holdings; every leg's
    minimum is policy-exact, and the sum of the minimums covers `need`."""
    cash = [s for s in sleeves if s.is_cash]
    if len(cash) != 1:
        raise PlanError("exactly one cash (vault currency) sleeve is required")
    hub = cash[0]
    if need <= 0:
        raise PlanError("nothing to raise")
    # Withdrawals come from the most overweight sleeves (flow netting, step 6):
    # the claim's own asset first, then by excess over target, then size.
    # (An unpriced holding fails closed here, as before: value() raises.)
    total = sum(value(s, scale) for s in sleeves)
    order = sorted((s for s in sleeves if not s.is_cash and s.held > 0),
                   key=lambda s: (s.address != prefer, -(value(s, scale) * 10000 - total * s.target_bps), -value(s, scale)))
    ops: List[Trade] = []
    after = {s.asset_id: value(s, scale) for s in sleeves}
    raised = 0
    keep = 10000 - max_slippage_bps
    for s in order:
        if raised >= need:
            break
        if s.price is None or s.price <= 0:
            continue
        remaining = need - raised
        # Units whose policy minimum covers `remaining`: value_in * keep >= remaining.
        # The SMALLEST number of units whose policy minimum covers `remaining`
        # (estimate, then exact adjustment), capped at what is held.
        units = max(1, -(-remaining * 10000 * 10 ** s.decimals // (keep * s.price)))
        while units > 1 and min_out_for(s, hub, units - 1, max_slippage_bps) >= remaining:
            units -= 1
        while min_out_for(s, hub, units, max_slippage_bps) < remaining and units < s.held:
            units += 1
        units = min(units, s.held)
        min_out = min_out_for(s, hub, units, max_slippage_bps)
        if not s.is_blend:
            q = quote(s.address, hub.address, units)
            if q < min_out:
                raise PlanError(f"{s.asset_id}->{hub.asset_id}: pool quote {q} is below the oracle minimum {min_out}")
        ops.append(Trade(s.address, hub.address, units, min_out, ROUTE_BLEND if s.is_blend else ROUTE_SOROSWAP))
        out_value = units * s.price // 10 ** s.decimals
        after[s.asset_id] -= out_value
        after[hub.asset_id] += out_value
        raised += min_out
    if raised < need:
        raise PlanError(f"cannot raise {need}: only {raised} available from priced holdings")
    ids = [s.asset_id for s in sleeves]
    return Plan(ops, list(zip(ids, to_bps([max(after[i], 0) for i in ids]))))

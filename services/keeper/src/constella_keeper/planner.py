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
fail here instead of trading at a bad price. A trade too big for the pool
shrinks to what the pool fills at that same minimum, and is sent only if
every holding then ends inside its signed band, which the policy requires of
any rebalance, whole or partial. The keeper never decides what is allowed: the policy contract validates the proposal and the vault
re-checks its actual holdings after the trades.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

ROUTE_SOROSWAP = 1
ROUTE_BLEND = 4
# The vault rejects a holding above its signed cap to the last unit (error 27). Aim this far under it, so a price that
# moves between planning and trading cannot tip it over.
CAP_MARGIN_BPS = 10
# The smallest part of a trade worth sending, in whole units of the vault currency ($2). Not a share of what is missing: that
# kept a large basket from ever starting on a thin pool.
PART_MIN = 2
# How far under the live quote a trade may still fill. The oracle minimum always applies on top; this only stops us from offering
# the whole 0.5% to whoever trades just ahead of us.
QUOTE_TOLERANCE_BPS = 10
SEARCH_STEPS = 9                  # each step is one network call; 9 halvings find the size to within 0.2%


class PlanError(RuntimeError):
    short: tuple = ()      # (asset_in, asset_out) of the trades the market could not take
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
    trimmed: List[str] = field(default_factory=list)   # trades made smaller or skipped because the pool is too small
    total: int = 0                                     # the basket's value before, in vault currency
    short: List[Tuple[str, str]] = field(default_factory=list)  # (asset_in, asset_out) of those trades
    cost: int = 0                                      # what trading takes away from it at today's quotes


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
Bands = Dict[str, Tuple[int, int]]  # {asset_id: (min_bps, max_bps)}, from the signed policy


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


def outside_signed_limits(values: Dict[str, int], sleeves: List[Sleeve], cap_bps: Optional[int], bands: Optional[Bands]) -> List[str]:
    """What the vault would reject after trading (policy `check_holdings`, exact): a holding outside its signed band, or a
    non-cash holding over the signed limit on any one holding."""
    total, out = sum(values.values()), []
    for s in sleeves:
        v, at = values[s.asset_id] * 10000, f"{s.asset_id} at {values[s.asset_id] * 10000 // total} bps"
        lo, hi = (bands or {}).get(s.asset_id, (0, 10000))
        if not total * lo <= v <= total * hi:
            out.append(f"{at}, outside its signed band {lo}-{hi}")
        elif not s.is_cash and cap_bps is not None and v > total * cap_bps:
            out.append(f"{at}, over the signed limit {cap_bps}")
    return out


def closer(before: Dict[str, int], after: Dict[str, int], sleeves: List[Sleeve], cap_bps: Optional[int], bands: Optional[Bands]) -> bool:
    """The vault's own test for a step (constella-vault-strategy `check_actual_allocation`): measured against the same total, no
    limit broken by more than before, and at least one by less, by over 50 times what the trades cost."""
    total = sum(before.values())

    def broken(v: Dict[str, int]) -> List[int]:
        out = []
        for s in sleeves:
            lo, hi = (bands or {}).get(s.asset_id, (0, 10000))
            out += [max(total * lo - v[s.asset_id] * 10000, 0), max(v[s.asset_id] * 10000 - total * hi, 0)]
            if not s.is_cash and cap_bps is not None:
                out.append(max(v[s.asset_id] * 10000 - total * cap_bps, 0))
        return out
    was, now = broken(before), broken(after)
    cost = max(total - sum(after.values()), 0) * 50 * 10000
    return all(b <= a for a, b in zip(was, now)) and any(a - b > cost for a, b in zip(was, now))


def plan(sleeves: List[Sleeve], scale: int, default_band_bps: int, max_slippage_bps: int,
         quote: Quote, min_trade_value: int = 1, cap_bps: Optional[int] = None,
         bands: Optional[Bands] = None, steps: bool = False) -> Optional[Plan]:
    """A proposal that brings every sleeve to its target, or None when all
    sleeves are within their bands. `quote(asset_in, asset_out, amount_in)`
    returns the AMM's expected output (Soroswap legs only). `cap_bps` is the
    signed limit on any one non-cash holding: the plan never aims above it, and
    buys less when the pool pays more than the oracle value. `bands` are the
    signed limits per holding: a plan made smaller by a thin pool is returned
    only if it still ends inside them (the policy rejects it otherwise).
    `steps`: the vault has the step-19 code, which also accepts a trade that ends
    closer to its limits; the proposal then states the signed targets."""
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

    trimmed: List[str] = []
    short: List[Tuple[str, str]] = []

    def refuse(why: str) -> PlanError:
        e = PlanError(why)
        e.short = tuple(short)
        return e
    real = {s.asset_id: value(s, scale) for s in sleeves}  # as the vault will measure it: what the pool really pays

    def leg(s_in: Sleeve, s_out: Sleeve, amount_in: int, blend: bool) -> Optional[Trade]:
        """The trade, made smaller if the pool can't fill it at the oracle minimum; None if no size worth sending fits."""
        name = f"{s_in.asset_id}->{s_out.asset_id}"
        min_out = min_out_for(s_in, s_out, amount_in, max_slippage_bps)
        if min_out <= 0:
            raise PlanError(f"{name}: trade too small")
        if blend:
            got_value = amount_in * s_in.price // 10 ** s_in.decimals
        else:
            def fill(n: int) -> int:  # what the pool pays for n, or 0 when that is under the oracle minimum for n
                q = quote(s_in.address, s_out.address, n)
                return q if q >= min_out_for(s_in, s_out, n, max_slippage_bps) > 0 else 0
            got = fill(amount_in)
            if not got:
                short.append((s_in.address, s_out.address))
                lo, hi = max(PART_MIN * scale * 10 ** s_in.decimals // s_in.price, 1), amount_in
                got = fill(lo) if lo < hi else 0
                if not got:
                    trimmed.append(f"{name}: pool quote for {amount_in} is below the oracle minimum {min_out}, and no smaller "
                                   "size fits; not trading against an off-oracle pool")
                    return None
                for _ in range(SEARCH_STEPS):
                    mid = (lo + hi) // 2
                    q = fill(mid)
                    lo, hi, got = (mid, hi, q) if q else (lo, mid, got)
                trimmed.append(f"{name}: the pool fills only {lo} of {amount_in} at the oracle minimum")
                amount_in, min_out = lo, min_out_for(s_in, s_out, lo, max_slippage_bps)
            min_out = max(min_out, got * (10_000 - QUOTE_TOLERANCE_BPS) // 10_000)
            got_value = got * s_out.price // 10 ** s_out.decimals
        real[s_in.asset_id] -= amount_in * s_in.price // 10 ** s_in.decimals
        real[s_out.asset_id] += got_value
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
            t = leg(s, hub, units, s.is_blend)
            if t is None:
                continue
            out_value = t.amount_in * s.price // scale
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
        t = leg(hub, s, amount, s.is_blend)
        if t is None:
            continue
        ops.append(t)
        after[s.asset_id] += t.amount_in
        after[hub.asset_id] -= t.amount_in
    ids = [s.asset_id for s in sleeves]
    if steps and ops and outside_signed_limits(real, sleeves, cap_bps, bands):
        if not closer({s.asset_id: value(s, scale) for s in sleeves}, real, sleeves, cap_bps, bands):
            raise refuse("; ".join(trimmed + ["what can be traded now would not bring the basket closer to its limits"]))
        return Plan(ops, [(s.asset_id, s.target_bps) for s in sleeves], drift, trimmed, total, short, total - sum(real.values()))
    if trimmed:
        # A part-way trade: send it only if the vault would accept where it ends.
        broken = outside_signed_limits(real, sleeves, cap_bps, bands) if ops else []
        if broken or not ops:
            raise refuse("; ".join(trimmed + [f"trading only that much would leave {b}" for b in broken]))
    if not ops:
        return None
    return Plan(ops, list(zip(ids, to_bps([after[i] for i in ids]))), drift, trimmed, total, short, total - sum(real.values()))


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

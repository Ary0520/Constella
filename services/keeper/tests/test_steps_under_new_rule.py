"""Step 19: vaults with the new code accept a trade that brings them CLOSER to their signed limits, not only one that lands inside.
`vault_accepts` repeats the contract's check exactly (constella-vault-strategy `check_actual_allocation`)."""
import random

import pytest

from constella_keeper.planner import ROUTE_BLEND, PlanError, Sleeve, plan
from tests.test_thin_pool import BLEND, LIVE, ONE, PX, SIGNED, USDC, USTRY, Pool, basket, swap

CAP, FLOOR = 2500, 2500


def values(sleeves, held):
    return {s.asset_id: held[s.address] * s.price // ONE for s in sleeves}


def broken(v, total, bands=SIGNED):
    out = []
    for k, x in v.items():
        lo, hi = bands[k]
        out += [max(total * lo - x * 10_000, 0), max(x * 10_000 - total * hi, 0)]
        if k != "USDC":
            out.append(max(x * 10_000 - total * CAP, 0))
    return out + [max(total * FLOOR - v["USDC"] * 10_000, 0)]


def vault_accepts(before, after):
    if not any(broken(after, sum(after.values()))):
        return True
    total = sum(before.values())
    cost = max(total - sum(after.values()), 0) * 50 * 10_000
    was, now = broken(before, total), broken(after, total)
    return all(b <= a for a, b in zip(was, now)) and any(a - b > cost for a, b in zip(was, now))


def trade(sleeves, p, pool):
    held = {s.address: s.held for s in sleeves}
    for op in p.operations:
        got = op.amount_in if op.route == ROUTE_BLEND else pool(op.asset_in, op.asset_out, op.amount_in)
        assert got >= op.min_amount_out
        held[op.asset_in] -= op.amount_in
        held[op.asset_out] += got
        if op.route != ROUTE_BLEND:  # the pool really moves
            pool.r[op.asset_in] += op.amount_in
            pool.r[op.asset_out] -= got
    return held


def rebuilt(sleeves, held):
    return [Sleeve(s.asset_id, s.address, s.target_bps, s.band_bps, held[s.address], s.price, s.is_cash, s.is_blend) for s in sleeves]


def go(s, pool, steps=True):
    return plan(s, ONE, 200, 50, pool, cap_bps=CAP, bands=SIGNED, steps=steps)


def test_the_stuck_basket_moves_and_states_its_signed_targets():
    p = go(LIVE, Pool(2_000, 60))
    assert 0 < swap(p).amount_in < 60 * ONE
    assert dict(p.weights_after) == {"USDC": 6000, "BLEND_USDC_SUPPLY": 1500, "USTRY": 2500}, "the policy checks where it is heading"


def test_old_vault_code_still_gets_nothing_it_would_refuse():
    with pytest.raises(PlanError, match="signed band"):
        go(LIVE, Pool(2_000, 60), steps=False)


@pytest.mark.parametrize("start", [basket(800 * ONE), LIVE, basket(133_300_000, 25 * ONE * ONE // PX, 15 * ONE), basket(400 * ONE, 350 * ONE * ONE // PX, 250 * ONE)])
def test_it_reaches_the_target_in_steps_and_every_step_is_accepted(start):
    """Going in and coming out; the market recovers between steps."""
    s, n = start, 0
    selling = start[2].held * PX // ONE * 4 > sum(x.held * x.price // ONE for x in start)
    while (p := go(s, Pool(2_000, -60 if selling else 60))) is not None:
        before = values(s, {x.address: x.held for x in s})
        held = trade(s, p, Pool(2_000, -60 if selling else 60))
        assert vault_accepts(before, values(s, held)), (n, p)
        s, n = rebuilt(s, held), n + 1
        assert n < 60, "never gets there"
    v = values(s, {x.address: x.held for x in s})
    share = {k: x * 100 / sum(v.values()) for k, x in v.items()}
    assert all(abs(share[k] - t) <= 2 for k, t in (("USDC", 60), ("BLEND_USDC_SUPPLY", 15), ("USTRY", 25))), share


def test_a_dead_market_does_not_hold_up_the_lending_part():
    p = go(basket(800 * ONE), Pool(2_000, -300))
    assert [o.asset_out for o in p.operations] == [BLEND]


def test_a_holding_stuck_over_its_cap_does_not_hold_up_the_rest():
    """20 Dec: $20 withdrawn left Treasuries at 25.45%, and the market took no sale."""
    s = basket(700 * ONE, 260 * ONE * ONE // PX, 40 * ONE)
    p = go(s, Pool(2_000, 300))
    assert [o.asset_out for o in p.operations] == [BLEND]
    assert vault_accepts(values(s, {x.address: x.held for x in s}), values(s, trade(s, p, Pool(2_000, 300))))


def test_whatever_it_sends_the_vault_accepts():
    rng, sent = random.Random(19), 0
    for _ in range(1500):
        t = 10 ** rng.uniform(1, 5) * ONE
        a, b = sorted((rng.random(), rng.random()))
        s = basket(int(t * a), int(t * (b - a)) * ONE // PX, int(t * (1 - b)))
        depth, edge = int(10 ** rng.uniform(3, 6)), rng.choice([-400, -120, -60, 0, 60, 120, 400])
        try:
            p = go(s, Pool(depth, edge))
        except PlanError:
            continue
        if p is None:
            continue
        sent += 1
        assert sum(dict(p.weights_after).values()) == 10_000
        assert all(SIGNED[k][0] <= w <= SIGNED[k][1] for k, w in p.weights_after), p.weights_after
        held = trade(s, p, Pool(depth, edge))
        assert vault_accepts(values(s, {x.address: x.held for x in s}), values(s, held)), (s, depth, edge, p)
    assert sent > 700

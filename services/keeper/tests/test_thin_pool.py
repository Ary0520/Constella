"""A small pool must not stop a basket for good (live 20 Dec 2026: the shared Treasury Reserve sat 97% in cash).

The plan was all or nothing: one buy too big for the pool refused everything, the lending leg too, on every tick. Now the
buy shrinks to what the pool can fill at the SAME oracle minimum. Two rules are never loosened: that minimum, and the signed
bands - the policy rejects any rebalance, before and after trading, that leaves a holding outside its band, so a partial
trade is only worth sending when it ends inside them."""
import pytest

from constella_keeper.planner import ROUTE_BLEND, ROUTE_SOROSWAP, PlanError, Sleeve, min_out_for, plan

ONE = 10 ** 7
USDC, USTRY, BLEND = "CUSDC", "CUSTRY", "CBLEND"
PX = 10_842_216  # live oracle price, 20 Dec 2026
SIGNED = {"USDC": (5800, 6200), "BLEND_USDC_SUPPLY": (1000, 2000), "USTRY": (2000, 3000)}  # live Treasury Reserve
WIDE = {"USDC": (0, 10_000), "BLEND_USDC_SUPPLY": (0, 10_000), "USTRY": (0, 10_000)}


def basket(cash, ustry=0, blend=0):
    return [Sleeve("BLEND_USDC_SUPPLY", BLEND, 1500, 200, blend, ONE, False, True),
            Sleeve("USDC", USDC, 6000, 200, cash, ONE, True),
            Sleeve("USTRY", USTRY, 2500, 200, ustry, PX, False)]


LIVE = basket(8_357_934_626, 137_797_493, 90_000_000)


class Pool:
    """Constant product, 0.3% fee, like Soroswap. `depth` USDC a side; `edge_bps`: how far its price is from the oracle."""
    def __init__(self, depth, edge_bps=0):
        self.r = {USDC: depth * ONE, USTRY: depth * ONE * ONE * (10_000 + edge_bps) // (PX * 10_000)}
        self.asked = []

    def __call__(self, a, b, amt):
        self.asked.append(amt)
        x = amt * 997
        return x * self.r[b] // (self.r[a] * 1000 + x)


def after(sleeves, p, pool):
    """Weights (bps, exact) as the vault measures them after the trades, at the oracle price."""
    held = {s.address: s.held for s in sleeves}
    for op in p.operations:
        got = op.amount_in if op.route == ROUTE_BLEND else pool(op.asset_in, op.asset_out, op.amount_in)
        assert got >= op.min_amount_out, "the trade would fail"
        held[op.asset_in] -= op.amount_in
        held[op.asset_out] += got
    v = {s.asset_id: held[s.address] * s.price // ONE for s in sleeves}
    return {k: x * 10_000 / sum(v.values()) for k, x in v.items()}


def swap(p):
    return next(o for o in p.operations if o.route == ROUTE_SOROSWAP)


def test_a_pool_that_is_deep_enough_is_used_in_full():
    pool = Pool(200_000)
    full = swap(plan(LIVE, ONE, 200, 50, pool, cap_bps=2500, bands=SIGNED)).amount_in
    assert len(pool.asked) <= 4, "no search when the first quote is good"
    assert full == swap(plan(LIVE, ONE, 200, 50, pool, cap_bps=2500)).amount_in


def test_a_buy_too_big_for_the_pool_shrinks_and_ends_inside_the_signed_bands():
    s, pool = basket(1000 * ONE), Pool(120_000)     # 250 costs 0.51%, a little less is fine
    whole = 249 * ONE
    assert pool(USDC, USTRY, whole) < min_out_for(s[1], s[2], whole, 50)
    p = plan(s, ONE, 200, 50, pool, cap_bps=2500, bands=SIGNED)
    op = swap(p)
    assert op.amount_in < whole
    assert op.min_amount_out >= min_out_for(s[1], s[2], op.amount_in, 50), "never under the oracle minimum"
    w = after(s, p, pool)
    assert all(SIGNED[k][0] <= w[k] <= SIGNED[k][1] for k in w), w
    assert sum(dict(p.weights_after).values()) == 10_000
    assert abs(dict(p.weights_after)["USTRY"] - op.amount_in * 10 // ONE) <= 1, "the proposal states the size it trades, not the size it wanted"
    assert p.trimmed and "fills only" in p.trimmed[0]
    more = op.amount_in + whole // 500              # ...and it is about the largest the pool allows
    assert pool(USDC, USTRY, more) < min_out_for(s[1], s[2], more, 50)


def test_a_partial_trade_the_policy_would_reject_is_never_sent_and_the_reason_says_what_is_missing():
    """The live case. Cash would stay above its signed 62%, so the chain refuses any part-way trade, lending included."""
    with pytest.raises(PlanError) as e:
        plan(LIVE, ONE, 200, 50, Pool(2_000, 60), cap_bps=2500, bands=SIGNED)
    m = str(e.value)
    assert "USDC->USTRY" in m and "signed band" in m and "USDC" in m and "5800" in m and "6200" in m


def test_with_room_in_the_bands_it_fills_over_several_ticks_and_the_lending_leg_is_not_held_up():
    s, pool = basket(800 * ONE), Pool(2_000, 60)
    p = plan(s, ONE, 200, 50, pool, cap_bps=2500, bands=WIDE)
    assert {o.asset_out for o in p.operations} == {USTRY, BLEND}
    assert 0 < swap(p).amount_in < 100 * ONE
    assert next(o for o in p.operations if o.route == ROUTE_BLEND).amount_in == 120 * ONE


def test_a_leg_that_fits_at_no_size_is_skipped_and_the_others_still_happen():
    p = plan(basket(800 * ONE), ONE, 200, 50, Pool(2_000, -300), cap_bps=2500, bands=WIDE)
    assert [o.asset_out for o in p.operations] == [BLEND]


@pytest.mark.parametrize("bands", [None, WIDE, SIGNED])
def test_a_pool_off_the_oracle_at_any_size_is_refused_with_the_reason(bands):
    blend_done = basket(850 * ONE, 0, 150 * ONE)
    with pytest.raises(PlanError, match="below the oracle minimum.*off-oracle"):
        plan(blend_done, ONE, 200, 50, Pool(2_000, -300), cap_bps=2500, bands=bands)


def test_the_search_is_short_and_stops_at_once_when_the_pool_is_off():
    off, thin = Pool(2_000, -300), Pool(2_000, 60)
    with pytest.raises(PlanError):
        plan(basket(850 * ONE, 0, 150 * ONE), ONE, 200, 50, off, cap_bps=2500, bands=WIDE)
    plan(basket(850 * ONE, 0, 150 * ONE), ONE, 200, 50, thin, cap_bps=2500, bands=WIDE)
    assert len(off.asked) <= 5 and len(thin.asked) <= 16, "every quote is a network call"


def test_dust_is_not_traded():
    """Under $2 at a time would never finish and still pay a network fee each time."""
    s = basket(850 * ONE, 0, 150 * ONE)
    tiny = lambda a, b, amt: min_out_for(s[1], s[2], amt, 50) - (amt > 19 * ONE // 10)
    with pytest.raises(PlanError, match="below the oracle minimum"):
        plan(s, ONE, 200, 50, tiny, cap_bps=2500, bands=WIDE)


def test_a_big_basket_still_takes_small_steps():
    """Found by review: the step had to be a twentieth of what was missing, so a $10,000 basket never started on a real pool."""
    s, pool = basket(10_000 * ONE), Pool(46_500)
    p = plan(s, ONE, 200, 50, pool, cap_bps=2500, bands=WIDE)
    assert 60 * ONE < swap(p).amount_in < 120 * ONE


def test_a_small_basket_is_bought_whole_or_not_at_all():
    s = basket(6 * ONE)          # needs $1.50 of Treasuries: less than the smallest step, and that is fine when it fits
    assert swap(plan(s, ONE, 200, 50, Pool(200_000), cap_bps=2500, bands=WIDE)).amount_in > ONE


@pytest.mark.parametrize("depth,edge", [(200_000, 0), (2_000, 60), (200_000, 150)])
def test_the_price_asked_for_is_close_to_the_quote_and_never_under_the_oracle_minimum(depth, edge):
    """Offering the full 0.5% every time invites someone to trade just ahead of us and keep the difference."""
    s, pool = basket(800 * ONE), Pool(depth, edge)
    op = swap(plan(s, ONE, 200, 50, pool, cap_bps=2500, bands=WIDE))
    got = pool(USDC, USTRY, op.amount_in)
    assert op.min_amount_out >= min_out_for(s[1], s[2], op.amount_in, 50)
    assert got * 9989 // 10_000 <= op.min_amount_out <= got


def test_the_plan_says_what_it_costs():
    s, pool = basket(800 * ONE), Pool(200_000)
    p = plan(s, ONE, 200, 50, pool, cap_bps=2500, bands=WIDE)
    op = swap(p)
    assert p.total == 800 * ONE
    assert abs(p.cost - (op.amount_in - pool(USDC, USTRY, op.amount_in) * PX // ONE)) <= 2


def test_a_sale_too_big_for_the_pool_shrinks_under_the_same_rules():
    s = basket(450 * ONE, 400 * ONE * ONE // PX, 150 * ONE)
    pool = Pool(20_000)
    p = plan(s, ONE, 200, 50, pool, cap_bps=10_000, bands=WIDE)
    op = swap(p)
    assert abs(dict(p.weights_after)["USTRY"] - (4000 - op.amount_in * PX // ONE * 10 // ONE)) <= 2, "stated at the size it trades"
    assert op.asset_in == USTRY and op.min_amount_out >= min_out_for(s[2], s[1], op.amount_in, 50)
    assert 0 < op.amount_in * PX // ONE < 149 * ONE
    with pytest.raises(PlanError, match="signed band"):   # still 36% Treasuries: the chain would refuse it
        plan(s, ONE, 200, 50, pool, cap_bps=10_000, bands=SIGNED)


def test_a_shrunken_sale_that_stays_over_the_cap_is_not_sent():
    s = basket(450 * ONE, 400 * ONE * ONE // PX, 150 * ONE)
    with pytest.raises(PlanError, match="signed limit"):
        plan(s, ONE, 200, 50, Pool(20_000), cap_bps=2500, bands=WIDE)


def test_the_check_uses_what_the_pool_really_pays_not_the_ideal_value():
    """At oracle value the holding would just reach its 20% floor; the pool pays 0.5% less, so the vault would refuse it."""
    s = basket(1000 * ONE)
    cut = 2009 * ONE // 10      # the search lands between 200.4 and 200.9: 20.04% planned, 19.99% at most received
    q = lambda a, b, amt: min_out_for(s[1], s[2], amt, 50) - (amt > cut)
    with pytest.raises(PlanError, match="signed band"):
        plan(s, ONE, 200, 50, q, cap_bps=2500, bands={**WIDE, "USTRY": (2000, 3000)})


def test_the_keeper_reads_the_signed_bands_and_passes_them():
    import inspect
    from constella_keeper import chain, main
    src = inspect.getsource(chain.Chain.vault_state)
    assert "get_sleeve_targets" in src and "min_band_bps" in src and "max_band_bps" in src
    assert 'bands=st["bands"], steps=st["steps"]' in inspect.getsource(main.rebalance_vault)

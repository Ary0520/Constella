"""A basket must fill even when its target equals its cap (live 18 Dec 2026: 15 USDC sat in cash for 80 minutes).

The vault rejects any holding above the signed cap, to the last unit (policy `check_holdings`, vault error 27). Stella's
default Treasury target is 25% with a 25% cap, so a pool price slightly BETTER than the oracle, or a rise in the bond,
pushed the holding over the cap and the whole rebalance was rejected. No rule is loosened here: the keeper buys less."""
import pytest

from constella_keeper.planner import ROUTE_BLEND, Sleeve, plan

ONE = 10 ** 7
USDC, USTRY, BLEND = "CUSDC", "CUSTRY", "CBLEND"
PX = 10_839_690  # the live oracle price of USTRY on 18 Dec 2026


def basket(cash, ustry=0, blend=0, cap_target=2500):
    return [Sleeve("BLEND_USDC_SUPPLY", BLEND, 1500, 500, blend, ONE, False, True),
            Sleeve("USDC", USDC, 8500 - cap_target, 200, cash, ONE, True),
            Sleeve("USTRY", USTRY, cap_target, 500, ustry, PX, False)]


def pool(edge_bps):
    """A pool that pays `edge_bps` more (or less) than the oracle value."""
    px = {USDC: ONE, USTRY: PX}
    return lambda a, b, amt: amt * px[a] * (10_000 + edge_bps) // (px[b] * 10_000)


def after(sleeves, p, quote):
    """Holdings as the vault will measure them: real amounts received, at the oracle price."""
    held = {s.address: s.held for s in sleeves}
    for op in p.operations:
        got = op.amount_in if op.route == ROUTE_BLEND else quote(op.asset_in, op.asset_out, op.amount_in)
        assert got >= op.min_amount_out
        held[op.asset_in] -= op.amount_in
        held[op.asset_out] += got
    v = {s.address: held[s.address] * s.price // ONE for s in sleeves}
    return v, sum(v.values())


@pytest.mark.parametrize("edge", [-45, -20, 0, 1, 63, 200])  # 63 = the live quote that got stuck
@pytest.mark.parametrize("cash", [15 * ONE, 100 * ONE, 25_000 * ONE])
def test_a_new_basket_fills_without_crossing_its_cap(edge, cash):
    s = basket(cash)
    p = plan(s, ONE, 200, 50, pool(edge), cap_bps=2500)
    v, total = after(s, p, pool(edge))
    assert v[USTRY] * 10_000 <= total * 2500, "over the signed cap: the vault rejects the whole trade"
    assert v[USTRY] * 10_000 >= total * 2400, "still close to its target"
    assert dict(p.weights_after)["USTRY"] <= 2500


def test_a_holding_that_drifted_over_its_cap_is_trimmed_when_the_basket_trades():
    """The bond rose: 25.4% is inside its 5-point band, so it was left alone, and every later trade was rejected."""
    total = 100 * ONE
    ustry = total * 254 // 1000 * ONE // PX
    s = basket(total - ustry * PX // ONE, ustry)      # nothing lent yet: the basket has to trade
    p = plan(s, ONE, 200, 50, pool(-20), cap_bps=2500)
    v, t = after(s, p, pool(-20))
    assert v[BLEND] > 0 and v[USTRY] * 10_000 <= t * 2500


def test_over_the_cap_alone_is_not_a_reason_to_trade():
    total = 100 * ONE
    ustry, blend = total * 254 // 1000 * ONE // PX, total * 15 // 100
    s = basket(total - ustry * PX // ONE - blend, ustry, blend)
    assert plan(s, ONE, 200, 50, pool(0), cap_bps=2500) is None


def test_a_higher_cap_chosen_by_the_user_is_respected():
    s = basket(100 * ONE, cap_target=6000)
    p = plan(s, ONE, 200, 50, pool(63), cap_bps=6000)
    v, t = after(s, p, pool(63))
    assert 5900 * t <= v[USTRY] * 10_000 <= 6000 * t


def test_the_price_rule_is_untouched():
    from constella_keeper.planner import PlanError
    signed = {"USDC": (5800, 6200), "BLEND_USDC_SUPPLY": (1000, 2000), "USTRY": (2000, 3000)}
    with pytest.raises(PlanError, match="below the oracle minimum"):
        plan(basket(100 * ONE), ONE, 200, 50, pool(-60), cap_bps=2500, bands=signed)
    # With no bands to break, the lending leg may go ahead; the bad price is still never taken (20 Dec 2026).
    assert [o.route for o in plan(basket(100 * ONE), ONE, 200, 50, pool(-60), cap_bps=2500).operations] == [ROUTE_BLEND]


def test_the_keeper_reads_both_caps_from_the_signed_policy():
    import inspect
    from constella_keeper import chain, main
    src = inspect.getsource(chain.Chain.vault_state)
    assert "max_single_asset_bps" in src and "max_issuer_bps" in src
    assert "cap_bps" in inspect.getsource(main.rebalance_vault)

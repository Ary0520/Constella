import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pool_tender import FEE, HIGH, LOW, MAX_USTRY, check_price, correction, edge, edge_sell, proceeds, this_run, worst_discount  # noqa: E402

P = 1.084


@pytest.mark.parametrize("usdc,ustry", [(2167.7, 1997.7), (2154.6, 2009.9), (2100.0, 2060.0), (2300.0, 1900.0), (2168.0, 2000.0)])
@pytest.mark.parametrize("size", [5.0, 25.0])
def test_the_correction_lands_in_the_window(usdc, ustry, size):
    act, k = correction(usdc, ustry, size, P), usdc * ustry
    if act is None:
        assert LOW <= edge(usdc, ustry, size, P) <= HIGH
        return
    side, n = act
    a, b = (k / (ustry + n * FEE), ustry + n) if side == "sell" else (usdc + n, k / (usdc + n * FEE))
    assert LOW <= edge(a, b, size, P) <= HIGH
    assert (side == "sell") == (edge(usdc, ustry, size, P) < LOW)


@pytest.mark.parametrize("usdc,ustry", [(2154.5, 2010.3), (2300.0, 1900.0), (2168.0, 2000.0)])
def test_it_can_also_prepare_the_pool_for_baskets_that_sell(usdc, ustry):
    side, n = correction(usdc, ustry, 12.0, P, selling=True)
    k = usdc * ustry
    a, b = (k / (ustry + n * FEE), ustry + n) if side == "sell" else (usdc + n, k / (usdc + n * FEE))
    assert LOW <= edge_sell(a, b, 12.0, P) <= HIGH
    assert edge(a, b, 12.0, P) < LOW, "and then buying is expensive: one direction at a time"


def test_the_keeper_rule_would_accept_the_result():
    assert LOW > -0.005, "must stay inside the 0.5% slippage rule"


# ------------------------------------------------ the one-time sale (owner's yes, 20 Dec 2026)
def test_the_everyday_limit_is_still_three_percent():
    assert worst_discount(sale=False, owned=1.0) == 0.03
    assert worst_discount(sale=False, owned=0.2) == 0.03


def test_a_sale_goes_to_eight_percent_only_in_a_pool_that_is_all_ours():
    assert worst_discount(sale=True, owned=1.0) == 0.08
    with pytest.raises(SystemExit, match="not ours"):
        worst_discount(sale=True, owned=0.99)


def test_a_sale_that_would_be_refused_is_refused_before_anything_is_bought():
    usdc, ustry, n = 2154.5, 2010.3, 39.7
    gets = proceeds(usdc, ustry, n) / (n * 1.0842)
    assert 0.92 < gets < 0.97  # the real case of 20 Dec: 3.35% under fair value
    with pytest.raises(SystemExit, match="under fair value"):
        check_price(usdc, ustry, n, 1.0842, 0.03)
    check_price(usdc, ustry, n, 1.0842, 0.08)


def test_a_big_correction_is_done_in_parts_only_when_every_part_sells_above_fair_value():
    assert this_run("sell", 101.0, 2268.8, 1909.7, 1.0842) == MAX_USTRY          # after the sale: the pool pays over fair value
    assert this_run("sell", 39.7, 2154.5, 2010.3, 1.0842) == 39.7                # under the limit: all of it
    for side, usdc, ustry in (("sell", 2154.5, 2010.3), ("buy", 2000.0, 2200.0)):
        with pytest.raises(SystemExit, match="limit per run"):
            this_run(side, 101.0, usdc, ustry, 1.0842)                            # would give value away: a person decides

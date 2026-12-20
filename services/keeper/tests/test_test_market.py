"""The helper that stands in for other traders on our own test market (step 19)."""
import pytest

from constella_keeper import test_market as M
from constella_keeper.planner import PlanError
from tests.test_steps_under_new_rule import LIVE, ONE, USDC, USTRY, Pool, basket, go

P = 1.0842


@pytest.mark.parametrize("cash,other", [(2268.8, 1909.7), (2200.0, 1970.0), (2154.5, 2010.3), (2300.0, 1880.0)])
@pytest.mark.parametrize("side", ["buy", "sell"])
def test_it_brings_the_next_trade_into_range_or_leaves_the_market_alone(cash, other, side):
    move = M.wanted_move(cash, other, side, P)
    if move is None:
        assert M.edge(cash, other, side, P) >= M.LOW
        return
    ours, n = move
    k = cash * other
    a, b = (k / (other + n * M.FEE), other + n) if ours == "sell" else (cash + n, k / (cash + n * M.FEE))
    assert M.LOW <= M.edge(a, b, side, P) <= M.HIGH
    assert ours == ("sell" if side == "buy" else "buy")


def test_a_drained_market_is_not_bought_back_at_any_price():
    """7 euros left against 3,040 dollars: not something to fix with a little test money."""
    ours, n = M.wanted_move(3040.0, 7.0, "sell", 1.07) or ("buy", 0)
    n, why = M.within_limits("buy", 100.0, 3040.0, 7.0, 1.07, 0.0)
    assert n == 0 and "over 3%" in why


def test_limits_per_step_and_per_day():
    assert M.within_limits("sell", 101.0, 2268.8, 1909.7, P, 0.0) == (30.0, None)
    n, why = M.within_limits("sell", 101.0, 2268.8, 1909.7, P, 149.8)
    assert n == 0 and "today" in why
    n, _ = M.within_limits("buy", 500.0, 2100.0, 2060.0, P, 0.0)
    assert abs(n - 30 * P) < 1e-9


def test_it_refuses_any_network_but_testnet():
    with pytest.raises(SystemExit, match="testnet only"):
        M.TestMarket("http://x", "Public Global Stellar Network ; September 2015", "S", "P", "A", "U", "O", "R")


def test_the_plan_says_which_market_was_too_small():
    assert go(LIVE, Pool(2_000, 60)).short == [(USDC, USTRY)]
    assert go(basket(800 * ONE), Pool(2_000_000)).short == []
    with pytest.raises(PlanError) as e:
        go(LIVE, Pool(2_000, 60), steps=False)
    assert e.value.short == ((USDC, USTRY),)


def test_the_loop_calls_it_only_when_a_basket_was_short_and_survives_its_failure(monkeypatch):
    from constella_keeper import main as K
    calls = []
    monkeypatch.setattr(K, "settle_claims", lambda *a: [])
    monkeypatch.setattr(K, "note_owed_in_kind", lambda *a: None)
    monkeypatch.setattr(K, "renew_storage", lambda *a, **k: {"action": "ok"})
    for out in ({"action": "none"}, {"action": "refused", "short": [["U", "T"]]}):
        monkeypatch.setattr(K, "rebalance_vault", lambda *a, _o=out, **k: _o)
        K.tick(None, ["V1", "V2"], {}, False, 300, helper=lambda short, *a: calls.append(short) or [])
    assert calls == [[["U", "T"], ["U", "T"]]]
    K.tick(None, ["V"], {}, False, 300, helper=lambda *a: 1 / 0)

"""The keeper's own limits, until the contract has a loss limit (security review, 20 Dec 2026). They stop a bug or a strange market
from wearing a basket down with many small trades. They are not protection from a stolen key: that needs the contract."""
import pytest

from constella_keeper import main as K
from constella_keeper.planner import Plan

ONE, HOUR = 10 ** 7, 3600


def test_the_first_trade_is_never_held_up():
    assert K.held_back([], 1000.0, 100 * ONE, ONE // 10) is None


def test_at_most_six_trades_an_hour_then_it_waits_and_goes_on():
    book = [[1000.0 + i * 60, 0] for i in range(6)]
    assert "an hour" in K.held_back(book, 1400.0, 100 * ONE, 0)
    assert K.held_back(book, 1000.0 + HOUR + 1, 100 * ONE, 0) is None


def test_it_stops_when_a_day_of_trading_has_cost_too_much():
    total = 1000 * ONE                                   # 0.4% a day = $4
    book = [[1000.0, 3 * ONE]]
    assert K.held_back(book, 10_000.0, total, ONE) is None
    assert "today" in K.held_back(book, 10_000.0, total, ONE + 1)
    assert K.held_back(book, 1000.0 + 24 * HOUR + 1, total, ONE + 1) is None


def test_filling_a_basket_from_nothing_fits_inside_the_daily_limit():
    """25% bought at the worst allowed price costs 0.125%: twice that must still pass."""
    total = 1000 * ONE
    assert K.held_back([[1.0, total * 125 // 100_000]], 20_000.0, total, total * 125 // 100_000) is None


def test_a_gain_does_not_buy_room_for_later_losses():
    assert "today" in K.held_back([[1.0, -50 * ONE], [2.0, 4 * ONE]], 20_000.0, 1000 * ONE, 1)


class Net:
    keeper = "GKEEPER"
    def __init__(self, fail=False): self.sent, self.fail = 0, fail
    def vault_state(self, v): return {"keeper": self.keeper, "paused": False, "policy_hash": b"h", "router": "R", "sleeves": [], "scale": ONE,
                                      "band_bps": 200, "max_slippage_bps": 50, "cap_bps": 2500, "bands": {}, "steps": True, "policy": "P"}
    def ledger_time(self): return 0
    def validate(self, *a): return {"is_valid": True}
    def submit(self, *a):
        self.sent += 1
        if self.fail: raise K.ChainError("boom")
        return {"hash": "h"}


@pytest.fixture
def one_trade(monkeypatch):
    monkeypatch.setattr(K, "plan", lambda *a, **k: Plan([], [], {}, [], 800 * ONE, [], ONE // 10))
    monkeypatch.setattr(K, "proposal_scval", lambda *a: None)


def test_every_attempt_counts_also_one_that_fails(one_trade):
    for fail in (False, True):
        net, state = Net(fail), {}
        for _ in range(9):
            out = K.rebalance_vault(net, "V", False, 300, state, now=5000.0)
        assert net.sent == 6 and out["action"] == "held-back"
        assert K.rebalance_vault(net, "V", False, 300, state, now=5000.0 + HOUR + 1)["action"] == ("failed" if fail else "rebalanced")


def test_failed_trades_use_up_the_hour_but_not_the_days_budget(one_trade):
    """Found by review: three reverts booked the whole planned cost, and the basket was locked for a day with nothing lost."""
    net, state = Net(fail=True), {}
    for _ in range(6):
        K.rebalance_vault(net, "V", False, 300, state, now=5000.0)
    assert [c for _, c in state["trades"]["V"]] == [0] * 6
    net.fail = False
    K.rebalance_vault(net, "V", False, 300, state, now=5000.0 + HOUR + 1)
    assert state["trades"]["V"][-1][1] == ONE // 10


def test_one_large_honest_move_is_never_over_the_limit_by_itself():
    total = 1000 * ONE
    assert K.held_back([], 1.0, total, total * 75 // 100 * 50 // 10_000) is None


def test_baskets_do_not_share_their_limits_and_old_entries_are_forgotten(one_trade):
    net, state = Net(), {}
    for i in range(7):
        K.rebalance_vault(net, "A", False, 300, state, now=5000.0)
    assert K.rebalance_vault(net, "B", False, 300, state, now=5000.0)["action"] == "rebalanced"
    K.rebalance_vault(net, "A", False, 300, state, now=5000.0 + 25 * HOUR)
    assert len(state["trades"]["A"]) == 1


def test_a_dry_run_counts_nothing(one_trade):
    state = {}
    K.rebalance_vault(Net(), "A", True, 300, state, now=1.0)
    assert not state.get("trades", {}).get("A")


def test_the_loop_gives_every_basket_the_same_memory():
    import inspect
    assert "rebalance_vault(chain, v, dry_run, deadline_s, state)" in inspect.getsource(K.tick)

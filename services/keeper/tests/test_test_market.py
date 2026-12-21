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


def test_limits_per_step_and_per_day_are_in_dollars():
    # Step 20: $30 a step and $150 a day, whatever the asset's price (it was 30 and 150 units of a ~$1 token).
    n, why = M.within_limits("sell", 101.0, 2268.8, 1909.7, P, 0.0)
    assert why is None and abs(n * P - 30.0) < 1e-9
    n, why = M.within_limits("sell", 101.0, 2268.8, 1909.7, P, 149.8)
    assert n == 0 and "today" in why
    n, _ = M.within_limits("buy", 500.0, 2100.0, 2060.0, P, 0.0)
    assert abs(n - 30.0) < 1e-9


def test_it_refuses_any_network_but_testnet():
    with pytest.raises(SystemExit, match="testnet only"):
        M.TestMarket("http://x", "Public Global Stellar Network ; September 2015", "S", [("A", "P", "O")], "U", "R")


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


# --- Step 20 (21 Dec 2026): several markets, sized in dollars ----------------------------------------------------------
BTC = 45_000.0


@pytest.mark.parametrize("side", ["buy", "sell"])
def test_a_bitcoin_market_is_moved_in_small_dollar_steps(side):
    # 1.2% off fair, against the basket: bitcoin dear in the pool when it buys, cheap when it sells
    cash, other = 3_000.0, 3_000.0 / BTC * (0.988 if side == "buy" else 1.012)
    move = M.wanted_move(cash, other, side, BTC)
    assert move is not None
    ours, n = move
    k = cash * other
    a, b = (k / (other + n * M.FEE), other + n) if ours == "sell" else (cash + n, k / (cash + n * M.FEE))
    assert M.LOW <= M.edge(a, b, side, BTC) <= M.HIGH, "landed in range: the search is fine enough at $45,000"
    usd = n * BTC if ours == "sell" else n
    assert usd < 40, f"a {usd:.0f} dollar move, not a whole bitcoin"
    m, why = M.within_limits(ours, n, cash, other, BTC, 0.0)
    assert why is None and (m * BTC if ours == "sell" else m) <= 30.0 + 1e-9


def test_markets_come_from_the_settings_old_and_new():
    old = {"TEST_MARKET_PAIR": "P1", "TEST_MARKET_ASSET": "A1", "TEST_MARKET_ORACLE": "O1"}
    assert M.markets_from_env(old) == [("A1", "P1", "O1")]
    new = {**old, "TEST_MARKET_MARKETS": "A2:P2:O2; A3:P3"}
    assert M.markets_from_env(new) == [("A2", "P2", "O2"), ("A3", "P3", "O1")], "the old oracle is the default"
    with pytest.raises(SystemExit):
        M.markets_from_env({"TEST_MARKET_MARKETS": "A2"})


def C(name: str) -> str:
    import hashlib
    from stellar_sdk import StrKey
    return StrKey.encode_contract(hashlib.sha256(name.encode()).digest())


TBTC, TGOLD, TUSTRY, UC = C("TBTC"), C("TGOLD"), C("USTRY"), C("USDC")


class FakeChain:
    keeper = C("ME")

    def __init__(self, pools, prices):
        self.pools, self.prices, self.sent = pools, prices, []

    def read(self, contract, fn, *args):
        if contract == "BAD":
            raise RuntimeError("no such pair")
        if fn == "get_reserves":
            return self.pools[contract]
        if fn == "token_0":
            return UC
        if fn == "asset_price":
            from stellar_sdk import scval
            return {"price": int(self.prices[scval.from_address(args[0]).address] * ONE)}
        if fn == "balance":
            return 10_000 * ONE
        raise AssertionError(fn)

    def submit(self, *a):
        self.sent.append(a)
        return {"tx": "T"}


def helper(chain, markets):
    h = M.TestMarket.__new__(M.TestMarket)
    h.chain, h.usdc, h.router, h.markets = chain, UC, "R", markets
    return h


def test_only_the_market_a_basket_was_short_in_is_touched_and_each_has_its_own_day():
    pools = {"P_BTC": (int(3_000 * ONE), int(3_000 / BTC * 0.988 * ONE)), "P_GOLD": (int(3_000 * ONE), int(3_000 / 3_650 * ONE))}
    chain = FakeChain(pools, {TBTC: BTC, TGOLD: 3_650.0})
    h = helper(chain, [(TBTC, "P_BTC", "O"), (TGOLD, "P_GOLD", "O")])
    state = {"test_market": {TGOLD: [[__import__("time").time(), 150.0]]}}
    out = h([[UC, TBTC]], state, dry_run=True)
    assert [o.get("market") for o in out] == [TBTC]
    assert "would_trade" in out[0] and out[0]["usd"] <= 30
    out = h([[UC, TGOLD]], state, dry_run=True)
    assert out == [] or "today" in out[0].get("held_back", ""), "gold's own day is used up; bitcoin's isn't"


def test_an_old_single_market_day_record_still_counts():
    pools = {"P": (int(2_154.5 * ONE), int(2_010.3 * ONE))}  # USTRY cheap in the pool: bad for a basket selling it
    h = helper(FakeChain(pools, {TUSTRY: P}), [(TUSTRY, "P", "O")])
    now = __import__("time").time()
    out = h([[TUSTRY, UC]], {"test_market": [[now, 149.8]]}, dry_run=True)
    assert out and "today" in out[0].get("held_back", "")


def test_every_real_trade_is_recorded_in_dollars_even_when_another_market_fails():
    """Attack review, 21 Dec: a failing second market used to lose the first market's record, so the $150 day never held."""
    pools = {"P_BTC": (int(3_000 * ONE), int(3_000 / BTC * 0.988 * ONE))}
    chain = FakeChain(pools, {TBTC: BTC, TGOLD: 3_650.0})
    h = helper(chain, [(TBTC, "P_BTC", "O"), (TGOLD, "BAD", "O")])
    state = {"test_market": []}  # the live state file's format before step 20
    trades = 0
    for _ in range(12):
        out = h([[UC, TBTC], [UC, TGOLD]], state, dry_run=False)
        assert any(o.get("market") == TGOLD and "error" in o for o in out), "the bad market is reported, not raised"
        trades += sum(1 for o in out if "traded" in o)
    book = state["test_market"][TBTC]
    assert trades == len(book) == 5, "5 trades of $30, then the day is full"
    assert all(abs(usd - 30.0) < 1e-6 for _, usd in book), "recorded in dollars"
    assert len(chain.sent) == 5


def test_an_old_day_record_counts_for_every_market():
    now = __import__("time").time()
    pools = {"P_BTC": (int(3_000 * ONE), int(3_000 / BTC * 0.988 * ONE)), "P": (int(2_154.5 * ONE), int(2_010.3 * ONE))}
    h = helper(FakeChain(pools, {TBTC: BTC, TUSTRY: P}), [(TBTC, "P_BTC", "O"), (TUSTRY, "P", "O")])
    out = h([[UC, TBTC], [TUSTRY, UC]], {"test_market": [[now, 149.8]]}, dry_run=True)
    assert len(out) == 2 and all("today" in o.get("held_back", "") for o in out)

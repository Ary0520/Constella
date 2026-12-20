"""A basket that stays away from its mix is an alarm (19-20 Dec 2026: the Treasury Reserve sat 97% in cash for 13 hours, and two
euro baskets for weeks, and nothing said so). Filling slowly is fine; not getting anywhere is not."""
import pytest

from constella_watchdog.checks import check_mix, check_pool

ONE, H = 10 ** 7, 3600
PX = 10_842_216
TOKEN = "CCUGMX7HX6CH6T4XNPALQ7HCVU37RLUNHAYNSAIALTPFHFQVIRIHALBC"


class Chain:
    def __init__(self, reserves=None): self.reserves = reserves
    def read(self, c, fn, *a):
        if fn == "decimals":
            if c == "CBLEND": raise RuntimeError("no such function")
            return 7
        if fn == "asset_price": return {"price": PX}
        if fn == "get_reserves": return self.reserves
        if fn == "token_0": return "CUSDC"
        raise AssertionError(fn)


def sleeves(cash, ustry, blend=15.0):
    """Percent of a $1,000 basket; target 60 / 25 / 15, two points of room."""
    return [("USDC", "CUSDC", 6000, 200, int(cash * 10 * ONE), ONE), ("USTRY", "CUSTRY", 2500, 200, int(ustry * 10 * ONE * ONE / PX), PX),
            ("BLEND", "CBLEND", 1500, 200, int(blend * 10 * ONE), ONE)]


def run(st, now, *w): return check_mix(Chain(), "CVAULT123", sleeves(*w), st, now, 1.0)


def test_a_filled_basket_and_an_empty_one_are_fine():
    assert run({}, 0, 60, 25).ok and run({}, 0, 0, 0, 0).ok


def test_the_real_case_is_an_alarm_after_an_hour_and_clears_when_filled():
    st = {}
    assert run(st, 0, 97.3, 1.7, 1).ok and run(st, 1 * H - 1, 97.3, 1.7, 1).ok
    f = run(st, 1 * H + 1, 97.3, 1.7, 1)
    assert not f.ok and "97%" in f.summary and "60%" in f.summary and "1 h" in f.summary
    assert run(st, 2 * H, 60.1, 24.9).ok and not st["off_target"]


def test_filling_in_steps_is_not_an_alarm_until_it_stops():
    st = {}
    for h, cash in enumerate([97, 94, 90, 85, 80]):
        assert run(st, h * H, cash, 85 - cash if cash < 85 else 0.0, 100 - cash - max(0, 85 - cash)).ok or h == 0
    assert run(st, 4.5 * H, 80, 5, 15).ok
    assert not run(st, 5.1 * H, 80, 5, 15).ok


def test_a_basket_too_small_to_trade_is_not_an_alarm():
    """Found by review: a $5 basket 30 cents off its mix would have cried wolf for ever."""
    small = [("USDC", "CUSDC", 6000, 200, 33 * ONE // 10, ONE), ("USTRY", "CUSTRY", 2500, 200, 95 * ONE * ONE // 100 // PX, PX), ("BLEND", "CBLEND", 1500, 200, 75 * ONE // 100, ONE)]
    st = {}
    for h in (0, 2, 9):
        assert check_mix(Chain(), "CVAULT123", small, st, h * H, 1.0).ok


def test_wobbling_is_not_progress():
    st = {}
    for i in range(14):
        f = run(st, i * 300, 97.0 + (i % 2) * 0.5, 1.0, 2.0)
    assert not f.ok


def test_creeping_is_not_progress_either():
    st = {}
    for i in range(14):
        f = run(st, i * 300, 97.0 - i * 0.02, 1.0 + i * 0.02, 2.0)
    assert not f.ok


def test_a_new_deposit_does_not_restart_the_clock():
    st = {}
    run(st, 0, 80, 5, 15); run(st, 0.9 * H, 95, 2, 3)
    assert not run(st, 1.1 * H, 95, 2, 3).ok


@pytest.mark.parametrize("usdc,other,ok", [(2168, 2000, True), (2125, 2000, True), (2100, 2000, False), (2240, 2000, False), (3040, 7, False)])
def test_a_pool_far_from_fair_value_is_an_alarm(usdc, other, ok):
    f = check_pool(Chain([usdc * ONE, other * ONE, 0]), "USTRY", "CPAIR", TOKEN, "CUSDC", "CORACLE", 200)
    assert f.ok is ok and "USTRY" in f.summary


def test_a_drained_pool_does_not_crash_the_check():
    assert not check_pool(Chain([0, 0, 0]), "EURC", "CPAIR", TOKEN, "CUSDC", "CORACLE", 200).ok


def test_an_almost_empty_faucet_is_an_alarm():
    from constella_watchdog.checks import check_token

    class R:
        def __init__(self, n): self.n = n
        def read(self, *a): return self.n * ONE
    from stellar_sdk import Keypair
    who = Keypair.random().public_key
    assert check_token(R(2080), "faucet", who, TOKEN, 500).ok
    f = check_token(R(80), "faucet", who, TOKEN, 500)
    assert not f.ok and "80" in f.summary


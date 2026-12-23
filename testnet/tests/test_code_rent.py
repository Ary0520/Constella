"""22 Dec 2026: the step-19 basket code was switched on for the shared Cash and Treasury Reserves with 4.6 days of rent left, while
testnet's rent was about 340 times its usual price. The basket tops its code up to 7 days whenever it is used with under 6, so every
deposit and withdrawal tried to pay about 2,900 XLM and was refused. Switching code on now needs 30 days of rent paid first, and
`prepay` pays it in steps one transaction can carry (the keeper's 250 XLM limit, never raised)."""
import inspect
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "services/keeper/src"))
import code_rent as C  # noqa: E402
from constella_keeper.chain import MAX_FOOTPRINT_FEE, TooCostly, code_key  # noqa: E402

D = C.DAY_LEDGERS
NEW, OTHER = b"\x26" * 32, b"\x27" * 32


def test_thirty_days_of_rent_is_the_bar_for_going_live():
    assert C.ACTIVATE_MIN_RENT_DAYS == 30
    assert C.activation_refusal(30.0) is None
    why = C.activation_refusal(29.9)
    assert why and "29.9" in why and "prepay" in why
    assert "not on the network" in C.activation_refusal(None)


def test_switching_on_is_refused_and_nothing_is_sent_when_any_new_code_is_short_of_rent():
    ran = []
    why = C.guarded_activation({"factory": NEW, "Cash Reserve": OTHER}, {NEW: 40.0, OTHER: 4.6}.get, lambda: ran.append(1))
    assert ran == [] and "Cash Reserve" in why and OTHER.hex()[:8] in why


def test_switching_on_goes_ahead_when_every_new_code_is_paid_up():
    ran = []
    assert C.guarded_activation({"factory": NEW, "Cash Reserve": NEW}, {NEW: 31.0}.get, lambda: ran.append(1)) is None
    assert ran == [1]


def test_nothing_waiting_means_nothing_to_check():
    ran = []
    assert C.guarded_activation({}, lambda h: None, lambda: ran.append(1)) is None and ran == [1]


class Ledger:
    """One code entry; extending costs `per_day` XLM per day added; refuses above max_fee like the keeper's Chain."""
    def __init__(self, left_days, per_day):
        self.left, self.per_day, self.sent = left_days, per_day, []

    def days_left(self, _h=None):
        return self.left

    def extend(self, keys, to, max_fee=MAX_FOOTPRINT_FEE):
        cost = self.per_day * max(0, to / D - self.left)
        if cost > min(max_fee, MAX_FOOTPRINT_FEE) / 10_000_000:
            raise TooCostly(f"{cost:.0f} XLM")
        self.left = max(self.left, to / D)
        self.sent.append(cost)
        return {"hash": "h", "fee": int(cost * 10_000_000)}


def test_prepay_reaches_the_target_in_steps_one_transaction_can_carry():
    led = Ledger(8.06, 2930.0)  # live 22 Dec: the basket code at 8 days, about 2,930 XLM a day
    done = C.prepay(led.extend, led.days_left, code_key(NEW), 9.0)
    assert done["days"] >= 9.0 and done["reached"]
    assert led.sent and max(led.sent) <= MAX_FOOTPRINT_FEE / 10_000_000
    assert done["spent_xlm"] == pytest.approx(sum(led.sent), rel=1e-6)


def test_prepay_stops_and_says_why_when_not_even_an_hour_fits():
    led = Ledger(8.0, 10 ** 7)
    done = C.prepay(led.extend, led.days_left, code_key(NEW), 35.0)
    assert not done["reached"] and not led.sent and "one transaction" in done["why"]


def test_prepay_of_paid_up_code_sends_nothing():
    led = Ledger(40.0, 1.0)
    done = C.prepay(led.extend, led.days_left, code_key(NEW), 35.0)
    assert done["reached"] and not led.sent


@pytest.mark.parametrize("script, call", [("vault_wasm.py", "activate_vault_wasm"), ("account_wasm.py", "activate_account_wasm")])
def test_both_upgrade_scripts_switch_code_on_only_through_the_rent_check(script, call):
    import ast
    tree = ast.parse((ROOT / script).read_text())
    # the innermost function that makes the switching-on call
    holders = [f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)
               and any(isinstance(n, ast.Constant) and n.value == call for n in ast.walk(f))]
    inner = min(holders, key=lambda f: len(list(ast.walk(f))))
    assert inner.name != "main", f"{script} calls {call} directly"
    guarded = [c for c in ast.walk(tree) if isinstance(c, ast.Call) and getattr(c.func, "attr", "") == "guarded_activation"]
    assert any(isinstance(a, ast.Name) and a.id == inner.name for c in guarded for a in c.args), \
        f"{script}: {inner.name} (which calls {call}) runs only through guarded_activation"
    assert "prepay" in {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}, f"{script} has no prepay"


def test_prepay_refuses_any_network_but_testnet_for_friendbot_funding():
    with pytest.raises(SystemExit):
        C.fund_from_friendbot("Public Global Stellar Network ; September 2015", object(), 1)


# review, 22 Dec 2026: `prepay --fund 2` read the 2 as the target days.
@pytest.mark.parametrize("argv, want", [
    ([], (C.PREPAY_DAYS, 0)), (["40"], (40.0, 0)), (["--fund", "2"], (C.PREPAY_DAYS, 2)),
    (["--fund", "2", "40"], (40.0, 2)), (["40", "--fund", "3"], (40.0, 3)),
])
def test_prepay_arguments(argv, want):
    assert C.prepay_args(argv) == want


@pytest.mark.parametrize("argv", [["--fund"], ["--fund", "x"], ["40", "50"], ["--bogus"], ["-5"]])
def test_bad_prepay_arguments_are_refused(argv):
    with pytest.raises(SystemExit):
        C.prepay_args(argv)


@pytest.mark.parametrize("script", ["vault_wasm.py", "account_wasm.py"])
def test_both_scripts_read_prepay_arguments_one_way(script):
    src = (ROOT / script).read_text()
    assert "code_rent.prepay_args(sys.argv[2:])" in src and 'sys.argv.index("--fund")' not in src

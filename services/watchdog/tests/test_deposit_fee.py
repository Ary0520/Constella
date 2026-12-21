"""Live 21 Dec 2026: a $5 deposit was refused because storage rent pushed its network fee over what the relayer pays (0.32 >
0.30 XLM), and nothing warned before a person hit it. The watchdog now prices a $1 first-time deposit into each shared basket
every round (a simulation; nothing is sent) and alarms at half the relayer's cap, while there is still time to renew."""
from constella_watchdog.checks import check_deposit_fee
from constella_watchdog.main import deposit_fee_cap, run_checks

V = "CDQJJA6DG3KUEZQRSWIBAEXTVYSZOFZ4WQYP7F5PLZDRTUFWTP6DWBMI"
CAP = 3_000_000


class R:
    def __init__(self, fee=None, fail=False): self.fee, self.fail, self.asked = fee, fail, []
    def read(self, *a):
        raise AssertionError("no other reads in these tests")

    def deposit_fee(self, vault, depositor):
        self.asked.append((vault, depositor))
        if self.fail:
            raise RuntimeError("SorobanRpcErrorResponse")
        return self.fee


def test_a_cheap_deposit_is_fine():
    f = check_deposit_fee(R(162_000), "Treasury Reserve", V, "GFROM", CAP)
    assert f.ok and "0.016" in f.summary


def test_rent_building_up_alarms_well_before_people_are_refused():
    f = check_deposit_fee(R(1_835_000), "Cash Reserve", V, "GFROM", CAP)  # 0.18 XLM: still paid, but over half the cap
    assert not f.ok and "0.18" in f.summary and "0.30" in f.summary
    assert "renew" in f.detail.lower() and "never raise the cap" in f.detail.lower()


def test_the_cap_comes_from_the_relayers_own_setting():
    assert deposit_fee_cap({"RELAYER_FN_MAX_FEE": "redeem:2000000,deposit:3000000,submit:15000000"}) == 3_000_000
    assert deposit_fee_cap({"RELAYER_FN_MAX_FEE": "add_device:30000000", "RELAYER_MAX_FEE_STROOPS": "1000000"}) == 1_000_000
    assert deposit_fee_cap({}) == 1_000_000  # the relayer's own default


def test_one_failed_read_is_not_an_alarm():
    env = {"WATCHDOG_DEPOSIT_FEES": f"Treasury Reserve:{V}", "WATCHDOG_DEPOSIT_FROM": "GFROM"}

    fs = [f for f in run_checks(env, R(fail=True), {}, 0.0) if f.key.startswith("fee:")]
    assert len(fs) == 1 and not fs[0].ok and fs[0].confirm > 1


def test_every_configured_basket_is_priced_from_the_configured_account():
    env = {"WATCHDOG_DEPOSIT_FEES": f"A:{V}, B:{V}", "WATCHDOG_DEPOSIT_FROM": "GFROM", "RELAYER_FN_MAX_FEE": "deposit:3000000"}
    r = R(10_000)
    fs = [f for f in run_checks(env, r, {}, 0.0) if f.key.startswith("fee:")]
    assert [f.key for f in fs] == ["fee:A", "fee:B"] and all(f.ok for f in fs)
    assert r.asked == [(V, "GFROM"), (V, "GFROM")]

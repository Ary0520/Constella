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


# 21 Dec 2026: the alarm fired for the Euro basket (0.174 XLM) and the World Reserve (0.189) when a real signed deposit cost
# 0.080 and 0.095. The simulation was sent by the watchdog's own account, so the depositor signed an auth entry whose expiry
# was left open, and the network priced that signature's nonce as if it lived a month (+0.095 XLM). The app signs for 60
# ledgers, where the nonce costs almost nothing. Price the deposit with the depositor sending it: no nonce, no open expiry.
from constella_watchdog.checks import Reader


class _Sim:
    error = None
    min_resource_fee = 168_000


class _Server:
    def __init__(self):
        self.loaded = []

    def load_account(self, who):
        from stellar_sdk import Account
        self.loaded.append(who)
        return Account(who, 1)

    def simulate_transaction(self, tx):
        self.tx = tx
        return _Sim()


FROM = "GBKNQYLZAZGAJQO3GPPDAWED3TISRVBHVYZUKPFVCRYJZVVMIZ2RL4TK"
SOURCE = "GAD5SR3CYI7KR6I2QDWWMQBKKAFEPD6JMOQ7J2TKFPMN3X7ZRUVYXWUN"


def test_a_deposit_is_priced_with_the_depositor_sending_it():
    r = Reader.__new__(Reader)
    r.server, r.passphrase, r.source = _Server(), "Test SDF Network ; September 2015", SOURCE
    fee = r.deposit_fee("CBGYOPIQ66PRD3XEJ3UD6C6JHMIS2HYQ2HTXKTBJ3GYBC4F6HBGMV3AQ", FROM)
    assert r.server.loaded == [FROM], "the depositor is the transaction's source, so its signature needs no nonce"
    assert r.server.tx.transaction.source.account_id == FROM
    assert fee == 168_100

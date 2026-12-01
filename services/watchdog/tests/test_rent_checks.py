"""The watchdog must notice failing storage renewal early (found 1 Dec 2026: the
keeper silently stopped renewing; the shared basket fell to 7 days and the old
7-day alarm never fired). It checks the vault's CODE lifetime too, and finds
every basket the factories created, not only a fixed list."""
from constella_watchdog.checks import check_vault
from constella_watchdog.main import vaults_to_watch


class FakeAddr:
    """What scval.to_native returns for an address: an object with .address
    (str() of it is a debug repr, not the strkey - the live bug of 1 Dec)."""
    def __init__(self, a): self.address = a
    def __str__(self): return f"<Address {self.address}>"


V = "CD2NXS6SELXXLZLE4AWHG7QWSY3ZQBJZYTDQDR3CI6BS5I6EQVIJK63R"


class R:
    def __init__(self, inst=30.0, code=30.0):
        self.inst, self.code = inst, code

    def read(self, c, fn, *a):
        return {"is_paused": False, "get_sleeves": [],
                "get_config": {"oracle_contract": "CO", "policy_contract": "CP", "registry_contract": "CR"}}[fn]

    def instance_days_left(self, c):
        return self.inst

    def code_days_left(self, c):
        return self.code


def rent(findings):
    return {f.key: f.ok for f in findings if f.key.startswith("rent")}


def test_vault_code_lifetime_is_checked():
    out = rent(check_vault(R(code=9.0), V, {}, 0, 72, 15))
    assert out[f"rent-code:{V}"] is False
    assert rent(check_vault(R(code=25.0), V, {}, 0, 72, 15))[f"rent-code:{V}"] is True


def test_every_factory_basket_is_watched_once():
    counts = {"CF1": 2, "CF2": 1}
    def read(c, fn, *a):
        if fn == "vault_count":
            return counts[c]
        return FakeAddr(f"C{c}V{int(a[0].u32.uint32)}")
    got = vaults_to_watch(read, [V, "CCF1V0"], ["CF1", "CF2"])
    assert got == [V, "CCF1V0", "CCF1V1", "CCF2V0"]


def test_a_factory_that_cannot_count_is_skipped_not_fatal():
    def read(c, fn, *a):
        raise RuntimeError("no vault_count")
    assert vaults_to_watch(read, [V], ["OLD"]) == [V]

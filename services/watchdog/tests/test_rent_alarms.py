"""22 Dec 2026: testnet's live contract storage passed its 7 GB target and rent rose about 340 times; the shared dollar baskets froze
when their code (switched on with 4.6 days of rent) fell under the basket's own 6-day top-up. Nothing warned. Three alarms now:

- a network's live contract storage above 90% of its target (rent rises steeply past the target);
- any of our code, waiting code, or token contract a basket holds with under 10 days of rent (the keeper keeps them above 12);
- the testnet relayer's deposit/redeem caps were raised for the spike (owner, 22 Dec ~23:00 IST): once testnet's storage is back
  under its target, say so, so the caps go back to 0.30 XLM.
"""
from stellar_sdk import xdr

from constella_watchdog import checks as C
from constella_watchdog import main as M

# Live reads, 22 Dec 2026 (CONFIG_SETTING entries: ledger cost V0 and the live-state size window).
TESTNET_COST = "AAAACAAAAAIAAAfQAAYagAAAB9AABIgoAAAAyAADDUAAAADIAAIEAAAAAAAAAAMNAAAAAAAABOIAAAAAAAAA3wAAAAGhO4YA////////vZgAAAAAAAAnEAAAE4g="
TESTNET_WINDOW = ("AAAACAAAAAwAAAAeAAAAAaljHGYAAAABqX2s4AAAAAGprMVMAAAAAanXxm0AAAABqfjK4wAAAAGqMYziAAAAAapXMQ8AAAABqneVMgAAAAGqlVbQAAAAAarkrVwA"
                  "AAABqzc4FQAAAAGrTAqSAAAAAatj02cAAAABq4W+vgAAAAGrwvJ4AAAAAav2zmkAAAABrF7qIgAAAAGsdXu9AAAAAayQ+PoAAAABrKuYpQAAAAGs3RIyAAAA"
                  "Aa0C2o4AAAABrTgl1gAAAAGtaYQRAAAAAa1vBjEAAAABraRTvQAAAAGtzwnkAAAAAa4EyXAAAAABrhs5qAAAAAGuQqep")
MAINNET_COST = "AAAACAAAAAIAAAfQAAYagAAAB9AABIgoAAAAyAADDUAAAADIAAIEAAAAAAAAAAMNAAAAAAAABOIAAAAAAAAA3wAAAACy0F4A////////vZgAAAAAAAAnEAAAE4g="
MAINNET_WINDOW = ("AAAACAAAAAwAAAAeAAAAAGKbFWUAAAAAYqbzcQAAAABisdQBAAAAAGK8F80AAAAAYsRCRQAAAABiynP1AAAAAGLL6b0AAAAAYs0cHQAAAABiz9jNAAAAAGLQs/0A"
                  "AAAAYthHHQAAAABi2x3lAAAAAGLg6mkAAAAAYuemRQAAAABi7sgJAAAAAGL2vIUAAAAAYv8UxQAAAABjBTIpAAAAAGMIz+EAAAAAYwqmxQAAAABjCyqhAAAA"
                  "AGMLxdkAAAAAYwoPyQAAAABjCYm1AAAAAGMKPtEAAAAAYwx5iQAAAABjEPAZAAAAAGMUcnEAAAAAYxkY6QAAAABjISvl")


def test_the_live_storage_size_and_target_are_read_from_the_network_settings():
    live, target = C.state_size_from_entries(TESTNET_COST, TESTNET_WINDOW)
    assert (live, target) == (7_218_571_177, 7_000_000_000), "testnet on 22 Dec: the latest sample, 7.22 GB of a 7 GB target"
    live, target = C.state_size_from_entries(MAINNET_COST, MAINNET_WINDOW)
    assert (live, target) == (1_663_118_309, 3_000_000_000), "mainnet on 22 Dec: 1.66 GB of 3 GB"


def test_storage_near_a_networks_target_is_an_alarm():
    assert not C.check_state_size("testnet", 7_190_000_000, 7_000_000_000).ok
    assert not C.check_state_size("testnet", 6_400_000_000, 7_000_000_000).ok, "91%: rent is about to rise"
    f = C.check_state_size("mainnet", 1_662_000_000, 3_000_000_000)
    assert f.ok and "55" in f.summary and "mainnet" in f.summary and f.key == "state:mainnet"
    assert C.check_state_size("x", 899, 1000).ok and not C.check_state_size("x", 901, 1000).ok


def test_rent_under_ten_days_is_an_alarm_and_missing_is_worse():
    assert not C.check_rent_floor("code 26fbd1e4", 9.9).ok
    assert C.check_rent_floor("code 26fbd1e4", 10.0).ok
    f = C.check_rent_floor("code 26fbd1e4", None)
    assert not f.ok and "ARCHIVED" in f.summary and f.key == "rent-floor:code 26fbd1e4"


def test_the_raised_relayer_caps_are_read_from_its_settings():
    env = {"RELAYER_FN_MAX_FEE": "deposit:600000000,redeem:600000000,add_device:30000000"}
    assert M.relayer_caps(env) == {"deposit": 600_000_000, "redeem": 600_000_000}
    assert M.relayer_caps({"RELAYER_MAX_FEE_STROOPS": "3000000"}) == {"deposit": 3_000_000, "redeem": 3_000_000}


def test_raised_caps_while_rent_is_high_are_noted_not_alarmed():
    f = C.check_cap_revert("testnet", 7_190_000_000, 7_000_000_000, {"deposit": 600_000_000, "redeem": 600_000_000}, 3_000_000)
    assert f.ok and "raised" in f.summary


def test_raised_caps_once_rent_is_normal_again_are_an_alarm_to_put_them_back():
    f = C.check_cap_revert("testnet", 6_500_000_000, 7_000_000_000, {"deposit": 600_000_000, "redeem": 3_000_000}, 3_000_000)
    assert not f.ok
    assert "testnet rent is normal again: put the relayer deposit/redeem caps back to 0.30 XLM" in f.summary
    assert "deposit" in f.detail and "60" in f.detail


def test_normal_caps_are_fine_whatever_the_rent():
    for live in (6_500_000_000, 7_190_000_000):
        assert C.check_cap_revert("testnet", live, 7_000_000_000, {"deposit": 3_000_000, "redeem": 3_000_000}, 3_000_000).ok


class Reader:
    """The reads run_checks makes for the new alarms; anything else is a test failure."""
    def __init__(self, sizes, code_days, instance_days, reads):
        self.sizes, self.code, self.inst, self.reads = sizes, code_days, instance_days, reads

    def state_size(self, rpc_url=None):
        return self.sizes[rpc_url]

    def code_hash_days_left(self, h):
        return self.code.get(h)

    def instance_days_left(self, c):
        return self.inst.get(c)

    def code_days_left(self, c):
        return self.inst.get(c)

    def read(self, c, fn, *a):
        if (c, fn) in self.reads:
            return self.reads[(c, fn)]
        raise RuntimeError(f"{fn} not on {c}")


NEXT, NOW, ACCOUNT_CODE = b"\x01" * 32, b"\x02" * 32, b"\x03" * 32


def run(env, reader):
    return {f.key: f for f in M.run_checks({"CONSTELLA_RPC_URL": "own", "WATCHDOG_NETWORK": "testnet", **env}, reader, {}, 0.0)}


def test_run_checks_watches_both_networks_waiting_code_and_the_cap():
    reads = {("F", "get_pending_vault_wasm"): {"wasm_hash": NEXT}, ("F", "get_settings"): {"vault_wasm_hash": NOW},
             ("AF", "get_pending_account_wasm"): None, ("AF", "get_settings"): {"account_wasm_hash": ACCOUNT_CODE}}
    r = Reader({"own": (6_200_000_000, 7_000_000_000), "https://main": (1_662_000_000, 3_000_000_000)},
               {NEXT: 4.6, NOW: 15.0, ACCOUNT_CODE: 40.0}, {"VERIFIER": 50.0}, reads)
    got = run({"WATCHDOG_STATE_RPCS": "testnet=own,mainnet=https://main", "WATCHDOG_RENT_FACTORIES": "F,AF",
               "WATCHDOG_RENT_CONTRACTS": "VERIFIER", "RELAYER_FN_MAX_FEE": "deposit:600000000,redeem:600000000"}, r)
    assert got["state:testnet"].ok and got["state:mainnet"].ok
    assert not got[f"rent-floor:code {NEXT.hex()[:8]}"].ok, "code waiting to go live with 4.6 days"
    assert got[f"rent-floor:code {NOW.hex()[:8]}"].ok and got[f"rent-floor:code {ACCOUNT_CODE.hex()[:8]}"].ok
    assert got["rent-floor:VERIFIER instance"].ok
    assert not got["relayer-cap:revert"].ok, "testnet back under its target with the caps still raised"


def test_by_default_the_watchdog_watches_its_own_network_only():
    r = Reader({"own": (7_190_000_000, 7_000_000_000)}, {}, {}, {})
    got = run({}, r)
    assert not got["state:testnet"].ok and "relayer-cap:revert" in got and got["relayer-cap:revert"].ok


def test_an_unreadable_network_is_reported_not_raised():
    class Down(Reader):
        def state_size(self, rpc_url=None):
            raise RuntimeError("timeout")
    got = run({}, Down({}, {}, {}, {}))
    assert not got["state:testnet"].ok and got["state:testnet"].confirm > 1


def test_a_baskets_token_contracts_are_watched():
    reads = {("V", "get_sleeves"): [{"contract_address": "TGOLD", "sleeve_type": 1}, {"contract_address": "POOL", "sleeve_type": 4}]}
    r = Reader({"own": (1, 10)}, {}, {"TGOLD": 5.8, "POOL": 120.0}, reads)
    got = run({"WATCHDOG_RENT_TOKENS_OF": "V"}, r)
    assert not got["rent-floor:TGOLD instance"].ok, "test gold's token contract at 5.8 days: its own top-up charges users"
    assert "rent-floor:POOL instance" not in got, "a lending pool is Blend's, kept on Blend's own rule"


def test_state_size_reads_both_settings_in_one_request():
    class Server:
        def __init__(self):
            self.calls = []

        def get_ledger_entries(self, keys):
            self.calls.append(keys)
            ids = [k.config_setting.config_setting_id for k in keys]
            assert ids == [xdr.ConfigSettingID.CONFIG_SETTING_CONTRACT_LEDGER_COST_V0,
                           xdr.ConfigSettingID.CONFIG_SETTING_LIVE_SOROBAN_STATE_SIZE_WINDOW]

            class E:
                def __init__(self, x):
                    self.xdr = x

            class R:
                entries = [E(MAINNET_COST), E(MAINNET_WINDOW)]
            return R()
    s = Server()
    live, target = C.state_size(s)
    assert target == 3_000_000_000 and len(s.calls) == 1

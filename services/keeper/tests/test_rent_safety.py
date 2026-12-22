"""22 Dec 2026: testnet's live contract storage passed its 7 GB target and rent rose about 340 times (one more day for our
89.7 KB basket code: about 2,900 XLM). The shared Cash and Treasury Reserves had just been switched to new code that had only
4.6 days of rent left. The basket tops its code up to 7 days whenever it is used with under 6 left, so every deposit and
withdrawal tried to pay that top-up and was refused: the baskets froze. Three gaps let it happen, and these tests close them:

1. the keeper renewed only code already in use, never code waiting to be switched on;
2. it never renewed shared things other contracts top up on a user's account (the test-token contracts' instances, the price
   entries a deposit reads), and when not even its minimum renewal fit in one transaction it gave up instead of stepping;
3. nothing bounded what it spends on rent in a day, or kept back what it needs for its own transactions.
"""
import pytest
from stellar_sdk import Address, Keypair, StrKey, scval, xdr

from constella_keeper import main as K
from constella_keeper.chain import TooCostly, code_key, data_key, enum_key, instance_key, scalar_addr

V, F, P, O, R = (StrKey.encode_contract(bytes([i]) * 32) for i in (1, 2, 3, 4, 5))
USDC, TGOLD = (StrKey.encode_contract(bytes([i]) * 32) for i in (6, 7))
ACTIVE, PENDING, FACTORY_NEXT, FACTORY_NOW = (bytes([i]) * 32 for i in (11, 12, 13, 14))
LATEST = 1000
D = K.DAY_LEDGERS


def days(n: float) -> int:
    return LATEST + int(n * D)


class Net:
    """A small network: one basket V (USDC + gold), its factory F. live_until in days from now; 200 days for anything unlisted.
    extend() prices each key at `per_day` XLM per day it adds (default 0.01) and refuses above `max_fee` like Chain does."""

    def __init__(self, left=None, per_day=None, pending=True, wasm_of=None):
        self.left, self.per_day, self.pending = dict(left or {}), dict(per_day or {}), pending
        self.wasm_of = wasm_of or {}
        self.sent, self.reads = [], []

    # reads
    def read(self, c, fn, *a):
        self.reads.append((c, fn))
        if fn == "get_config":
            return {"policy_contract": Address(P), "oracle_contract": Address(O), "registry_contract": Address(R),
                    "numeraire": Address(USDC)}
        if fn == "get_sleeves":
            return [{"contract_address": Address(USDC), "sleeve_type": 0}, {"contract_address": Address(TGOLD), "sleeve_type": 1}]
        if fn == "get_pending_upgrade" and c == V:
            return {"wasm_hash": PENDING, "executable_at": 1} if self.pending else None
        if fn == "get_pending_vault_wasm" and c == F:
            return {"wasm_hash": FACTORY_NEXT, "effective_at": 1} if self.pending else None
        if fn == "get_settings" and c == F:
            return {"vault_wasm_hash": FACTORY_NOW}
        raise K.ChainError(f"{fn} not on {c[:4]}")

    def try_read(self, c, fn, *a):
        try:
            return self.read(c, fn, *a)
        except K.ChainError:
            return None

    def latest_ledger(self):
        return LATEST

    def live_until(self, keys):
        out = {}
        for k in keys:
            x = k.to_xdr()
            out[x] = (days(self.left.get(x, 200)), x)
        return out

    def wasm_hash(self, entry):
        # the token contracts are built in (no code of their own); our contracts run ACTIVE unless told otherwise
        k = xdr.LedgerKey.from_xdr(entry)
        cid = StrKey.encode_contract(k.contract_data.contract.contract_id.contract_id.hash)
        if cid in (USDC, TGOLD):
            return None
        return self.wasm_of.get(cid, ACTIVE)

    # writes
    def extend(self, keys, to, max_fee=None):
        cost = 0
        for k in keys:
            x = k.to_xdr()
            now = days(self.left.get(x, 200)) - LATEST
            cost += self.per_day.get(x, 0.01) * max(0, to - now) / D
        limit = (max_fee if max_fee is not None else K.MAX_FOOTPRINT_FEE) / 10_000_000
        if cost > limit:
            raise TooCostly(f"would cost {cost:.1f} XLM, over {limit:.1f}")
        for k in keys:
            self.left[k.to_xdr()] = max(self.left.get(k.to_xdr(), 200), to / D)
        self.sent.append(([k.to_xdr() for k in keys], to, cost))
        return {"hash": "h", "fee": int(cost * 10_000_000)}

    def restore(self, keys):
        return {"hash": "r"}


def extended(net):
    return {x for xs, _, _ in net.sent for x in xs}


# ---------------------------------------------------------------- 1. code waiting to be switched on
def test_code_waiting_to_be_switched_on_is_renewed_before_it_goes_live():
    low = {code_key(h).to_xdr(): 4.6 for h in (PENDING, FACTORY_NEXT, FACTORY_NOW)}
    net = Net(left=low)
    out = K.renew_storage(net, [V], {}, K.TTL_MIN_DAYS, K.TTL_EXTEND_DAYS, False, upgradable=[V], factories=[F])
    assert set(low) <= extended(net), "pending basket code, the factory's next code and its current code are all renewed"
    assert out["waiting_code"] == 3


def test_without_pending_code_nothing_extra_is_renewed():
    net = Net(pending=False)
    K.renew_storage(net, [V], {}, K.TTL_MIN_DAYS, K.TTL_EXTEND_DAYS, False, upgradable=[V], factories=[F])
    assert code_key(PENDING).to_xdr() not in extended(net)


def test_waiting_code_is_looked_up_at_most_once_an_hour():
    net, state = Net(), {}
    K.renew_storage(net, [V], state, 35, 60, False, upgradable=[V], factories=[F], now=10_000.0)
    first = len([r for r in net.reads if r[1].startswith("get_pending")])
    K.renew_storage(net, [V], state, 35, 60, False, upgradable=[V], factories=[F], now=10_000.0 + 1800)
    assert len([r for r in net.reads if r[1].startswith("get_pending")]) == first, "cached for an hour"
    K.renew_storage(net, [V], state, 35, 60, False, upgradable=[V], factories=[F], now=10_000.0 + 3601)
    assert len([r for r in net.reads if r[1].startswith("get_pending")]) == 2 * first


# ---------------------------------------------------------------- 2. what other contracts top up on a user's account
def test_the_token_contracts_a_basket_holds_are_kept_alive():
    gold = instance_key(TGOLD).to_xdr()
    net = Net(left={gold: 5.8})  # live 22 Dec: test gold's token contract at 5.8 days; it tops itself up under 6, on the user
    out = K.renew_storage(net, [V], {}, K.TTL_MIN_DAYS, K.TTL_EXTEND_DAYS, False)
    assert gold in extended(net)
    to = next(t for xs, t, _ in net.sent if gold in xs)
    assert to == K.TOUCHED_EXTEND_DAYS * D
    assert out["touched_due"] >= 1


def test_built_in_token_contracts_have_no_code_to_renew_and_do_not_break_renewal():
    net = Net(left={code_key(ACTIVE).to_xdr(): 3})
    K.renew_storage(net, [V], {}, K.TTL_MIN_DAYS, K.TTL_EXTEND_DAYS, False)
    assert code_key(ACTIVE).to_xdr() in extended(net), "our code is still renewed when token instances are in the set"


def test_token_instances_above_the_touched_floor_are_left_alone():
    gold = instance_key(TGOLD).to_xdr()
    net = Net(left={gold: K.TOUCHED_MIN_DAYS + 1})
    K.renew_storage(net, [V], {}, K.TTL_MIN_DAYS, K.TTL_EXTEND_DAYS, False)
    assert gold not in extended(net)


PROBE = Keypair.from_raw_ed25519_seed(b"\x01" * 32).public_key
REDSTONE = StrKey.encode_contract(b"\x21" * 32)


def footprint():
    """A deposit's footprint, as the simulation returns it (live 22 Dec, World Reserve)."""
    temp = xdr.LedgerKey(type=xdr.LedgerEntryType.CONTRACT_DATA, contract_data=xdr.LedgerKeyContractData(
        contract=Address(REDSTONE).to_xdr_sc_address(), key=scval.to_uint64(1797956100000),
        durability=xdr.ContractDataDurability.TEMPORARY))
    price = data_key(REDSTONE, scval.to_symbol("CETES"))
    mine = data_key(V, enum_key("Balance", scalar_addr(PROBE)))
    acct = xdr.LedgerKey(type=xdr.LedgerEntryType.ACCOUNT,
                         account=xdr.LedgerKeyAccount(account_id=Keypair.from_public_key(PROBE).xdr_account_id()))
    return [temp, price, mine, acct, code_key(ACTIVE), instance_key(REDSTONE)]


def test_a_deposits_footprint_keeps_only_shared_persistent_entries():
    kept = {k.to_xdr() for k in K.shared_in_footprint(footprint(), PROBE)}
    assert data_key(REDSTONE, scval.to_symbol("CETES")).to_xdr() in kept, "the price entry a deposit reads"
    assert code_key(ACTIVE).to_xdr() in kept and instance_key(REDSTONE).to_xdr() in kept
    assert len(kept) == 3, "no temporary entry, nothing of the probe's own, no classic account entry"


class Probed(Net):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.probes = 0

    def deposit_footprint(self, vault, probe):
        self.probes += 1
        return footprint()


def test_the_price_entry_a_deposit_reads_is_renewed_through_the_probe():
    price = data_key(REDSTONE, scval.to_symbol("CETES")).to_xdr()
    net, state = Probed(left={price: 2.1}), {}
    out = K.renew_storage(net, [V], state, 35, 60, False, probe=PROBE, probe_vaults=[V], now=50_000.0)
    assert price in extended(net) and out["touched_due"] >= 1
    K.renew_storage(net, [V], state, 35, 60, False, probe=PROBE, probe_vaults=[V], now=50_000.0 + 3600)
    assert net.probes == 1, "the deposit is simulated again only every few hours"
    K.renew_storage(net, [V], state, 35, 60, False, probe=PROBE, probe_vaults=[V], now=50_000.0 + K.PROBE_EVERY_S + 1)
    assert net.probes == 2


def test_a_failed_probe_keeps_the_last_footprint_and_renews_the_rest():
    class Broken(Net):
        def deposit_footprint(self, vault, probe):
            raise K.ChainError("busy")
    price = data_key(REDSTONE, scval.to_symbol("CETES")).to_xdr()
    state = {"probe": {V: {"at": 0, "keys": [price]}}}
    net = Broken(left={price: 2.1})
    K.renew_storage(net, [V], state, 35, 60, False, probe=PROBE, probe_vaults=[V], now=10 ** 9)
    assert price in extended(net)


# ---------------------------------------------------------------- stepping when not even the minimum fits
def test_when_not_even_the_minimum_fits_the_keeper_steps_instead_of_giving_up(monkeypatch):
    big = code_key(b"\x09" * 32)
    net = Net(left={big.to_xdr(): 8}, per_day={big.to_xdr(): 2900.0})  # testnet, 22 Dec: about 2,900 XLM a day
    logs = []
    monkeypatch.setattr(K, "log", lambda **kw: logs.append(kw))
    out = K.renew_keys(net, {big.to_xdr(): (days(8), None)}, LATEST, 35, 60)
    assert net.sent, "it paid for what one transaction can carry"
    assert all(cost <= K.MAX_RENEW_FEE_XLM for _, _, cost in net.sent)
    assert 8 * D < net.left[big.to_xdr()] * D < 35 * D
    assert out["failed"] == 0 and out["stepped"] == 1


def test_when_not_even_an_hour_fits_it_says_so_clearly(monkeypatch):
    big = code_key(b"\x09" * 32)
    net = Net(left={big.to_xdr(): 8}, per_day={big.to_xdr(): 10 ** 6})
    logs = []
    monkeypatch.setattr(K, "log", lambda **kw: logs.append(kw))
    out = K.renew_keys(net, {big.to_xdr(): (days(8), None)}, LATEST, 35, 60)
    assert not net.sent and out["failed"] == 1
    said = [x for x in logs if x.get("action") == "rent-unaffordable"]
    assert said and said[0]["days_left"] == pytest.approx(8, abs=0.01) and "code" in said[0]["entry"]


# ---------------------------------------------------------------- 3. a daily budget and a reserve
def test_the_budget_is_what_is_left_today_and_never_the_reserve():
    book = [[0.0, 900.0], [80_000.0, 300.0]]
    b = K.RentBudget(book, now=90_000.0, per_day_xlm=1000, balance_xlm=None, reserve_xlm=50)
    assert book == [[80_000.0, 300.0]], "a spend older than a day no longer counts"
    assert b.max_fee() == K.MAX_FOOTPRINT_FEE, "700 left today: one transaction's own limit binds"
    b2 = K.RentBudget([[80_000.0, 900.0]], now=90_000.0, per_day_xlm=1000, balance_xlm=None, reserve_xlm=50)
    assert b2.max_fee() == 100 * 10_000_000
    b3 = K.RentBudget([], now=0.0, per_day_xlm=1000, balance_xlm=80, reserve_xlm=50)
    assert b3.max_fee() == 30 * 10_000_000, "never into the reserve the keeper needs for its own transactions"
    b4 = K.RentBudget([], now=0.0, per_day_xlm=1000, balance_xlm=20, reserve_xlm=50)
    assert b4.max_fee() == 0
    b3.spend(10 * 10_000_000)
    assert b3.max_fee() == 20 * 10_000_000 and b3.book[-1] == [0.0, 10.0]


def test_renewal_stops_at_the_days_budget_and_says_so(monkeypatch):
    keys = [code_key(bytes([40 + i]) * 32) for i in range(3)]
    left = {k.to_xdr(): 5 + i for i, k in enumerate(keys)}
    net = Net(left=left, per_day={k.to_xdr(): 4.0 for k in keys})  # 4 XLM a day: to 60 days is about 220 XLM each
    logs = []
    monkeypatch.setattr(K, "log", lambda **kw: logs.append(kw))
    budget = K.RentBudget([], now=0.0, per_day_xlm=300, balance_xlm=None, reserve_xlm=0)
    out = K.renew_keys(net, {x: (days(d), None) for x, d in left.items()}, LATEST, 35, 60, budget=budget)
    assert sum(cost for _, _, cost in net.sent) <= 300 + 1e-6
    assert any(x.get("action") == "rent-budget-used" for x in logs)
    assert out["deferred"] >= 1


def test_the_entry_closest_to_expiry_is_renewed_first():
    keys = [code_key(bytes([60 + i]) * 32) for i in range(2)]
    later, sooner = keys[0].to_xdr(), keys[1].to_xdr()
    net = Net(left={later: 20, sooner: 3}, per_day={later: 4.0, sooner: 4.0})
    budget = K.RentBudget([], now=0.0, per_day_xlm=230, balance_xlm=None, reserve_xlm=0)
    K.renew_keys(net, {later: (days(20), None), sooner: (days(3), None)}, LATEST, 35, 60, budget=budget)
    assert net.sent[0][0] == [sooner]


def test_spending_is_recorded_in_the_keepers_state():
    big = code_key(b"\x0a" * 32)
    net = Net(left={big.to_xdr(): 10}, per_day={big.to_xdr(): 1.0})
    state = {}
    budget = K.RentBudget(state.setdefault("rent_spend", []), now=5.0, per_day_xlm=500, balance_xlm=1000, reserve_xlm=50)
    K.renew_keys(net, {big.to_xdr(): (days(10), None)}, LATEST, 35, 60, budget=budget)
    assert state["rent_spend"] and state["rent_spend"][0][1] == pytest.approx(50.0, rel=0.01)


def test_the_budget_comes_from_the_environment():
    b = K.budget_from_env({"KEEPER_RENT_BUDGET_XLM_PER_DAY": "4000", "KEEPER_RENT_RESERVE_XLM": "500"}, {}, 0.0, 10_000.0)
    assert b.per_day == 4000 and b.reserve == 500
    d = K.budget_from_env({}, {}, 0.0, None)
    assert d.per_day == K.RENT_BUDGET_XLM_PER_DAY and d.reserve == K.RENT_RESERVE_XLM


# ---------------------------------------------------------------- the chain side
def test_a_renewal_never_carries_more_than_one_transactions_limit(monkeypatch):
    from constella_keeper.chain import Chain
    seen = []
    monkeypatch.setattr(Chain, "_footprint", lambda self, what, op, data, max_fee=None: seen.append(max_fee) or {"hash": "h"})
    c = Chain.__new__(Chain)
    c.extend([code_key(ACTIVE)], 100, max_fee=10 ** 12)
    c.extend([code_key(ACTIVE)], 100, max_fee=5 * 10_000_000)
    c.extend([code_key(ACTIVE)], 100)
    assert seen == [K.MAX_FOOTPRINT_FEE, 5 * 10_000_000, K.MAX_FOOTPRINT_FEE]


def instance_entry(executable: xdr.ContractExecutable) -> str:
    inst = xdr.SCContractInstance(executable=executable, storage=None)
    return xdr.LedgerEntryData(type=xdr.LedgerEntryType.CONTRACT_DATA, contract_data=xdr.ContractDataEntry(
        ext=xdr.ExtensionPoint(0), contract=Address(TGOLD).to_xdr_sc_address(),
        key=xdr.SCVal(xdr.SCValType.SCV_LEDGER_KEY_CONTRACT_INSTANCE), durability=xdr.ContractDataDurability.PERSISTENT,
        val=xdr.SCVal(xdr.SCValType.SCV_CONTRACT_INSTANCE, instance=inst))).to_xdr()


def test_a_built_in_token_instance_has_no_code_and_ours_does():
    from constella_keeper.chain import Chain
    sac = instance_entry(xdr.ContractExecutable(xdr.ContractExecutableType.CONTRACT_EXECUTABLE_STELLAR_ASSET))
    ours = instance_entry(xdr.ContractExecutable(xdr.ContractExecutableType.CONTRACT_EXECUTABLE_WASM, wasm_hash=xdr.Hash(ACTIVE)))
    assert Chain.wasm_hash(None, sac) is None
    assert Chain.wasm_hash(None, ours) == ACTIVE


def test_our_own_entries_found_by_the_probe_keep_our_longer_rule():
    class OwnProbe(Net):
        def deposit_footprint(self, vault, probe):
            return [instance_key(V), code_key(ACTIVE)]
    net = OwnProbe(left={instance_key(V).to_xdr(): 5, code_key(ACTIVE).to_xdr(): 5})
    K.renew_storage(net, [V], {}, K.TTL_MIN_DAYS, K.TTL_EXTEND_DAYS, False, probe=PROBE, probe_vaults=[V], now=1.0)
    tos = {x: t for xs, t, _ in net.sent for x in xs}
    assert tos[instance_key(V).to_xdr()] == K.TTL_EXTEND_DAYS * D and tos[code_key(ACTIVE).to_xdr()] == K.TTL_EXTEND_DAYS * D


# ---------------------------------------------------------------- review, 22 Dec: new reads must not take the rent pass down
def test_a_network_error_looking_up_waiting_code_keeps_the_last_answer_and_renews_the_rest():
    class Flaky(Net):
        def try_read(self, c, fn, *a):
            raise ConnectionError("rpc reset")  # not a ChainError: try_read does not swallow it
    supply = data_key(V, enum_key("TotalSupply")).to_xdr()
    state = {"waiting_code": {"at": 0, "hashes": [PENDING.hex()]}}
    net = Flaky(left={supply: 3, code_key(PENDING).to_xdr(): 4})
    out = K.renew_storage(net, [V], state, 35, 60, False, upgradable=[V], factories=[F], now=10 ** 6)
    assert supply in extended(net) and code_key(PENDING).to_xdr() in extended(net), "the last known waiting code is still renewed"
    assert state["waiting_code"]["hashes"] == [PENDING.hex()] and out["waiting_code"] == 1


def test_an_entry_held_by_an_account_is_described_without_crashing():
    k = xdr.LedgerKey(type=xdr.LedgerEntryType.CONTRACT_DATA, contract_data=xdr.LedgerKeyContractData(
        contract=Address(PROBE).to_xdr_sc_address(), key=scval.to_symbol("X"), durability=xdr.ContractDataDurability.PERSISTENT))
    assert PROBE[:8] in K.describe(k.to_xdr())


# ---------------------------------------------------------------- independent review, 22 Dec night
class Archive(Net):
    """Restoring costs `restore_xlm` per key; refuses above max_fee (default: one transaction's limit) like Chain does."""
    def __init__(self, restore_xlm=1.0, **kw):
        super().__init__(**kw)
        self.restore_xlm, self.restored = restore_xlm, []

    def restore(self, keys, max_fee=K.MAX_FOOTPRINT_FEE):
        cost = self.restore_xlm * len(keys)
        if cost > min(max_fee, K.MAX_FOOTPRINT_FEE) / 10_000_000:
            raise TooCostly(f"restore would cost {cost:.0f} XLM")
        for k in keys:
            self.left[k.to_xdr()] = 0.5
            self.restored.append(k.to_xdr())
        return {"hash": "r", "fee": int(cost * 10_000_000)}


def test_a_restore_is_paid_from_the_same_budget_and_booked():
    gone = code_key(b"\x0b" * 32).to_xdr()
    net = Archive(restore_xlm=40.0, left={gone: -1})
    state = {}
    budget = K.RentBudget(state.setdefault("rent_spend", []), now=1.0, per_day_xlm=1000, balance_xlm=None, reserve_xlm=0)
    out = K.renew_keys(net, {gone: (days(-1), None)}, LATEST, 35, 60, budget=budget)
    assert net.restored == [gone] and out["restored"] == 1
    assert state["rent_spend"][0][1] == pytest.approx(40.0), "the restore is booked against today's budget"


def test_a_restore_over_the_limit_or_the_budget_is_deferred_and_said(monkeypatch):
    logs = []
    monkeypatch.setattr(K, "log", lambda **kw: logs.append(kw))
    gone = code_key(b"\x0c" * 32).to_xdr()
    big = Archive(restore_xlm=300.0, left={gone: -1})  # over one transaction's 250 XLM even with no budget
    out = K.renew_keys(big, {gone: (days(-1), None)}, LATEST, 35, 60)
    assert big.restored == [] and out["deferred"] == 1 and out["failed"] == 0
    assert any(x.get("action") == "rent-restore-deferred" for x in logs)
    poor = Archive(restore_xlm=40.0, left={gone: -1})
    budget = K.RentBudget([], now=1.0, per_day_xlm=30, balance_xlm=None, reserve_xlm=0)
    out = K.renew_keys(poor, {gone: (days(-1), None)}, LATEST, 35, 60, budget=budget)
    assert poor.restored == [] and out["deferred"] == 1


def test_a_restore_never_carries_more_than_one_transactions_limit(monkeypatch):
    from constella_keeper.chain import Chain
    seen = []
    monkeypatch.setattr(Chain, "_footprint", lambda self, what, op, data, max_fee=None: seen.append((what, max_fee)) or {"hash": "h"})
    c = Chain.__new__(Chain)
    c.restore([code_key(ACTIVE)])
    c.restore([code_key(ACTIVE)], max_fee=10 ** 12)
    c.restore([code_key(ACTIVE)], max_fee=7 * 10_000_000)
    assert seen == [("restore", K.MAX_FOOTPRINT_FEE), ("restore", K.MAX_FOOTPRINT_FEE), ("restore", 7 * 10_000_000)]


def test_one_failed_send_does_not_stop_the_rest_of_the_renewal(monkeypatch):
    logs = []
    monkeypatch.setattr(K, "log", lambda **kw: logs.append(kw))
    first, second = code_key(b"\x0d" * 32).to_xdr(), code_key(b"\x0e" * 32).to_xdr()

    class Busy(Net):
        def extend(self, keys, to, max_fee=None):
            if keys[0].to_xdr() == first and to < 60 * D:  # its stepped send is rejected by the network
                raise K.ChainError("extend not accepted: TRY_AGAIN_LATER")
            return super().extend(keys, to, max_fee)
    net = Busy(left={first: 3, second: 4}, per_day={first: 10.0, second: 1.0})  # first: 60 days won't fit, so it steps
    out = K.renew_keys(net, {first: (days(3), None), second: (days(4), None)}, LATEST, 35, 60)
    assert second in extended(net), "the next entry is still renewed"
    assert out["failed"] == 1 and any(x.get("action") == "extend-error" and "TRY_AGAIN_LATER" in x.get("reason", "") for x in logs)

"""Live 21 Dec 2026: a $5 deposit into the shared Cash Reserve cost 0.32 XLM, over the relayer's 0.30 cap, and was refused
(FEE_TOO_HIGH). Three entries every deposit writes were never renewed by the keeper: the basket's total supply, its price
history, and its own USDC balance inside the USDC contract. They sat at 13 days, and the basket code tops an entry up to
30 days when it is under 29, so the depositor paid 17 days of rent on all of them (about 0.25 XLM on testnet). The same
deposit into the Treasury Reserve, whose entries were fresher, cost 0.05. The keeper renews them now, so a depositor pays
only for their own share balance."""
from stellar_sdk import Address, StrKey, scval

from constella_keeper import main as K
from constella_keeper.chain import data_key, enum_key, scalar_addr

V, P, O, R = (StrKey.encode_contract(bytes([i]) * 32) for i in (1, 2, 3, 4))
USDC, USTRY, POOL = (StrKey.encode_contract(bytes([i]) * 32) for i in (5, 6, 7))


KIND = {USDC: 0, USTRY: 1, POOL: 4}  # POOL is the Blend pool behind the lending holding


class Net:
    def __init__(self, sleeves=(USDC, USTRY, POOL), fail_sleeves=False):
        self.sleeves, self.fail = sleeves, fail_sleeves

    def read(self, c, fn, *a):
        if fn == "get_config":
            return {"policy_contract": Address(P), "oracle_contract": Address(O), "registry_contract": Address(R),
                    "numeraire": Address(USDC)}
        if fn == "get_sleeves":
            if self.fail:
                raise RuntimeError("rpc busy")
            return [{"contract_address": Address(s), "sleeve_type": KIND[s]} for s in self.sleeves]
        raise AssertionError(fn)


def xdrs(keys):
    return {k.to_xdr() for k in keys}


def test_every_shared_entry_a_deposit_writes_is_renewed():
    got = xdrs(K.rent_keys(Net(), V, {}))
    want = [data_key(V, enum_key("TotalSupply")), data_key(V, enum_key("NavHistory"))]
    want += [data_key(t, enum_key("Balance", scalar_addr(V))) for t in (USDC, USTRY)]
    assert xdrs(want) <= got
    assert data_key(POOL, enum_key("Balance", scalar_addr(V))).to_xdr() not in got, "a Blend pool has no token balance to renew"


def test_holders_own_balances_are_not_the_keepers_to_renew():
    got = K.rent_keys(Net(), V, {})
    other = StrKey.encode_contract(b"\x09" * 32)
    assert data_key(V, enum_key("Balance", scalar_addr(other))).to_xdr() not in xdrs(got)


def test_a_failed_holdings_read_still_renews_everything_else():
    got = xdrs(K.rent_keys(Net(fail_sleeves=True), V, {}))
    assert data_key(V, enum_key("TotalSupply")).to_xdr() in got
    assert K.instance_key(V).to_xdr() in got


# Live 21 Dec 2026, after the fix above: a $1 deposit into the Cash Reserve still paid 0.174 XLM of rent (0.176 in all).
# The transaction's own record showed why: Blend extended the basket's lending position by 30.9 days. Blend v2 tops a
# position up to 120 days whenever it is read with under 100 days left, and the deposit reads it to value the basket.
# The keeper renewed only under 35 days, so it never got ahead of Blend's rule. Blend entries now stay above 110 days.

def blend(v=V):
    return [K.instance_key(POOL), data_key(POOL, enum_key("Positions", scalar_addr(v))),
            data_key(POOL, enum_key("ResConfig", scalar_addr(USDC))), data_key(POOL, enum_key("ResData", scalar_addr(USDC)))]


def test_the_blend_entries_a_deposit_reads_are_known():
    assert xdrs(K.blend_keys(Net(), V)) == xdrs(blend())
    assert K.blend_keys(Net(sleeves=(USDC, USTRY)), V) == [], "no lending holding, nothing in Blend"


class Ledger:
    """live_until per key, in days from now (ledger 1000)."""
    def __init__(self, days):
        self.days, self.extended = days, []

    def latest_ledger(self):
        return 1000

    def live_until(self, keys):
        return {k.to_xdr(): (1000 + int(self.days.get(k.to_xdr(), 200) * K.DAY_LEDGERS), None) for k in keys}

    def extend(self, keys, to):
        self.extended.append(([k.to_xdr() for k in keys], to))
        return {"hash": "h"}

    def wasm_hash(self, _):
        return b"\x00" * 32

    def read(self, c, fn, *a):
        return Net().read(c, fn, *a)


def test_blend_entries_are_kept_above_blends_own_threshold():
    pos = data_key(POOL, enum_key("Positions", scalar_addr(V))).to_xdr()
    supply = data_key(V, enum_key("TotalSupply")).to_xdr()
    led = Ledger({pos: 90, supply: 50})  # 90 days: under Blend's 100, above our 35
    out = K.renew_storage(led, [V], {}, K.TTL_MIN_DAYS, K.TTL_EXTEND_DAYS, False)
    done = {x: to for xs, to in led.extended for x in xs}
    assert done.get(pos) == K.BLEND_EXTEND_DAYS * K.DAY_LEDGERS, "the position goes to 130 days before Blend charges a user"
    assert supply not in done, "our own entries keep their 35-day rule"
    assert K.BLEND_MIN_DAYS > 100 and out["blend_due"] >= 1


def test_blend_entries_well_above_the_threshold_are_left_alone():
    led = Ledger({k.to_xdr(): 125 for k in blend()})
    K.renew_storage(led, [V], {}, K.TTL_MIN_DAYS, K.TTL_EXTEND_DAYS, False)
    assert not any(x in {k.to_xdr() for k in blend()} for xs, _ in led.extended for x in xs)


# Live 21 Dec 2026, after stack 2's release: renewal failed for every entry ("ConversionError: 'L' format ...") because one
# transaction extending three new code entries (the 89.7 KB basket code from 6.9 to 60 days alone: 427 XLM) priced above
# the largest fee a transaction can carry (about 429 XLM). Code entries now go one per transaction, and an extension that
# would cost too much is cut down to what fits, the rest left for the next round.
from constella_keeper.chain import ChainError, TooCostly, code_key


class Pricey:
    """extend() costs 0.1 XLM per key per day extended past day 0; refuses above `cap` XLM like Chain does."""
    def __init__(self, cap=250.0, per_day=None):
        self.cap, self.per_day, self.sent = cap, per_day or {}, []

    def extend(self, keys, to):
        cost = sum(self.per_day.get(k.to_xdr(), 0.1) * to / K.DAY_LEDGERS for k in keys)
        if cost > self.cap:
            raise TooCostly(f"would cost {cost:.0f} XLM")
        self.sent.append(([k.to_xdr() for k in keys], to))
        return {"hash": "h"}

    def restore(self, keys):
        return {"hash": "r"}


def test_code_entries_are_renewed_one_per_transaction():
    codes = [code_key(bytes([i]) * 32) for i in (1, 2, 3)]
    data = [data_key(V, enum_key("TotalSupply")), data_key(V, enum_key("NavHistory"))]
    found = {k.to_xdr(): (1000 + 10 * K.DAY_LEDGERS, None) for k in codes + data}
    chain = Pricey()
    out = K.renew_keys(chain, found, 1000, 35, 60)
    batches = [xs for xs, _ in chain.sent]
    assert all(len([x for x in xs if x in {k.to_xdr() for k in codes}]) <= 1 for xs in batches), "never two code entries in one"
    assert out["failed"] == 0 and sum(len(xs) for xs in batches) == 5


def test_an_extension_too_costly_for_one_transaction_is_cut_down_not_dropped():
    big = code_key(b"\x09" * 32)
    chain = Pricey(cap=250.0, per_day={big.to_xdr(): 7.0})   # 60 days would cost 420 XLM
    out = K.renew_keys(chain, {big.to_xdr(): (1000 + 7 * K.DAY_LEDGERS, None)}, 1000, 35, 60)
    # each step that fits is a real extension (the next one only pays the difference), so the last one is where it ends
    assert all(xs == [big.to_xdr()] for xs, _ in chain.sent)
    to = chain.sent[-1][1]
    assert 35 * K.DAY_LEDGERS < to < 60 * K.DAY_LEDGERS, "extended as far as one transaction allows"
    assert 7.0 * to / K.DAY_LEDGERS <= 250, "and never past what one transaction may spend"
    assert out["failed"] == 0 and out.get("shortened") == 1


def test_a_fee_above_what_a_transaction_can_carry_is_a_refusal_not_a_crash():
    assert issubclass(TooCostly, ChainError)
    assert K.MAX_RENEW_FEE_XLM < 429, "below the largest fee a Stellar transaction can carry"

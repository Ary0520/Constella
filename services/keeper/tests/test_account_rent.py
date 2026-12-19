"""Nobody gets locked out for being away (live 19 Dec 2026: the owner's own account expired 30 days after it was made).

A passkey account is a contract: it pays storage rent, and after about 30 idle days the next action has to restore it, which
costs more than the relayer may pay. The keeper now knows every account and renews it before that, restores what has already
expired, and works in small batches so one bad entry can't stop the rest."""
from stellar_sdk import xdr

from constella_keeper import main as K
from constella_keeper.chain import instance_key

DAY = K.DAY_LEDGERS
NOW = 10_000_000
ME, YOU, AWAY = ("CAEMR5DCQFQLYEZSDLRAJTO4KFX7G5C5AZOURI6JQ5PV4IS3WCVIRLHL", "CCQATBHDN6BI3BMOXVL64GDIPLJ62ST7XFETSKR6HK72DK5SV7QRBPYJ",
                 "CBDFNYGHHU5EOIXUVEKRDKOMO3S5ZVPMOOIAVB5GUCAWPU5CHPTXU34V")
USDC = "CBIELTK6YBZJU5UP2WWQEUCYKLPU6AUNZ2BQ4WWFEIE3USCIHMXQDAMA"
G = "GCO3QAKBB5BN4LOXLFZTRRKP2MA5HBK2CRFAOMX3SAZ67EMIOI4PVA37"


class Net:
    """Entries by key with the days they have left (None = not there); records what is paid for."""
    def __init__(self, days, events=(), creators=None, broken=()):
        self.days, self.events, self.creators, self.broken = days, list(events), creators or {}, set(broken)
        self.extended, self.restored, self.asked = [], [], []

    def latest_ledger(self): return NOW
    def oldest_ledger(self): return NOW - 100_000

    def account_events(self, factory, start, cursor):
        self.asked.append((start, cursor))
        out, self.events = self.events, []
        return out, "cursor-2"

    def read(self, c, fn, *a):
        assert fn == "vault_creator"
        return self.creators.get(xdr.SCVal.from_xdr(a[0].to_xdr()) and K.scval.to_native(a[0]).address)

    def live_until(self, keys):
        out = {}
        for k in keys:
            d = self.days.get(k.to_xdr())
            if d is not None:
                out[k.to_xdr()] = (0 if d < 0 else NOW + int(d * DAY), None)  # the RPC reports 0 for an expired entry
        return out

    def _do(self, log, keys):
        xs = [k.to_xdr() for k in keys]
        if self.broken & set(xs):
            raise K.ChainError("simulation failed")
        log.append(xs)
        for x in xs:
            self.days[x] = 60
        return {"hash": "h"}

    def extend(self, keys, to): assert all(self.days[k.to_xdr()] > 0 for k in keys), "can't extend what has expired"; return self._do(self.extended, keys)
    def restore(self, keys): return self._do(self.restored, keys)


def inst(a): return instance_key(a).to_xdr()
def run(net, state, vaults=()): return K.renew_accounts(net, "CFACTORY", ["CVF"], vaults, USDC, state, 35, 60, False)


def test_a_new_account_is_remembered_and_renewed_before_it_expires():
    st = {}
    net = Net({inst(ME): 20, inst(YOU): 50}, events=[ME, YOU])
    out = run(net, st)
    assert net.extended == [[inst(ME)]] and out["accounts"] == 2
    assert net.asked == [(NOW - 100_000, None)]
    net.days[inst(YOU)] = 10                                     # no new event: it is still known
    run(net, st)
    assert net.extended[-1] == [inst(YOU)] and net.asked[-1] == (None, "cursor-2")


def test_owners_of_existing_baskets_are_found_too():
    st = {}
    net = Net({inst(ME): 5}, creators={AWAY: ME, YOU: G})        # a wallet owner (G...) has no contract to renew
    run(net, st, vaults=[AWAY, YOU])
    assert net.extended == [[inst(ME)]] and st["accounts"]["known"] == [ME]


def test_an_expired_account_is_brought_back_and_then_extended():
    net = Net({inst(AWAY): -1, inst(ME): 20}, events=[AWAY, ME])
    run(net, {})
    assert net.restored == [[inst(AWAY)]]
    assert sorted(sum(net.extended, [])) == sorted([inst(ME), inst(AWAY)])


def test_one_bad_entry_does_not_stop_the_others():
    many = [inst(ME), inst(YOU)]
    net = Net({k: 5 for k in many} | {inst(AWAY): -1}, events=[ME, YOU, AWAY], broken=[inst(AWAY)])
    out = run(net, {})
    assert sorted(sum(net.extended, [])) == sorted(many) and out["failed"] == 1


def test_healthy_accounts_cost_nothing():
    net = Net({inst(ME): 50}, events=[ME])
    run(net, {})
    assert net.extended == [] and net.restored == []


def test_baskets_are_renewed_in_batches_and_survive_an_expired_entry(monkeypatch):
    from tests.test_rent import key, A
    keys = [key(A, f"K{i}") for i in range(45)]
    monkeypatch.setattr(K, "rent_keys", lambda chain, v, state: keys)
    net = Net({k.to_xdr(): 5 for k in keys})
    net.days[keys[7].to_xdr()] = -1
    net.wasm_hash = lambda x: None
    monkeypatch.setattr(K, "instance_codes", lambda chain, found: set(), raising=False)
    out = K.renew_storage(net, [A], {}, 35, 60, False)
    assert max(len(b) for b in net.extended) <= 25 and len(sum(net.extended, [])) == 45
    assert net.restored == [[keys[7].to_xdr()]] and out["due"] == 45

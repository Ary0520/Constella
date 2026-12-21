"""What a vault keeps for someone who left in kind is their money: its storage entry must not expire while it waits (step 19)."""
from stellar_sdk import Keypair, StrKey

from constella_keeper import main as K

A, B = Keypair.random().public_key, Keypair.random().public_key
V, T = StrKey.encode_contract(b"\x01" * 32), StrKey.encode_contract(b"\x02" * 32)


class Net:
    def __init__(self, events, owed): self.events, self.owed, self.calls = events, owed, []
    def oldest_ledger(self): return 5
    def in_kind_events(self, v, start, cursor): self.calls.append((start, cursor)); return self.events, "c1"
    def read(self, c, fn, *a):
        if fn == "get_config": return {"policy_contract": T, "oracle_contract": T, "registry_contract": T}
        if fn == "get_sleeves": return []  # 21 Dec: rent_keys also renews the vault's token balances
        assert fn == "get_owed_in_kind"
        from stellar_sdk import scval
        return self.owed.get(scval.to_native(a[0]).address, 0)


def keys(net, st): return [k for k in K.rent_keys(net, V, st) if b"OwedInKind" in k.to_xdr_bytes()]


def test_kept_holdings_are_renewed_until_collected():
    net, st = Net([(A, T), (B, T), (A, T)], {A: 5, B: 7}), {}
    K.note_owed_in_kind(net, V, st)
    assert sorted(map(tuple, st[V]["owed"])) == sorted([(A, T), (B, T)]) and len(keys(net, st)) == 2
    net.events, net.owed = [], {A: 5}                       # B collected theirs
    K.note_owed_in_kind(net, V, st)
    assert st[V]["owed"] == [[A, T]] and len(keys(net, st)) == 1
    assert net.calls == [(5, None), (None, "c1")], "goes on where it stopped"


def test_state_from_before_this_version_still_works():
    st = {V: {"cursor": "x", "claims": []}}
    K.note_owed_in_kind(Net([], {}), V, st)
    assert st[V]["owed"] == [] and st[V]["cursor"] == "x" and K.rent_keys(Net([], {}), V, st)

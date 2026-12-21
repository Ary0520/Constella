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


class Net:
    def __init__(self, sleeves=(USDC, USTRY, POOL), fail_sleeves=False):
        self.sleeves, self.fail = sleeves, fail_sleeves

    def read(self, c, fn, *a):
        if fn == "get_config":
            return {"policy_contract": Address(P), "oracle_contract": Address(O), "registry_contract": Address(R)}
        if fn == "get_sleeves":
            if self.fail:
                raise RuntimeError("rpc busy")
            return [{"contract_address": Address(s)} for s in self.sleeves]
        raise AssertionError(fn)


def xdrs(keys):
    return {k.to_xdr() for k in keys}


def test_every_shared_entry_a_deposit_writes_is_renewed():
    got = xdrs(K.rent_keys(Net(), V, {}))
    want = [data_key(V, enum_key("TotalSupply")), data_key(V, enum_key("NavHistory"))]
    want += [data_key(t, enum_key("Balance", scalar_addr(V))) for t in (USDC, USTRY, POOL)]
    assert xdrs(want) <= got


def test_holders_own_balances_are_not_the_keepers_to_renew():
    got = K.rent_keys(Net(), V, {})
    other = StrKey.encode_contract(b"\x09" * 32)
    assert data_key(V, enum_key("Balance", scalar_addr(other))).to_xdr() not in xdrs(got)


def test_a_failed_holdings_read_still_renews_everything_else():
    got = xdrs(K.rent_keys(Net(fail_sleeves=True), V, {}))
    assert data_key(V, enum_key("TotalSupply")).to_xdr() in got
    assert K.instance_key(V).to_xdr() in got

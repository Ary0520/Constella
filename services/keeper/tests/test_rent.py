"""Storage-rent renewal across many vaults: vaults share ledger entries (tokens,
registry, code), and the RPC rejects a request that names the same key twice -
found live 1 Dec 2026 (96 keys, 63 unique: every renewal failed, the shared
basket's instance fell to 7 days and users paid the extension). Keys are
deduplicated before every lookup and extension."""
from stellar_sdk import Address, scval, xdr

from constella_keeper import main as K


def key(contract: str, name: str) -> xdr.LedgerKey:
    return xdr.LedgerKey(type=xdr.LedgerEntryType.CONTRACT_DATA, contract_data=xdr.LedgerKeyContractData(
        contract=Address(contract).to_xdr_sc_address(), key=scval.to_symbol(name), durability=xdr.ContractDataDurability.PERSISTENT))


A = "CDAJDSXBYMHJMGL35WXL73MDRLPLFOSEM4MZ4VZRWNY6F7XMFGAP4QQS"
B = "CBVTIMFS6676XTM35LBJ4VF2L5HOEHRS7MNMDT7OIS6PA4OFITQWT62H"


class FakeChain:
    def __init__(self):
        self.extended = []

    def live_until(self, keys):
        xs = [k.to_xdr() for k in keys]
        assert len(xs) == len(set(xs)), "the RPC rejects duplicate keys"
        return {x: (100, None) for x in xs}  # all due (latest 1000)

    def latest_ledger(self):
        return 1000

    def extend(self, keys, to):
        xs = [k.to_xdr() for k in keys]
        assert len(xs) == len(set(xs))
        self.extended.append(xs)
        return {"hash": "h"}


def test_shared_entries_are_renewed_once(monkeypatch):
    shared = key(A, "Shared")
    monkeypatch.setattr(K, "rent_keys", lambda chain, v, state: [shared, key(v, "Own")])
    monkeypatch.setattr(K, "code_key", lambda h: None)
    c = FakeChain()
    out = K.renew_storage(c, [A, B], {}, 20, 30, False)
    assert out["due"] == 3 and len(c.extended[0]) == 3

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


# Shared passkey entries (found live 4 Dec 2026): every passkey transaction touches the smart-account code and the
# WebAuthn verifier (instance + code). No vault references them, so the keeper never renewed them; they fell to
# 3.7 days and every passkey transaction paid ~0.98 XLM of rent, above the relayer's cap (FEE_TOO_HIGH).
VERIFIER = "CAXCWYF2YCVIWYLR2YIEWXVPKHSIQH2AYKW3CST5JMNFDDCEBZRQPLOP"
ACCOUNT_CODE = bytes.fromhex("284b9a9edee366cdcd7988358e4b9f64bb704d2605e8c4d09192282cdc00aaaa")
VERIFIER_CODE = bytes.fromhex("578814d1ea2e822193423789788c8b47e04652bb207b3fbc215a14b9af23bbbb")


class SharedChain(FakeChain):
    def __init__(self, latest_ok=False):
        super().__init__()
        self.latest_ok = latest_ok

    def live_until(self, keys):
        xs = [k.to_xdr() for k in keys]
        assert len(xs) == len(set(xs)), "the RPC rejects duplicate keys"
        until = 1000 + 25 * K.DAY_LEDGERS if self.latest_ok else 1000 + 3 * K.DAY_LEDGERS  # 25 days left / 3.7-ish
        return {x: (until, "instance" if xdr.LedgerKey.from_xdr(x).type == xdr.LedgerEntryType.CONTRACT_DATA else None) for x in xs}

    def wasm_hash(self, entry):
        return VERIFIER_CODE


def test_shared_passkey_entries_are_renewed(monkeypatch):
    monkeypatch.setattr(K, "rent_keys", lambda chain, v, state: [key(v, "Own")])
    c = SharedChain()
    out = K.renew_storage(c, [A], {}, 20, 30, False, shared_contracts=[VERIFIER], shared_wasm=[ACCOUNT_CODE])
    renewed = {xdr.LedgerKey.from_xdr(x).to_xdr() for x in c.extended[0]}
    assert K.instance_key(VERIFIER).to_xdr() in renewed  # verifier instance
    assert K.code_key(VERIFIER_CODE).to_xdr() in renewed  # its code, found through the instance
    assert K.code_key(ACCOUNT_CODE).to_xdr() in renewed  # smart-account code (no instance to find it through)
    assert out["shared"] == 2


def test_shared_code_named_twice_is_renewed_once(monkeypatch):
    monkeypatch.setattr(K, "rent_keys", lambda chain, v, state: [key(v, "Own")])
    c = SharedChain()
    K.renew_storage(c, [A], {}, 20, 30, False, shared_contracts=[VERIFIER], shared_wasm=[VERIFIER_CODE, VERIFIER_CODE])
    assert len(c.extended[0]) == len(set(c.extended[0]))


def test_healthy_shared_entries_cost_nothing(monkeypatch):
    monkeypatch.setattr(K, "rent_keys", lambda chain, v, state: [key(v, "Own")])
    c = SharedChain(latest_ok=True)
    out = K.renew_storage(c, [A], {}, 20, 30, False, shared_contracts=[VERIFIER], shared_wasm=[ACCOUNT_CODE])
    assert out["due"] == 0 and c.extended == []


def test_shared_lists_parse_from_env():
    assert K.shared_from_env({"KEEPER_SHARED_CONTRACTS": f" {VERIFIER} ,", "KEEPER_SHARED_WASM": ACCOUNT_CODE.hex()}) == ([VERIFIER], [ACCOUNT_CODE])
    assert K.shared_from_env({}) == ([], [])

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
        return {x: (1001, None) for x in xs}  # all due, none expired yet (latest 1000)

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
    # 21 Dec 2026: code entries go one per transaction now, so look across every renewal transaction
    renewed = {xdr.LedgerKey.from_xdr(x).to_xdr() for batch in c.extended for x in batch}
    assert K.instance_key(VERIFIER).to_xdr() in renewed  # verifier instance
    assert K.code_key(VERIFIER_CODE).to_xdr() in renewed  # its code, found through the instance
    assert K.code_key(ACCOUNT_CODE).to_xdr() in renewed  # smart-account code (no instance to find it through)
    assert out["shared"] == 2


def test_shared_code_named_twice_is_renewed_once(monkeypatch):
    monkeypatch.setattr(K, "rent_keys", lambda chain, v, state: [key(v, "Own")])
    c = SharedChain()
    K.renew_storage(c, [A], {}, 20, 30, False, shared_contracts=[VERIFIER], shared_wasm=[VERIFIER_CODE, VERIFIER_CODE])
    every = [x for batch in c.extended for x in batch]
    assert len(every) == len(set(every))


def test_healthy_shared_entries_cost_nothing(monkeypatch):
    monkeypatch.setattr(K, "rent_keys", lambda chain, v, state: [key(v, "Own")])
    c = SharedChain(latest_ok=True)
    out = K.renew_storage(c, [A], {}, 20, 30, False, shared_contracts=[VERIFIER], shared_wasm=[ACCOUNT_CODE])
    assert out["due"] == 0 and c.extended == []


def test_shared_lists_parse_from_env():
    assert K.shared_from_env({"KEEPER_SHARED_CONTRACTS": f" {VERIFIER} ,", "KEEPER_SHARED_WASM": ACCOUNT_CODE.hex()}) == ([VERIFIER], [ACCOUNT_CODE])
    assert K.shared_from_env({}) == ([], [])


# 12 Dec 2026, live: creating a basket asked for 18.15 XLM of fees (relayer cap 7 XLM, FEE_TOO_HIGH). Every
# Constella contract tops up its own storage when fewer than 29 days remain (TTL_THRESHOLD = 29 days in each
# contract), while the keeper only renewed at 20 days - so between 20 and 29 days the USER's transaction paid the
# rent (the shared vault code was at 21 days). The keeper must stay ahead of the contracts' own threshold.
CONTRACT_SELF_EXTEND_DAYS = 29


def test_keeper_defaults_stay_ahead_of_the_contracts_self_extension():
    assert K.TTL_MIN_DAYS > CONTRACT_SELF_EXTEND_DAYS
    assert K.TTL_EXTEND_DAYS > K.TTL_MIN_DAYS


def test_every_contract_threshold_is_below_the_keepers(tmp_path):
    import pathlib, re
    root = pathlib.Path(__file__).resolve().parents[3] / "contracts"
    days = [int(m) for p in root.glob("*/src/lib.rs") for m in re.findall(r"TTL_THRESHOLD: u32 = (\d+) \*", p.read_text())]
    assert days, "found no contract TTL thresholds"
    assert max(days) < K.TTL_MIN_DAYS, f"a contract self-extends below {max(days)} days; keeper renews at {K.TTL_MIN_DAYS}"


def test_entries_between_20_and_29_days_are_renewed(monkeypatch):
    monkeypatch.setattr(K, "rent_keys", lambda chain, v, state: [key(v, "Own")])

    class At21(FakeChain):
        def live_until(self, keys):
            return {k.to_xdr(): (1000 + 21 * K.DAY_LEDGERS, None) for k in keys}
    c = At21()
    out = K.renew_storage(c, [A], {}, K.TTL_MIN_DAYS, K.TTL_EXTEND_DAYS, False)
    assert out["due"] == 1 and c.extended

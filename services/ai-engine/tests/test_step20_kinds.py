"""Step 20 (21 Dec 2026): the engine reads the registry's new asset kinds (gold 7, bitcoin 8, foreign government bonds 9,
corporate credit 10), and "no crypto" keeps out every crypto kind. What Stella offers stays phase 2."""
import re

from src.models import PolicyDraft, SleeveType
from src.registry_sync import ASSET_METADATA, SLEEVE_BY_CODE, candidates_from_entries
from src.retriever import AssetRegistry, retrieve_candidates
from tests.fixtures import entry, fixture_address, fixture_entries

META = {
    "TEST_GOLD": {"display_name": "Test gold", "currency": "USD", "tags": ["gold"], "description": "Test stand-in."},
    "TEST_BTC": {"display_name": "Test bitcoin", "currency": "USD", "tags": ["bitcoin"], "description": "Test stand-in."},
    "CETES": {"display_name": "CETES", "currency": "MXN", "tags": ["bond"], "description": "Mexican T-bills."},
    "DEJAAA": {"display_name": "AAA credit", "currency": "USD", "tags": ["credit"], "description": "Corporate credit."},
}


def new_entries():
    return [
        entry("TEST_GOLD", "TEST_GOLD_ISSUER", 7, fixture_address("GOLD"), tier=1),
        entry("TEST_BTC", "TEST_BTC_ISSUER", 8, fixture_address("BTC"), tier=1),
        entry("CETES", "ETHERFUSE", 9, fixture_address("CETES"), tier=1),
        entry("DEJAAA", "CENTRIFUGE", 10, fixture_address("DEJAAA"), tier=1),
    ]


def test_every_registry_kind_has_the_contracts_number():
    assert {c: s.value for c, s in SLEEVE_BY_CODE.items()} == {
        0: "cash", 1: "usd_gov_fund", 2: "eur_sovereign", 3: "yield_dollar", 4: "lending", 5: "equity", 6: "xlm",
        7: "gold", 8: "bitcoin", 9: "foreign_sovereign", 10: "corporate_credit",
    }


def test_new_kinds_are_valid_signed_labels():
    # The kind's value is signed into the policy as a Soroban Symbol: at most 32 of [a-zA-Z0-9_].
    for s in SleeveType:
        assert re.fullmatch(r"[A-Za-z0-9_]{1,32}", s.value), s
    # and none of them may be read as cash by the policy contract's is_cash_sleeve
    for s in (SleeveType.GOLD, SleeveType.BITCOIN, SleeveType.FOREIGN_SOVEREIGN, SleeveType.CORPORATE_CREDIT):
        assert s.value.lower() not in {"cash", "cash_stable", "cash_sleeve", "numeraire"}


def test_the_new_kinds_are_read_from_the_registry():
    got, skipped = candidates_from_entries(new_entries(), metadata=META)
    assert skipped == []
    assert {c.asset_id: c.sleeve_type for c in got} == {
        "TEST_GOLD": SleeveType.GOLD, "TEST_BTC": SleeveType.BITCOIN,
        "CETES": SleeveType.FOREIGN_SOVEREIGN, "DEJAAA": SleeveType.CORPORATE_CREDIT,
    }


def test_no_crypto_keeps_out_bitcoin_and_xlm():
    meta = {**ASSET_METADATA, **META,
            "XLM": {"display_name": "Lumens", "currency": "USD", "tags": ["xlm"], "description": "Native asset."}}
    entries = fixture_entries() + new_entries() + [entry("XLM", "STELLAR", 6, fixture_address("XLM"))]
    reg = AssetRegistry(candidates_from_entries(entries, metadata=meta)[0])

    def ids(exclusions):
        p = PolicyDraft(jurisdiction="non-US", investor_class="retail", currency_exposure={}, exclusions=exclusions)
        return {c.asset_id for c in retrieve_candidates(p, reg)}

    everything = ids([])
    assert {"TEST_BTC", "XLM", "TEST_GOLD"} <= everything
    no_crypto = ids(["crypto"])
    assert not {"TEST_BTC", "XLM"} & no_crypto
    assert "TEST_GOLD" in no_crypto and "USDC" in no_crypto, "gold and dollars are not crypto"

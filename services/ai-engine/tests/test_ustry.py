"""Step 16: Etherfuse USTRY (tokenized US Treasuries) reaches the engine from the
on-chain registry (entry shape as registered on testnet 3 Dec 2026)."""
from src.models import SleeveType
from src.registry_sync import candidates_from_entries

ENTRY = {"asset_id": "USTRY", "contract_address": "CCUGMX7HX6CH6T4XNPALQ7HCVU37RLUNHAYNSAIALTPFHFQVIRIHALBC",
         "issuer": "ETHERFUSE", "sleeve_type": 1, "liquidity_tier": 1, "permissionless": True,
         "oracle_sources": ["ETHERFUSE_USTRY", "REDSTONE_USTRY"], "eligible_jurisdictions": [],
         "blocked_jurisdictions": ["US"], "investor_classes_required": [], "is_active": True, "added_at": 0}


def test_ustry_is_a_described_us_government_fund_from_the_chain():
    cands, skipped = candidates_from_entries([ENTRY])
    assert skipped == [] and len(cands) == 1
    c = cands[0]
    assert c.asset_id == "USTRY" and c.sleeve_type == SleeveType.USD_GOV_FUNDS and c.currency == "USD"
    assert c.issuer == "ETHERFUSE" and c.liquidity_tier == 1 and c.blocked_jurisdictions == ["US"]
    assert "treasury" in c.tags and "Etherfuse" in c.display_name
    assert c.current_yield_pct == 0.0  # no invented yields (audit A3)


extern crate std;

use super::*;
use soroban_sdk::{
    testutils::Address as _,
    vec, Address, Env, Symbol,
};

/// SDK 28 returns events as XDR (`ContractEvents`). Convert them back to the
/// `(contract, topics, data)` tuples these assertions use - the same mapping
/// the SDK applies in its own `PartialEq` for `ContractEvents` (W4.1).
fn all_events(env: &soroban_sdk::Env) -> soroban_sdk::Vec<(soroban_sdk::Address, soroban_sdk::Vec<soroban_sdk::Val>, soroban_sdk::Val)> {
    use soroban_sdk::testutils::Events as _;
    use soroban_sdk::{xdr, TryFromVal};
    let mut out = soroban_sdk::Vec::new(env);
    for e in env.events().all().events() {
        let Some(id) = e.contract_id.clone() else { continue };
        let addr = soroban_sdk::Address::try_from_val(env, &xdr::ScAddress::Contract(id)).unwrap();
        let xdr::ContractEventBody::V0(body) = &e.body;
        let mut topics = soroban_sdk::Vec::new(env);
        for t in body.topics.iter() {
            topics.push_back(soroban_sdk::Val::try_from_val(env, t).unwrap());
        }
        out.push_back((addr, topics, soroban_sdk::Val::try_from_val(env, &body.data).unwrap()));
    }
    out
}


/// Issuer per REGISTRY.md (USDC and EURC are both Circle).
fn issuer_of(asset_id: &str) -> &'static str {
    match asset_id {
        "USDC" | "EURC" => "CIRCLE",
        "BENJI" | "FRANKLIN_BENJI" => "FRANKLIN_TEMPLETON",
        _ if asset_id.starts_with("SPIKO") => "SPIKO",
        _ if asset_id.starts_with("BLEND") => "BLEND",
        _ => "TEST_ISSUER",
    }
}

fn create_sample_entry(
    env: &Env,
    contract_address: &Address,
    asset_id_str: &str,
    sleeve: SleeveType,
    tier: u32,
    oracle_str: &str,
) -> AssetEntry {
    AssetEntry {
        contract_address: contract_address.clone(),
        asset_id: Symbol::new(env, asset_id_str),
        issuer: Symbol::new(env, issuer_of(asset_id_str)),
        sleeve_type: sleeve,
        liquidity_tier: tier,
        permissionless: true,
        oracle_sources: vec![env, Symbol::new(env, oracle_str)],
        eligible_jurisdictions: vec![env],
        blocked_jurisdictions: vec![env, Symbol::new(env, "IRN"), Symbol::new(env, "PRK")],
        investor_classes_required: vec![env],
        is_active: true,
        added_at: 1731600000,
    }
}

#[test]
fn test_t21_initialization_and_admin_auth() {
    let env = Env::default();
    env.mock_all_auths();

    // Audit M3: the admin is set by the constructor, atomically with deployment.
    let admin = Address::generate(&env);
    let contract_id = env.register(AssetRegistry, (admin.clone(),));
    let client = AssetRegistryClient::new(&env, &contract_id);
    assert_eq!(client.get_admin(), admin);

    // There is no `initialize` entrypoint left to front-run.
    let attacker = Address::generate(&env);
    let r = env.try_invoke_contract::<(), soroban_sdk::Error>(
        &contract_id,
        &Symbol::new(&env, "initialize"),
        soroban_sdk::vec![&env, soroban_sdk::IntoVal::into_val(&attacker, &env)],
    );
    assert!(!matches!(r, Ok(Ok(()))));
    assert_eq!(client.get_admin(), admin);

    let dummy_addr = Address::generate(&env);
    let sample = create_sample_entry(&env, &dummy_addr, "USDC", SleeveType::Cash, 0, "PYTH_USDC");

    // Non-admin caller attempting add_asset without mock auths must fail
    // Clear mocked auths to test authorization failure
    env.mock_auths(&[]);
    let unauth_result = client.try_add_asset(&sample);
    assert!(unauth_result.is_err());

    let unauth_deactivate = client.try_deactivate_asset(&Symbol::new(&env, "USDC"));
    assert!(unauth_deactivate.is_err());
}

#[test]
fn test_t22_register_permissionless_assets_phase1() {
    let env = Env::default();
    env.mock_all_auths();

    let admin = Address::generate(&env);
    let contract_id = env.register(AssetRegistry, (admin.clone(),));
    let client = AssetRegistryClient::new(&env, &contract_id);


    let usdc_addr = Address::generate(&env);
    let eurc_addr = Address::generate(&env);
    let blend_addr = Address::generate(&env);

    let usdc_entry = create_sample_entry(&env, &usdc_addr, "USDC", SleeveType::Cash, 0, "PYTH_USDC");
    let eurc_entry = create_sample_entry(&env, &eurc_addr, "EURC", SleeveType::Cash, 0, "PYTH_EURC");
    let blend_entry = create_sample_entry(
        &env,
        &blend_addr,
        "BLEND_USDC_SUPPLY",
        SleeveType::Lending,
        1,
        "BLEND_POOL_V1",
    );

    client.add_asset(&usdc_entry);
    client.add_asset(&eurc_entry);
    client.add_asset(&blend_entry);

    // Verify lookups by symbol
    let fetched_usdc = client.get_asset(&Symbol::new(&env, "USDC")).unwrap();
    assert_eq!(fetched_usdc.contract_address, usdc_addr);
    assert_eq!(fetched_usdc.sleeve_type, SleeveType::Cash);
    assert!(fetched_usdc.is_active);

    let fetched_eurc = client.get_asset(&Symbol::new(&env, "EURC")).unwrap();
    assert_eq!(fetched_eurc.contract_address, eurc_addr);
    assert_eq!(fetched_eurc.sleeve_type, SleeveType::Cash);

    let fetched_blend = client
        .get_asset(&Symbol::new(&env, "BLEND_USDC_SUPPLY"))
        .unwrap();
    assert_eq!(fetched_blend.contract_address, blend_addr);
    assert_eq!(fetched_blend.sleeve_type, SleeveType::Lending);
    assert_eq!(fetched_blend.liquidity_tier, 1);

    // Verify lookups by address
    assert_eq!(
        client.get_asset_by_address(&usdc_addr).unwrap().asset_id,
        Symbol::new(&env, "USDC")
    );
    assert_eq!(
        client.get_asset_by_address(&eurc_addr).unwrap().asset_id,
        Symbol::new(&env, "EURC")
    );
    assert_eq!(
        client.get_asset_by_address(&blend_addr).unwrap().asset_id,
        Symbol::new(&env, "BLEND_USDC_SUPPLY")
    );

    // Verify registration status
    assert!(client.is_registered(&usdc_addr));
    assert!(client.is_registered(&eurc_addr));
    assert!(client.is_registered(&blend_addr));

    // Verify list_assets
    let all_assets = client.list_assets();
    assert_eq!(all_assets.len(), 3);
}

#[test]
fn test_t23_deactivate_asset() {
    let env = Env::default();
    env.mock_all_auths();

    let admin = Address::generate(&env);
    let contract_id = env.register(AssetRegistry, (admin.clone(),));
    let client = AssetRegistryClient::new(&env, &contract_id);


    let usdc_addr = Address::generate(&env);
    let eurc_addr = Address::generate(&env);

    client.add_asset(&create_sample_entry(
        &env,
        &usdc_addr,
        "USDC",
        SleeveType::Cash,
        0,
        "PYTH_USDC",
    ));
    client.add_asset(&create_sample_entry(
        &env,
        &eurc_addr,
        "EURC",
        SleeveType::Cash,
        0,
        "PYTH_EURC",
    ));

    assert!(client.is_registered(&usdc_addr));
    assert!(client.is_registered(&eurc_addr));

    // Deactivate USDC
    client.deactivate_asset(&Symbol::new(&env, "USDC"));

    // Verify get_asset reflects is_active == false
    let usdc_entry = client.get_asset(&Symbol::new(&env, "USDC")).unwrap();
    assert!(!usdc_entry.is_active);

    // Verify get_asset_by_address reflects is_active == false
    let usdc_by_addr = client.get_asset_by_address(&usdc_addr).unwrap();
    assert!(!usdc_by_addr.is_active);

    // is_registered MUST return false for deactivated asset
    assert!(!client.is_registered(&usdc_addr));

    // Other active assets remain registered
    assert!(client.is_registered(&eurc_addr));

    // Verify re-activation: admin calls add_asset with is_active = true
    let mut reactivated_usdc = usdc_entry.clone();
    reactivated_usdc.is_active = true;
    client.add_asset(&reactivated_usdc);

    // Verify USDC is active again
    let re_fetched = client.get_asset(&Symbol::new(&env, "USDC")).unwrap();
    assert!(re_fetched.is_active);
    assert!(client.is_registered(&usdc_addr));

    // Verify list_assets count is still 2 (not duplicated)
    assert_eq!(client.list_assets().len(), 2);
}

#[test]
fn test_t24_duplicate_and_unregistered_queries() {
    let env = Env::default();
    env.mock_all_auths();

    let admin = Address::generate(&env);
    let contract_id = env.register(AssetRegistry, (admin.clone(),));
    let client = AssetRegistryClient::new(&env, &contract_id);


    let usdc_addr = Address::generate(&env);
    let initial_entry = create_sample_entry(&env, &usdc_addr, "USDC", SleeveType::Cash, 0, "PYTH_USDC");
    client.add_asset(&initial_entry);

    assert_eq!(client.list_assets().len(), 1);

    // Duplicate addition updates/overwrites cleanly without duplicating list entry
    let mut updated_entry = initial_entry.clone();
    updated_entry.liquidity_tier = 1;
    client.add_asset(&updated_entry);

    assert_eq!(client.list_assets().len(), 1);
    assert_eq!(
        client.get_asset(&Symbol::new(&env, "USDC")).unwrap().liquidity_tier,
        1
    );

    // Address collision rejection: Attempting to register another asset with an already registered address must fail
    let collision_entry = create_sample_entry(
        &env,
        &usdc_addr,
        "FAKE_USDC",
        SleeveType::Cash,
        0,
        "PYTH_FAKE",
    );
    let collision_err = client.try_add_asset(&collision_entry);
    assert_eq!(
        collision_err,
        Err(Ok(soroban_sdk::Error::from_contract_error(
            RegistryError::AddressAlreadyRegistered as u32
        )))
    );

    // Updating contract address for an existing asset:
    let new_usdc_addr = Address::generate(&env);
    let mut moved_entry = initial_entry.clone();
    moved_entry.contract_address = new_usdc_addr.clone();
    client.add_asset(&moved_entry);

    // Old address is no longer registered or queryable
    assert_eq!(client.get_asset_by_address(&usdc_addr), None);
    assert!(!client.is_registered(&usdc_addr));

    // New address is registered and maps to USDC
    assert_eq!(
        client.get_asset_by_address(&new_usdc_addr).unwrap().asset_id,
        Symbol::new(&env, "USDC")
    );
    assert!(client.is_registered(&new_usdc_addr));
    assert_eq!(client.list_assets().len(), 1);

    // Input validation: Invalid liquidity tier (> 3)
    let invalid_tier_entry = create_sample_entry(
        &env,
        &Address::generate(&env),
        "INVALID_TIER",
        SleeveType::Cash,
        4,
        "PYTH_INVALID",
    );
    let tier_err = client.try_add_asset(&invalid_tier_entry);
    assert_eq!(
        tier_err,
        Err(Ok(soroban_sdk::Error::from_contract_error(
            RegistryError::InvalidLiquidityTier as u32
        )))
    );

    // Input validation: Empty oracle sources
    let mut empty_oracle_entry = create_sample_entry(
        &env,
        &Address::generate(&env),
        "EMPTY_ORACLE",
        SleeveType::Cash,
        0,
        "PYTH_EMPTY",
    );
    empty_oracle_entry.oracle_sources = vec![&env];
    let empty_oracle_err = client.try_add_asset(&empty_oracle_entry);
    assert_eq!(
        empty_oracle_err,
        Err(Ok(soroban_sdk::Error::from_contract_error(
            RegistryError::EmptyOracleSources as u32
        )))
    );

    // Unregistered queries
    let unregistered_addr = Address::generate(&env);
    assert_eq!(client.get_asset_by_address(&unregistered_addr), None);
    assert!(!client.is_registered(&unregistered_addr));

    let unregistered_id = Symbol::new(&env, "UNKNOWN_ASSET");
    assert_eq!(client.get_asset(&unregistered_id), None);

    // Deactivating an unregistered asset should fail with AssetNotFound
    let deactivate_err = client.try_deactivate_asset(&unregistered_id);
    assert_eq!(
        deactivate_err,
        Err(Ok(soroban_sdk::Error::from_contract_error(
            RegistryError::AssetNotFound as u32
        )))
    );
}

#[test]
fn test_t25_event_emissions_verification() {
    let env = Env::default();
    env.mock_all_auths();

    let admin = Address::generate(&env);
    let contract_id = env.register(AssetRegistry, (admin.clone(),));
    let client = AssetRegistryClient::new(&env, &contract_id);


    let usdc_addr = Address::generate(&env);
    let usdc_entry = create_sample_entry(&env, &usdc_addr, "USDC", SleeveType::Cash, 0, "PYTH_USDC");

    // Add asset emits ASSET_ADDED
    client.add_asset(&usdc_entry);

    use soroban_sdk::TryFromVal;

    let events = all_events(&env);
    assert!(!events.is_empty());

    let asset_added_sym = Symbol::new(&env, "ASSET_ADDED");
    let usdc_sym = Symbol::new(&env, "USDC");

    let mut found_added = false;
    for event in events.iter() {
        let (c_id, topics, data) = event;
        if c_id == contract_id && topics.len() >= 2 {
            let topic_0 = Symbol::try_from_val(&env, &topics.get(0).unwrap());
            let topic_1 = Symbol::try_from_val(&env, &topics.get(1).unwrap());
            if topic_0 == Ok(asset_added_sym.clone()) && topic_1 == Ok(usdc_sym.clone()) {
                let data_addr = Address::try_from_val(&env, &data);
                assert_eq!(data_addr, Ok(usdc_addr.clone()));
                found_added = true;
                break;
            }
        }
    }
    assert!(found_added, "ASSET_ADDED event not found");

    // Deactivate asset emits ASSET_DEACTIVATED
    client.deactivate_asset(&Symbol::new(&env, "USDC"));

    let events = all_events(&env);
    let asset_deactivated_sym = Symbol::new(&env, "ASSET_DEACTIVATED");

    let mut found_deactivated = false;
    for event in events.iter() {
        let (c_id, topics, data) = event;
        if c_id == contract_id && topics.len() >= 2 {
            let topic_0 = Symbol::try_from_val(&env, &topics.get(0).unwrap());
            let topic_1 = Symbol::try_from_val(&env, &topics.get(1).unwrap());
            if topic_0 == Ok(asset_deactivated_sym.clone()) && topic_1 == Ok(usdc_sym.clone()) {
                let data_addr = Address::try_from_val(&env, &data);
                assert_eq!(data_addr, Ok(usdc_addr.clone()));
                found_deactivated = true;
                break;
            }
        }
    }
    assert!(found_deactivated, "ASSET_DEACTIVATED event not found");
}

// -------------------------------------------------------------------------
// Audit P2 (2026-11-15): every asset records its issuer; empty is refused.
// -------------------------------------------------------------------------
mod p2 {
    use super::*;

    #[test]
    fn issuer_is_stored_and_required() {
        let env = Env::default();
        env.mock_all_auths();
        let id = env.register(AssetRegistry, (Address::generate(&env),));
        let client = AssetRegistryClient::new(&env, &id);

        let usdc = Address::generate(&env);
        client.add_asset(&create_sample_entry(&env, &usdc, "USDC", SleeveType::Cash, 0, "PYTH_USDC"));
        assert_eq!(client.get_asset(&Symbol::new(&env, "USDC")).unwrap().issuer, Symbol::new(&env, "CIRCLE"));

        let mut nameless = create_sample_entry(&env, &Address::generate(&env), "MYSTERY", SleeveType::Cash, 0, "PYTH_X");
        nameless.issuer = Symbol::new(&env, "");
        assert_eq!(
            client.try_add_asset(&nameless),
            Err(Ok(soroban_sdk::Error::from_contract_error(RegistryError::EmptyIssuer as u32)))
        );
        assert!(client.get_asset(&Symbol::new(&env, "MYSTERY")).is_none());
    }
}

// -------------------------------------------------------------------------
// Audit W4.1b (2026-11-15): golden event encodings.
// -------------------------------------------------------------------------
/// Golden event recorder (audit W4.1b). Captures the exact XDR of every event
/// the contract under test emits during a scenario and compares it with the
/// committed `golden/events.txt`, so the `Events::publish` -> `#[contractevent]`
/// migration is proven byte-for-byte. Regenerate ONLY deliberately with
/// `UPDATE_GOLDEN=1 cargo test golden_events`.
struct GoldenEvents {
    contract: soroban_sdk::Address,
    lines: std::vec::Vec<std::string::String>,
    names: std::collections::BTreeSet<std::string::String>,
}

impl GoldenEvents {
    fn new(contract: &soroban_sdk::Address) -> Self {
        Self { contract: contract.clone(), lines: std::vec::Vec::new(), names: Default::default() }
    }

    fn capture(&mut self, env: &soroban_sdk::Env, step: &str) {
        use soroban_sdk::testutils::Events as _;
        use soroban_sdk::xdr::{ContractEventBody, Limits, ScVal, WriteXdr};
        for e in env.events().all().filter_by_contract(&self.contract).events() {
            let ContractEventBody::V0(body) = &e.body;
            let name = match body.topics.first() {
                Some(ScVal::Symbol(s)) => std::string::String::from_utf8_lossy(s.0.as_slice()).into_owned(),
                _ => std::string::String::from("?"),
            };
            let b64 = e.body.to_xdr_base64(Limits::none()).unwrap();
            self.lines.push(std::format!("{step} | {name} | {b64}"));
            self.names.insert(name);
        }
    }

    fn finish(self, expected_names: &[&str]) {
        for n in expected_names {
            assert!(self.names.contains(*n), "scenario never emitted `{n}`; coverage incomplete");
        }
        let dir = std::format!("{}/golden", env!("CARGO_MANIFEST_DIR"));
        let path = std::format!("{dir}/events.txt");
        let text = self.lines.join("\n") + "\n";
        if std::env::var("UPDATE_GOLDEN").as_deref() == Ok("1") {
            std::fs::create_dir_all(&dir).unwrap();
            std::fs::write(&path, &text).unwrap();
        } else {
            let expected = std::fs::read_to_string(&path)
                .unwrap_or_else(|_| panic!("missing golden file {path}"));
            assert_eq!(expected.replace("\r\n", "\n"), text, "event encoding changed vs {path}");
        }
    }
}

#[test]
fn golden_events_registry() {
    use soroban_sdk::testutils::Ledger;
    let env = Env::default();
    env.mock_all_auths();
    let admin = Address::generate(&env);
    let id = env.register(AssetRegistry, (admin.clone(),));
    let client = AssetRegistryClient::new(&env, &id);
    let mut g = GoldenEvents::new(&id);
    let usdc = Address::generate(&env);
    client.add_asset(&create_sample_entry(&env, &usdc, "USDC", SleeveType::Cash, 0, "PYTH_USDC"));
    g.capture(&env, "add_asset");
    client.deactivate_asset(&Symbol::new(&env, "USDC"));
    g.capture(&env, "deactivate_asset");
    env.ledger().with_mut(|l| l.timestamp = 1_797_000_000);
    client.set_issuer_powers(&Symbol::new(&env, "USDC"), &true, &false, &true, &false,
        &soroban_sdk::String::from_str(&env, "https://example.com/terms (21 Dec 2026)"));
    g.capture(&env, "set_issuer_powers");
    g.finish(&["ASSET_ADDED", "ASSET_DEACTIVATED", "ISSUER_POWERS_SET"]);
}

/// A1 (storage rent): every call in a transaction renews the registry's
/// instance for 30 days, so assets in regular use never archive.
#[test]
fn a1_regular_use_keeps_the_registry_live() {
    use soroban_sdk::testutils::{storage::Instance as _, Ledger};
    let env = Env::default();
    let admin = Address::generate(&env);
    let id = env.register(AssetRegistry, (admin,));
    let client = AssetRegistryClient::new(&env, &id);
    for _ in 0..12 {
        env.ledger().with_mut(|l| { l.sequence_number += 30 * 17_280; l.timestamp += 30 * 86_400; });
        let _ = client.list_assets();
    }
    env.as_contract(&id, || assert!(env.storage().instance().get_ttl() >= 29 * 17_280));
}

// -------------------------------------------------------------------------
// Step 20 (21 Dec 2026): new asset kinds and who can freeze what, for the second stack.
// -------------------------------------------------------------------------
mod step20 {
    use super::*;
    use soroban_sdk::xdr::ToXdr;

    fn hex(b: &soroban_sdk::Bytes) -> std::string::String {
        b.iter().map(|x| std::format!("{x:02x}")).collect()
    }

    fn fixed_entry(env: &Env, sleeve: SleeveType) -> AssetEntry {
        let usdc = Address::from_str(env, "CBIELTK6YBZJU5UP2WWQEUCYKLPU6AUNZ2BQ4WWFEIE3USCIHMXQDAMA");
        create_sample_entry(env, &usdc, "USTRY", sleeve, 1, "REDSTONE_USTRY")
    }

    /// The encoding of an existing entry, taken from the code before step 20 (kinds 0-6 only).
    const OLD_ENTRY_XDR: &str = "00000011000000010000000c0000000f0000000861646465645f6174000000050000000067361e800000000f0000000861737365745f69640000000f0000000555535452590000000000000f00000015626c6f636b65645f6a7572697364696374696f6e730000000000001000000001000000020000000f0000000349524e000000000f0000000350524b000000000f00000010636f6e74726163745f6164647265737300000012000000015045cd5ec0729a768fd5ad02505852df4f028dce830e5ac52209ba48483b2f010000000f00000016656c696769626c655f6a7572697364696374696f6e7300000000001000000001000000000000000f00000019696e766573746f725f636c61737365735f72657175697265640000000000001000000001000000000000000f0000000969735f61637469766500000000000000000000010000000f0000000669737375657200000000000f0000000b544553545f495353554552000000000f0000000e6c69717569646974795f74696572000000000003000000010000000f0000000e6f7261636c655f736f757263657300000000001000000001000000010000000f0000000e52454453544f4e455f555354525900000000000f0000000e7065726d697373696f6e6c657373000000000000000000010000000f0000000b736c656576655f74797065000000000300000001";

    #[test]
    fn an_existing_entry_encodes_exactly_as_before() {
        let env = Env::default();
        assert_eq!(hex(&fixed_entry(&env, SleeveType::UsdGovFund).to_xdr(&env)), OLD_ENTRY_XDR);
    }

    /// Every kind is a plain number on the wire; 0-6 never move, new kinds only go on the end.
    #[test]
    fn every_kind_keeps_its_wire_number() {
        use soroban_sdk::{xdr::ScVal, IntoVal, TryFromVal, Val};
        let env = Env::default();
        let kinds = [
            (SleeveType::Cash, 0u32), (SleeveType::UsdGovFund, 1), (SleeveType::EurSovereign, 2),
            (SleeveType::YieldUsd, 3), (SleeveType::Lending, 4), (SleeveType::Equity, 5), (SleeveType::Xlm, 6),
            (SleeveType::Gold, 7), (SleeveType::Bitcoin, 8), (SleeveType::ForeignSovereign, 9),
            (SleeveType::CorporateCredit, 10),
        ];
        for (kind, n) in kinds {
            let v: Val = kind.into_val(&env);
            assert_eq!(ScVal::try_from_val(&env, &v).unwrap(), ScVal::U32(n));
        }
    }

    #[test]
    fn gold_bitcoin_and_foreign_bonds_can_be_registered_and_listed() {
        let env = Env::default();
        env.mock_all_auths();
        let id = env.register(AssetRegistry, (Address::generate(&env),));
        let c = AssetRegistryClient::new(&env, &id);
        let new = [
            ("TGOLD", SleeveType::Gold), ("TBTC", SleeveType::Bitcoin),
            ("CETES", SleeveType::ForeignSovereign), ("TESOURO", SleeveType::ForeignSovereign),
            ("DEJAAA", SleeveType::CorporateCredit),
        ];
        for (sym, kind) in new {
            c.add_asset(&create_sample_entry(&env, &Address::generate(&env), sym, kind, 1, "TWO_SOURCES"));
        }
        let listed = c.list_assets();
        assert_eq!(listed.len(), 5);
        for (i, (sym, kind)) in new.iter().enumerate() {
            let e = listed.get(i as u32).unwrap();
            assert_eq!((e.asset_id, e.sleeve_type), (Symbol::new(&env, sym), *kind));
        }
    }

    fn with_asset() -> (Env, Address, AssetRegistryClient<'static>) {
        let env = Env::default();
        env.mock_all_auths();
        let admin = Address::generate(&env);
        let id = env.register(AssetRegistry, (admin.clone(),));
        let c = AssetRegistryClient::new(&env, &id);
        c.add_asset(&fixed_entry(&env, SleeveType::UsdGovFund));
        (env, admin, c)
    }

    fn src(env: &Env) -> soroban_sdk::String {
        soroban_sdk::String::from_str(env, "https://docs.etherfuse.com (checked 21 Dec 2026)")
    }

    #[test]
    fn issuer_powers_are_stored_with_the_time_they_were_checked() {
        use soroban_sdk::testutils::Ledger;
        let (env, _, c) = with_asset();
        env.ledger().with_mut(|l| l.timestamp = 1_797_000_000);
        let ustry = Symbol::new(&env, "USTRY");
        assert_eq!(c.get_issuer_powers(&ustry), None, "no record means not checked, never 'no powers'");
        c.set_issuer_powers(&ustry, &true, &false, &true, &false, &src(&env));
        let p = c.get_issuer_powers(&ustry).unwrap();
        assert_eq!((p.can_freeze, p.can_claw_back, p.can_pause, p.can_upgrade), (true, false, true, false));
        assert_eq!((p.source, p.checked_at), (src(&env), 1_797_000_000));
        // a later check replaces the record, with its own time
        env.ledger().with_mut(|l| l.timestamp = 1_797_086_400);
        c.set_issuer_powers(&ustry, &false, &true, &false, &true, &src(&env));
        let p = c.get_issuer_powers(&ustry).unwrap();
        assert_eq!((p.can_freeze, p.can_claw_back, p.can_pause, p.can_upgrade), (false, true, false, true));
        assert_eq!(p.checked_at, 1_797_086_400);
        // the asset's own entry is untouched
        assert_eq!(c.get_asset(&ustry).unwrap(), fixed_entry(&env, SleeveType::UsdGovFund));
    }

    #[test]
    fn only_the_admin_records_issuer_powers() {
        let (env, admin, c) = with_asset();
        env.set_auths(&[]);
        assert!(c.try_set_issuer_powers(&Symbol::new(&env, "USTRY"), &true, &true, &false, &false, &src(&env)).is_err());
        assert_eq!(c.get_admin(), admin);
    }

    #[test]
    fn issuer_powers_need_a_registered_asset_and_a_source() {
        let (env, _, c) = with_asset();
        let e = |r: Result<Result<(), _>, Result<soroban_sdk::Error, _>>| r.err().unwrap().unwrap();
        assert_eq!(
            e(c.try_set_issuer_powers(&Symbol::new(&env, "NOPE"), &true, &true, &false, &false, &src(&env))),
            soroban_sdk::Error::from_contract_error(RegistryError::AssetNotFound as u32)
        );
        let empty = soroban_sdk::String::from_str(&env, "");
        assert_eq!(
            e(c.try_set_issuer_powers(&Symbol::new(&env, "USTRY"), &true, &true, &false, &false, &empty)),
            soroban_sdk::Error::from_contract_error(RegistryError::EmptySource as u32)
        );
        let longest = soroban_sdk::String::from_str(&env, &"x".repeat(200));
        c.set_issuer_powers(&Symbol::new(&env, "USTRY"), &true, &true, &false, &false, &longest);
        let long = soroban_sdk::String::from_str(&env, &"x".repeat(201));
        assert_eq!(
            e(c.try_set_issuer_powers(&Symbol::new(&env, "USTRY"), &true, &true, &false, &false, &long)),
            soroban_sdk::Error::from_contract_error(RegistryError::SourceTooLong as u32)
        );
    }
}

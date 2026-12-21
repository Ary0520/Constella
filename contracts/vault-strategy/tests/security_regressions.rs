//! Security regression suite for findings in docs/audit/AUDIT-2026-11-15.md.
//!
//! Each test wires the REAL registry, policy, NAV-oracle and vault contracts
//! together and replays the original exploit. A test here must fail on the
//! pre-fix code and pass after the fix. Setup steps may use `mock_all_auths`;
//! the call under test always uses an explicit `mock_auths` tree and asserts
//! who authorized it (AGENT-RULES Rule 13).
#![allow(clippy::inconsistent_digit_grouping)]
extern crate std;

use constella_nav_oracle::{NavOracle, NavOracleClient, OracleSource};
use constella_policy::{
    PolicyContract, PolicyContractClient, RebalanceProposal, SleeveTarget, TradeOperation, TradeRoute,
};
use constella_registry::{AssetEntry, AssetRegistry, AssetRegistryClient, SleeveType as RegSleeve};
use constella_vault_strategy::{PolicySleeveTargetRef, SleeveState, SleeveType, StrategyVault, StrategyVaultClient, VaultConfig};
use soroban_sdk::{
    testutils::{Address as _, Ledger, MockAuth, MockAuthInvoke},
    token, Address, Env, IntoVal, String, Symbol, TryFromVal, Vec,
};

const ONE: i128 = 10_000_000; // 7 decimals
const T0: u64 = 1_000_000;

struct Stack<'a> {
    env: Env,
    usdc_admin: token::StellarAssetClient<'a>,
    usdc: token::Client<'a>,
    vault: StrategyVaultClient<'a>,
    vault_id: Address,
    treasury: Address,
    admin: Address,
    usdc_addr: Address,
    policy: PolicyContractClient<'a>,
    registry_id: Address,
    oracle: NavOracleClient<'a>,
}

fn oracle_source(env: &Env, id: &str, asset: &Address, price: i128) -> OracleSource {
    OracleSource {
        source_id: Symbol::new(env, id),
        asset: asset.clone(),
        sleeve: Symbol::new(env, "VAULT"),
        price,
        timestamp: T0,
        staleness_limit_seconds: 3600,
        min_liquidity_depth_usd: 100_000,
        current_liquidity_depth_usd: 200_000,
        is_active: true,
        feeder: Address::generate(env),
    }
}

/// Full contract stack: registry (USDC registered), policy, oracle and a
/// 0-fee strategy vault. With `vault_nav_feeds`, the oracle also carries two
/// $1.00 feeds under the key "VAULT", used by the oracle-focused tests. Since
/// audit V5 the vault never reads that key: share prices always come from
/// holdings.
fn deploy_stack_with(vault_nav_feeds: bool) -> Stack<'static> {
    deploy_stack_cfg(vault_nav_feeds, 0)
}

fn deploy_stack_cfg(vault_nav_feeds: bool, performance_fee_bps: u32) -> Stack<'static> {
    let env = Env::default();
    env.mock_all_auths(); // setup only
    env.ledger().set_timestamp(T0);
    env.ledger().set_sequence_number(100);
    let admin = Address::generate(&env);
    let treasury = Address::generate(&env);

    let sac = env.register_stellar_asset_contract_v2(Address::generate(&env));
    let usdc_addr = sac.address();

    let registry_id = env.register(AssetRegistry, (admin.clone(),));
    let registry = AssetRegistryClient::new(&env, &registry_id);
    registry.add_asset(&AssetEntry {
        contract_address: usdc_addr.clone(),
        asset_id: Symbol::new(&env, "USDC"),
        issuer: Symbol::new(&env, "CIRCLE"),
        sleeve_type: RegSleeve::Cash,
        liquidity_tier: 0,
        permissionless: true,
        oracle_sources: Vec::from_array(&env, [Symbol::new(&env, "USDC_A"), Symbol::new(&env, "USDC_B")]),
        eligible_jurisdictions: Vec::new(&env),
        blocked_jurisdictions: Vec::new(&env),
        investor_classes_required: Vec::new(&env),
        is_active: true,
        added_at: T0,
    });


    let oracle_id = env.register(NavOracle, (admin.clone(), usdc_addr.clone(), 7u32, 300u32));
    let oracle = NavOracleClient::new(&env, &oracle_id);
    let policy_id = env.register(PolicyContract, (admin.clone(), oracle_id.clone()));
    let policy = PolicyContractClient::new(&env, &policy_id);
    if vault_nav_feeds {
        oracle.configure_sleeve(&Symbol::new(&env, "VAULT"), &200, &2);
        oracle.register_source(&oracle_source(&env, "USDC_A", &usdc_addr, ONE));
        oracle.register_source(&oracle_source(&env, "USDC_B", &usdc_addr, ONE));
    }

    let vault_id = env.register(
        StrategyVault,
        (
        VaultConfig {
            admin: admin.clone(),
            pause_authority: Address::generate(&env),
            numeraire: usdc_addr.clone(),
            policy_contract: policy_id,
            oracle_contract: oracle_id.clone(),
            registry_contract: registry_id.clone(),
            treasury: treasury.clone(),
            performance_fee_bps,
            tvl_cap: 1_000_000 * 10_000_000, // FIXTURE: ROADMAP 3.2 $1M beta cap
            per_user_cap: 100_000 * 10_000_000, // FIXTURE: design-partner ticket size (GTM)
        },
        String::from_str(&env, "Constella Strategy Vault"),
        String::from_str(&env, "cVAULT"),
        7u32,
        ),
    );
    let vault = StrategyVaultClient::new(&env, &vault_id);

    Stack {
        usdc_admin: token::StellarAssetClient::new(&env, &usdc_addr),
        usdc: token::Client::new(&env, &usdc_addr),
        env,
        vault,
        vault_id,
        treasury,
        admin,
        usdc_addr,
        policy,
        registry_id,
        oracle,
    }
}

fn deploy_stack() -> Stack<'static> {
    deploy_stack_with(true)
}

fn authorize(s: &Stack, who: &Address, fn_name: &'static str, args: soroban_sdk::Vec<soroban_sdk::Val>) {
    s.env.mock_auths(&[MockAuth {
        address: who,
        invoke: &MockAuthInvoke { contract: &s.vault_id, fn_name, args, sub_invokes: &[] },
    }]);
}

// ---------------------------------------------------------------------------
// V1 — self-transfer minted shares (attacker drained other depositors)
// ---------------------------------------------------------------------------
#[test]
fn v1_self_transfer_cannot_inflate_shares_or_drain_vault() {
    let s = deploy_stack();
    let attacker = Address::generate(&s.env);
    let victim = Address::generate(&s.env);
    s.usdc_admin.mint(&attacker, &(100 * ONE));
    s.usdc_admin.mint(&victim, &(900 * ONE));
    s.vault.deposit(&(100 * ONE), &attacker, &attacker, &attacker);
    s.vault.deposit(&(900 * ONE), &victim, &victim, &victim);

    // Original exploit: repeatedly transfer the full balance to oneself.
    for _ in 0..3 {
        let bal = s.vault.balance(&attacker);
        authorize(&s, &attacker, "transfer", (attacker.clone(), attacker.clone(), bal).into_val(&s.env));
        s.vault.transfer(&attacker, &attacker, &bal);
        assert_eq!(s.env.auths()[0].0, attacker);
    }

    assert_eq!(s.vault.balance(&attacker), 100 * ONE);
    assert_eq!(
        s.vault.balance(&attacker) + s.vault.balance(&victim) + s.vault.balance(&s.treasury),
        s.vault.total_supply(),
        "sum of balances must equal total supply"
    );

    // Attacker can only get back what they put in; the victim is whole.
    s.env.mock_all_auths();
    let out = s.vault.redeem(&s.vault.balance(&attacker), &attacker, &attacker, &attacker);
    assert!(out <= 100 * ONE, "attacker redeemed {out}, deposited {}", 100 * ONE);
    assert_eq!(s.vault.balance(&victim), 900 * ONE);
    assert!(s.usdc.balance(&s.vault_id) >= 900 * ONE * 99 / 100);
}

#[test]
fn v1_self_transfer_from_cannot_inflate_shares() {
    let s = deploy_stack();
    let owner = Address::generate(&s.env);
    let spender = Address::generate(&s.env);
    s.usdc_admin.mint(&owner, &(50 * ONE));
    s.vault.deposit(&(50 * ONE), &owner, &owner, &owner);
    s.vault.approve(&owner, &spender, &(50 * ONE), &10_000);

    authorize(&s, &spender, "transfer_from", (spender.clone(), owner.clone(), owner.clone(), 50 * ONE).into_val(&s.env));
    s.vault.transfer_from(&spender, &owner, &owner, &(50 * ONE));
    assert_eq!(s.env.auths()[0].0, spender);

    assert_eq!(s.vault.balance(&owner), 50 * ONE);
    assert_eq!(s.vault.total_supply(), 50 * ONE);
}

// ---------------------------------------------------------------------------
// V2 — admin overwrote the cash sleeve's book balance, inflating NAV, then
// redeemed a sliver of its own shares for depositors' real USDC.
// ---------------------------------------------------------------------------
#[test]
fn v2_admin_cannot_inject_sleeve_balance_to_drain_depositors() {
    let s = deploy_stack_with(false); // NAV from sleeve composition
    let alice = Address::generate(&s.env);
    s.usdc_admin.mint(&alice, &(1000 * ONE));
    s.usdc_admin.mint(&s.admin, &ONE);
    s.vault.deposit(&(1000 * ONE), &alice, &alice, &alice);
    s.vault.deposit(&ONE, &s.admin, &s.admin, &s.admin);
    let admin_usdc_before = s.usdc.balance(&s.admin);

    // Attack step 1: admin rewrites the cash sleeve's recorded balance.
    let mut forged = Vec::new(&s.env);
    forged.push_back(SleeveState {
        asset_id: String::from_str(&s.env, "USDC"),
        contract_address: s.usdc_addr.clone(),
        target_weight_bps: 10_000,
        band_bps: 0,
        current_balance: 1_001_000_000 * ONE,
        sleeve_type: SleeveType::CashStable,
        liquidity_tier: 0,
    });
    s.env.mock_auths(&[MockAuth {
        address: &s.admin,
        invoke: &MockAuthInvoke {
            contract: &s.vault_id,
            fn_name: "set_sleeves",
            args: (forged.clone(),).into_val(&s.env),
            sub_invokes: &[],
        },
    }]);
    assert!(s.vault.try_set_sleeves(&forged).is_err(), "forged balance must be rejected");

    // Attack step 2: redeem a sliver of shares for 1000 USDC.
    s.env.mock_all_auths();
    let sliver = s.vault.convert_to_shares(&(1000 * ONE));
    let _ = s.vault.try_redeem(&sliver.min(s.vault.balance(&s.admin)), &s.admin, &s.admin, &s.admin);
    let _ = s.vault.try_redeem(&s.vault.balance(&s.admin), &s.admin, &s.admin, &s.admin);

    let admin_gain = s.usdc.balance(&s.admin) - admin_usdc_before;
    assert!(admin_gain <= ONE, "admin extracted {admin_gain} after depositing {ONE}");
    let alice_out = s.vault.redeem(&s.vault.balance(&alice), &alice, &alice, &alice);
    assert_eq!(alice_out, 1000 * ONE);
}

// ---------------------------------------------------------------------------
// P3 — the "signed" policy could be registered and replaced by the protocol
// admin alone; the user never signed. AGENT-RULES Rule 5 / THESIS-ENGINE
// Step 6: only the policy owner (user / treasury multisig) may sign or amend.
// ---------------------------------------------------------------------------
fn cash_only_targets(env: &Env) -> Vec<SleeveTarget> {
    Vec::from_array(env, [SleeveTarget {
        asset_id: Symbol::new(env, "USDC"),
        target_weight_bps: 10_000,
        min_band_bps: 9_000,
        max_band_bps: 10_000,
        sleeve_type: Symbol::new(env, "cash"),
    }])
}

#[test]
fn p3_admin_alone_cannot_replace_a_signed_policy() {
    let s = deploy_stack();
    let signed_hash = soroban_sdk::BytesN::from_array(&s.env, &[0x51; 32]);
    let forged_hash = soroban_sdk::BytesN::from_array(&s.env, &[0xBA; 32]);
    let empty: Vec<SleeveTarget> = Vec::new(&s.env);

    let owner = Address::generate(&s.env); // the user's / treasury's signing account

    s.env.mock_all_auths(); // setup: owner + vault registered the signed policy
    s.policy.register_policy(
        &s.vault_id, &owner, &signed_hash, &s.registry_id,
        &1000, &10_000, &10_000, &50, &500, &cash_only_targets(&s.env),
    );

    // Attack: ONLY the protocol admin authorizes a replacement that wipes all
    // bands and drops the liquidity floor to 0.
    s.env.mock_auths(&[MockAuth {
        address: &s.admin,
        invoke: &MockAuthInvoke {
            contract: &s.policy.address,
            fn_name: "update_policy",
            args: (s.vault_id.clone(), forged_hash.clone(), 0u32, 10_000u32, 10_000u32, 10_000u32, 10_000u32, empty.clone())
                .into_val(&s.env),
            sub_invokes: &[],
        },
    }]);
    let res = s.policy.try_update_policy(&s.vault_id, &forged_hash, &0, &10_000, &10_000, &10_000, &10_000, &empty);

    assert!(res.is_err(), "admin alone must not be able to amend a signed policy");
    assert_eq!(s.policy.get_policy_hash(&s.vault_id), signed_hash);
    assert_eq!(s.policy.get_sleeve_targets(&s.vault_id).len(), 1);
    assert_eq!(s.policy.get_policy_config(&s.vault_id).unwrap().min_liquidity_sleeve_bps, 1000);

    // Attack 2: admin tries to register a fresh policy over the existing one.
    s.env.mock_all_auths();
    let squat = s.policy.try_register_policy(
        &s.vault_id, &s.admin, &forged_hash, &s.registry_id,
        &0, &10_000, &10_000, &10_000, &10_000, &empty,
    );
    assert!(squat.is_err(), "a signed policy cannot be re-registered");
    assert_eq!(s.policy.get_policy_config(&s.vault_id).unwrap().owner, owner);

    // The legitimate owner can still amend by re-signing.
    let amended = soroban_sdk::BytesN::from_array(&s.env, &[0x52; 32]);
    let targets = cash_only_targets(&s.env);
    s.env.mock_auths(&[MockAuth {
        address: &owner,
        invoke: &MockAuthInvoke {
            contract: &s.policy.address,
            fn_name: "update_policy",
            args: (s.vault_id.clone(), amended.clone(), 1500u32, 10_000u32, 10_000u32, 50u32, 500u32, targets.clone())
                .into_val(&s.env),
            sub_invokes: &[],
        },
    }]);
    s.policy.update_policy(&s.vault_id, &amended, &1500, &10_000, &10_000, &50, &500, &targets);
    assert_eq!(s.env.auths()[0].0, owner);
    // Decision D-L: raising the cash floor only reduces risk, so the owner's
    // re-signed amendment applies at once (looser terms wait 48 h: policy tests).
    assert_eq!(s.policy.get_policy_hash(&s.vault_id), amended);
    assert_eq!(s.policy.get_policy_config(&s.vault_id).unwrap().min_liquidity_sleeve_bps, 1500);
    assert!(s.policy.get_pending_policy_update(&s.vault_id).is_none());
}

// ---------------------------------------------------------------------------
// O1 — trigger_circuit_breaker had no authorization: anyone could pause any
// sleeve (griefing / denial of service). CONTRACTS-SPEC "Security Properties":
// pause is single-sig *pause authority*; unpause requires the admin multisig.
// ---------------------------------------------------------------------------
#[test]
fn o1_stranger_cannot_trip_a_circuit_breaker() {
    let s = deploy_stack(); // vault NAV priced by the VAULT oracle sleeve
    let vault_sleeve = Symbol::new(&s.env, "VAULT");
    let user = Address::generate(&s.env);
    s.usdc_admin.mint(&user, &(100 * ONE));

    let griefer = Address::generate(&s.env);
    let reason = Symbol::new(&s.env, "GRIEF");

    // Attack 1: no signatures at all, impersonating the admin as caller.
    s.env.set_auths(&[]);
    let res = s.oracle.try_trigger_circuit_breaker(&s.admin, &vault_sleeve, &reason);
    assert!(res.is_err(), "an unsigned call must not be able to pause a sleeve");

    // Attack 2: the griefer signs, but holds no pause role.
    s.env.mock_auths(&[MockAuth {
        address: &griefer,
        invoke: &MockAuthInvoke {
            contract: &s.oracle.address,
            fn_name: "trigger_circuit_breaker",
            args: (griefer.clone(), vault_sleeve.clone(), reason.clone()).into_val(&s.env),
            sub_invokes: &[],
        },
    }]);
    let res = s.oracle.try_trigger_circuit_breaker(&griefer, &vault_sleeve, &reason);
    assert!(res.is_err(), "an unauthorized caller must not be able to pause a sleeve");
    assert!(!s.oracle.is_sleeve_paused(&vault_sleeve));

    // The vault keeps working for honest users.
    s.env.mock_all_auths();
    assert_eq!(s.vault.deposit(&(100 * ONE), &user, &user, &user), 100 * ONE);
}

// ---------------------------------------------------------------------------
// V3 — pausing one sleeve froze the WHOLE vault (deposits and cash-only
// redemptions). NAV-ORACLE Rules 4/5: unaffected sleeves continue normally.
// ---------------------------------------------------------------------------
#[test]
fn v3_pausing_an_empty_sleeve_does_not_freeze_the_vault() {
    let s = deploy_stack_with(false); // NAV from sleeve composition
    let registry = AssetRegistryClient::new(&s.env, &s.registry_id);
    let gov = s.env.register_stellar_asset_contract_v2(Address::generate(&s.env)).address();
    let gov_sleeve = Symbol::new(&s.env, "USD_GOV_FUNDS");
    registry.add_asset(&AssetEntry {
        contract_address: gov.clone(),
        asset_id: Symbol::new(&s.env, "SPIKO_USD"),
        issuer: Symbol::new(&s.env, "SPIKO"),
        sleeve_type: RegSleeve::UsdGovFund,
        liquidity_tier: 1,
        permissionless: true,
        oracle_sources: Vec::from_array(&s.env, [Symbol::new(&s.env, "SPIKO_NAV"), Symbol::new(&s.env, "SPIKO_RFL")]),
        eligible_jurisdictions: Vec::new(&s.env),
        blocked_jurisdictions: Vec::new(&s.env),
        investor_classes_required: Vec::new(&s.env),
        is_active: true,
        added_at: T0,
    });
    s.oracle.configure_sleeve(&gov_sleeve, &200, &2);
    for id in ["SPIKO_NAV", "SPIKO_RFL"] {
        let mut src = oracle_source(&s.env, id, &gov, ONE);
        src.sleeve = gov_sleeve.clone();
        s.oracle.register_source(&src);
    }

    let alice = Address::generate(&s.env);
    s.usdc_admin.mint(&alice, &(1000 * ONE));
    s.vault.deposit(&(500 * ONE), &alice, &alice, &alice);
    let mut sleeves = Vec::new(&s.env);
    sleeves.push_back(SleeveState {
        asset_id: String::from_str(&s.env, "USDC"),
        contract_address: s.usdc_addr.clone(),
        target_weight_bps: 5000,
        band_bps: 500,
        current_balance: 500 * ONE,
        sleeve_type: SleeveType::CashStable,
        liquidity_tier: 0,
    });
    sleeves.push_back(SleeveState {
        asset_id: String::from_str(&s.env, "SPIKO_USD"),
        contract_address: gov,
        target_weight_bps: 5000,
        band_bps: 500,
        current_balance: 0,
        sleeve_type: SleeveType::UsdGovFunds,
        liquidity_tier: 1,
    });
    s.vault.set_sleeves(&sleeves);

    // The authorized pause authority (admin by default) halts the gov sleeve.
    s.oracle.trigger_circuit_breaker(&s.admin, &gov_sleeve, &Symbol::new(&s.env, "ISSUER_FREEZE"));
    assert!(s.oracle.is_sleeve_paused(&gov_sleeve));

    // Original PoC: both of these failed. The cash sleeve must keep working.
    assert!(s.vault.try_deposit(&(100 * ONE), &alice, &alice, &alice).is_ok(), "deposit blocked by an unrelated empty sleeve");
    assert!(s.vault.try_redeem(&(10 * ONE), &alice, &alice, &alice).is_ok(), "redemption blocked by an unrelated empty sleeve");
    assert_eq!(s.usdc.balance(&alice), 410 * ONE);
}

// ---------------------------------------------------------------------------
// O4 — a deviation breaker tripped only when someone READ a price. If that
// read happened inside a vault call that then reverted, the pause and its
// NAV_PAUSE event were rolled back with it. NAV-ORACLE: every circuit-breaker
// event MUST be emitted on-chain. Deviation must latch when prices change.
// ---------------------------------------------------------------------------
#[test]
fn o4_deviation_pause_latches_when_the_price_is_pushed() {
    let s = deploy_stack(); // VAULT sleeve priced by USDC_A and USDC_B at $1.00
    let vault_sleeve = Symbol::new(&s.env, "VAULT");
    let alice = Address::generate(&s.env);
    s.usdc_admin.mint(&alice, &(100 * ONE));
    s.vault.deposit(&(100 * ONE), &alice, &alice, &alice);

    // A feed diverges 10% (threshold 2%). Nobody reads a price yet.
    s.oracle.update_price(&Symbol::new(&s.env, "USDC_B"), &(ONE * 11 / 10), &200_000, &T0);
    assert!(
        s.oracle.is_sleeve_paused(&vault_sleeve),
        "deviation must latch in the same successful call that pushed the price"
    );
    assert_eq!(s.oracle.get_sleeve_config(&vault_sleeve).unwrap().pause_reason, Symbol::new(&s.env, "DEVIATION"));

    // A vault call that reverts afterwards cannot undo the pause.
    assert!(s.vault.try_redeem(&(1_000 * ONE), &alice, &alice, &alice).is_err());
    assert!(s.oracle.is_sleeve_paused(&vault_sleeve));
    assert!(s.oracle.get_deposit_nav(&vault_sleeve).is_none());
}

// ---------------------------------------------------------------------------
// O2 — update_price accepted any timestamp; a feed stamped in the future
// never became stale (NAV-ORACLE Rule 5: "a 24-hour-old price is not a price").
// ---------------------------------------------------------------------------
#[test]
fn o2_future_dated_price_is_rejected_and_cannot_dodge_staleness() {
    let s = deploy_stack(); // VAULT sleeve: USDC_A, USDC_B, 1h staleness limit
    let vault_sleeve = Symbol::new(&s.env, "VAULT");
    let far_future = T0 + 10_000_000;

    for id in ["USDC_A", "USDC_B"] {
        let res = s.oracle.try_update_price(&Symbol::new(&s.env, id), &ONE, &200_000, &far_future);
        assert!(res.is_err(), "future-dated price must be rejected");
    }

    // ~58 days later the original T0 prices are stale: pricing must hard-stop.
    s.env.ledger().set_timestamp(T0 + 5_000_000);
    assert!(s.oracle.get_deposit_nav(&vault_sleeve).is_none(), "stale feeds must not price the vault");
    assert!(s.oracle.get_collateral_nav(&vault_sleeve).is_none());
}

// ---------------------------------------------------------------------------
// O3 — a sleeve could be configured with min_valid_sources = 1, so a single
// thin feed (the YieldBlox pattern: $1 -> $107) could price the vault.
// NAV-ORACLE Rule 5 / AGENT-RULES Rule 3: fewer than 2 valid sources = hard stop.
// ---------------------------------------------------------------------------
#[test]
fn o3_single_source_configuration_is_refused() {
    let s = deploy_stack();
    let xlm_sleeve = Symbol::new(&s.env, "XLM");
    let res = s.oracle.try_configure_sleeve(&xlm_sleeve, &200, &1);
    assert!(res.is_err(), "min_valid_sources = 1 must be refused");

    // Even with only one feed registered, that feed alone can never price.
    let asset = Address::generate(&s.env);
    let mut src = oracle_source(&s.env, "ONLY_FEED", &asset, 107 * ONE);
    src.sleeve = xlm_sleeve.clone();
    s.oracle.register_source(&src);
    assert!(s.oracle.collateral_price(&asset).is_none(), "a single source must not produce a price");
    assert!(s.oracle.get_collateral_nav(&xlm_sleeve).is_none());
}

// ---------------------------------------------------------------------------
// P1 — slippage was checked as min_amount_out >= amount_in * (1 - cap) in RAW
// token units, ignoring the exchange rate. With EUR/USD = 1.08 a fair
// USDC->EURC trade was rejected and a 7.4%-loss EURC->USDC trade accepted.
// EXECUTION.md: "estimated slippage <= cap per route" (value-based).
// ---------------------------------------------------------------------------
fn usdc_eurc_policy(s: &Stack) -> Address {
    usdc_eurc_policy_with(s, (0, 10_000), (0, 10_000), "cash", 1000)
}

/// USDC + EURC policy with signed bands `(min, max)` per sleeve, EURC's policy
/// sleeve type and the liquidity floor (bps).
fn usdc_eurc_policy_with(s: &Stack, usdc_band: (u32, u32), eurc_band: (u32, u32), eurc_type: &str, floor_bps: u32) -> Address {
    usdc_eurc_policy_cfg(s, usdc_band, eurc_band, "cash", eurc_type, floor_bps, 10_000, 10_000)
}

/// Full control: USDC's policy sleeve type ("numeraire" = the vault
/// currency, decision D-A) and the single-asset / issuer caps (bps).
#[allow(clippy::too_many_arguments)]
fn usdc_eurc_policy_cfg(s: &Stack, usdc_band: (u32, u32), eurc_band: (u32, u32), usdc_type: &str, eurc_type: &str, floor_bps: u32,
    single_bps: u32, issuer_bps: u32) -> Address {
    let registry = AssetRegistryClient::new(&s.env, &s.registry_id);
    // Like Circle's real EURC issuer: revocable + clawback enabled, so balances
    // created afterwards (the vault's) can be clawed back (audit V6 test).
    let sac = s.env.register_stellar_asset_contract_v2(Address::generate(&s.env));
    sac.issuer().set_flag(soroban_sdk::testutils::IssuerFlags::RevocableFlag);
    sac.issuer().set_flag(soroban_sdk::testutils::IssuerFlags::ClawbackEnabledFlag);
    let eurc = sac.address();
    registry.add_asset(&AssetEntry {
        contract_address: eurc.clone(),
        asset_id: Symbol::new(&s.env, "EURC"),
        issuer: Symbol::new(&s.env, "CIRCLE"),
        sleeve_type: RegSleeve::Cash,
        liquidity_tier: 0,
        permissionless: true,
        oracle_sources: Vec::from_array(&s.env, [Symbol::new(&s.env, "EURC_A"), Symbol::new(&s.env, "EURC_B")]),
        eligible_jurisdictions: Vec::new(&s.env),
        blocked_jurisdictions: Vec::new(&s.env),
        investor_classes_required: Vec::new(&s.env),
        is_active: true,
        added_at: T0,
    });
    // EUR priced in USDC: two independent feeds at 1.08 under its own key.
    let eurc_key = Symbol::new(&s.env, "EURC");
    s.oracle.configure_sleeve(&eurc_key, &200, &2);
    for id in ["EURC_A", "EURC_B"] {
        let mut src = oracle_source(&s.env, id, &eurc, ONE * 108 / 100);
        src.sleeve = eurc_key.clone();
        s.oracle.register_source(&src);
    }
    let mut targets = Vec::new(&s.env);
    for (id, (lo, hi), kind) in [("USDC", usdc_band, usdc_type), ("EURC", eurc_band, eurc_type)] {
        targets.push_back(SleeveTarget {
            asset_id: Symbol::new(&s.env, id),
            target_weight_bps: 5000,
            min_band_bps: lo,
            max_band_bps: hi,
            sleeve_type: Symbol::new(&s.env, kind),
        });
    }
    let owner = Address::generate(&s.env);
    s.policy.register_policy(
        &s.vault_id, &owner, &soroban_sdk::BytesN::from_array(&s.env, &[0x77; 32]), &s.registry_id,
        &floor_bps, &single_bps, &issuer_bps, &50, &500, &targets,
    );
    eurc
}

fn one_trade(s: &Stack, a_in: &Address, a_out: &Address, amount_in: i128, min_out: i128) -> RebalanceProposal {
    let mut w = Vec::new(&s.env);
    w.push_back((Symbol::new(&s.env, "USDC"), 5000u32));
    w.push_back((Symbol::new(&s.env, "EURC"), 5000u32));
    RebalanceProposal {
        vault: s.vault_id.clone(),
        policy_hash: s.policy.get_policy_hash(&s.vault_id),
        operations: Vec::from_array(&s.env, [TradeOperation {
            asset_in: a_in.clone(),
            asset_out: a_out.clone(),
            amount_in,
            min_amount_out: min_out,
            route: TradeRoute::Soroswap,
        }]),
        weights_after: w,
        deadline: T0 + 600,
        proposer: s.admin.clone(),
    }
}

#[test]
fn p1_slippage_is_measured_in_value_not_token_units() {
    let s = deploy_stack();
    let eurc = usdc_eurc_policy(&s);

    // 1000 USDC is worth 925.93 EURC at 1.08; min_out 925 = ~0.1% slippage (cap 0.5%).
    let fair = s.policy.validate_rebalance(&s.vault_id, &one_trade(&s, &s.usdc_addr, &eurc, 1000 * ONE, 925 * ONE));
    assert!(fair.is_valid, "fair USDC->EURC trade must be accepted (code {})", fair.code);

    // 1000 EURC is worth 1080 USDC; accepting 1000 USDC = 7.4% loss.
    let bad = s.policy.validate_rebalance(&s.vault_id, &one_trade(&s, &eurc, &s.usdc_addr, 1000 * ONE, 1000 * ONE));
    assert!(!bad.is_valid, "7.4%-loss EURC->USDC trade must be rejected");
}

// ---------------------------------------------------------------------------
// P2 — the issuer cap inferred the issuer from the asset_id prefix, so USDC
// and EURC (both Circle) counted as different issuers and Circle could exceed
// its cap. REGISTRY.md models the issuer per asset; the cap must use it.
// ---------------------------------------------------------------------------
#[test]
fn p2_issuer_cap_counts_all_assets_of_the_same_issuer() {
    let s = deploy_stack();
    let eurc = usdc_eurc_policy_with_caps(&s, 4000); // issuer cap 40%
    let _ = eurc;
    let mut w = Vec::new(&s.env);
    w.push_back((Symbol::new(&s.env, "USDC"), 3000u32)); // Circle
    w.push_back((Symbol::new(&s.env, "EURC"), 3000u32)); // Circle
    w.push_back((Symbol::new(&s.env, "BLEND_USDC_SUPPLY"), 4000u32)); // Blend
    let proposal = RebalanceProposal {
        vault: s.vault_id.clone(),
        policy_hash: s.policy.get_policy_hash(&s.vault_id),
        operations: Vec::new(&s.env),
        weights_after: w,
        deadline: T0 + 600,
        proposer: s.admin.clone(),
    };
    let r = s.policy.validate_rebalance(&s.vault_id, &proposal);
    assert!(!r.is_valid, "Circle at 60% must breach a 40% issuer cap");
    assert_eq!(r.message, Symbol::new(&s.env, "ISSUER_CAP_EXCEEDED"));
}

fn usdc_eurc_policy_with_caps(s: &Stack, max_issuer_bps: u32) -> Address {
    let registry = AssetRegistryClient::new(&s.env, &s.registry_id);
    let mut eurc = Address::generate(&s.env);
    for (id, st) in [("EURC", RegSleeve::Cash), ("BLEND_USDC_SUPPLY", RegSleeve::Lending)] {
        let addr = s.env.register_stellar_asset_contract_v2(Address::generate(&s.env)).address();
        if id == "EURC" {
            eurc = addr.clone();
        }
        registry.add_asset(&AssetEntry {
            contract_address: addr,
            asset_id: Symbol::new(&s.env, id),
            issuer: Symbol::new(&s.env, if id == "EURC" { "CIRCLE" } else { "BLEND" }),
            sleeve_type: st,
            liquidity_tier: 0,
            permissionless: true,
            oracle_sources: Vec::from_array(&s.env, [Symbol::new(&s.env, "SRC_A"), Symbol::new(&s.env, "SRC_B")]),
            eligible_jurisdictions: Vec::new(&s.env),
            blocked_jurisdictions: Vec::new(&s.env),
            investor_classes_required: Vec::new(&s.env),
            is_active: true,
            added_at: T0,
        });
    }
    let mut targets = Vec::new(&s.env);
    for (id, st) in [("USDC", "cash"), ("EURC", "cash"), ("BLEND_USDC_SUPPLY", "lending")] {
        targets.push_back(SleeveTarget {
            asset_id: Symbol::new(&s.env, id),
            target_weight_bps: 3333,
            min_band_bps: 0,
            max_band_bps: 10_000,
            sleeve_type: Symbol::new(&s.env, st),
        });
    }
    s.policy.register_policy(
        &s.vault_id, &Address::generate(&s.env), &soroban_sdk::BytesN::from_array(&s.env, &[0x22; 32]),
        &s.registry_id, &1000, &10_000, &max_issuer_bps, &50, &500, &targets,
    );
    eurc
}

// ---------------------------------------------------------------------------
// M1a — a rebalance could BUY an asset that is not in the signed policy, as
// long as the claimed weights_after omitted it. EXECUTION.md: "no excluded
// asset is bought". The signed sleeve list is the allow-list.
// ---------------------------------------------------------------------------
#[test]
fn m1_rebalance_cannot_buy_an_asset_outside_the_signed_policy() {
    let s = deploy_stack();
    let _eurc = usdc_eurc_policy(&s); // signed sleeves: USDC, EURC
    // A registered, properly priced asset the owner did NOT sign up for.
    let registry = AssetRegistryClient::new(&s.env, &s.registry_id);
    let jqqq = s.env.register_stellar_asset_contract_v2(Address::generate(&s.env)).address();
    registry.add_asset(&AssetEntry {
        contract_address: jqqq.clone(),
        asset_id: Symbol::new(&s.env, "JH_JQQQ"),
        issuer: Symbol::new(&s.env, "JANUS_HENDERSON"),
        sleeve_type: RegSleeve::Equity,
        liquidity_tier: 2,
        permissionless: true,
        oracle_sources: Vec::from_array(&s.env, [Symbol::new(&s.env, "JQQQ_A"), Symbol::new(&s.env, "JQQQ_B")]),
        eligible_jurisdictions: Vec::new(&s.env),
        blocked_jurisdictions: Vec::new(&s.env),
        investor_classes_required: Vec::new(&s.env),
        is_active: true,
        added_at: T0,
    });
    let key = Symbol::new(&s.env, "JQQQ");
    s.oracle.configure_sleeve(&key, &200, &2);
    for id in ["JQQQ_A", "JQQQ_B"] {
        let mut src = oracle_source(&s.env, id, &jqqq, 50 * ONE);
        src.sleeve = key.clone();
        s.oracle.register_source(&src);
    }

    // Fairly priced trade into JQQQ (1000 USDC -> 19.95 JQQQ at $50, 0.25% slippage).
    let r = s.policy.validate_rebalance(&s.vault_id, &one_trade(&s, &s.usdc_addr, &jqqq, 1000 * ONE, 1995 * ONE / 100));
    assert!(!r.is_valid, "buying an asset outside the signed policy must be rejected");
    assert_eq!(r.message, Symbol::new(&s.env, "ASSET_NOT_IN_POLICY"));
}

// ---------------------------------------------------------------------------
// P4 (owner decision D-E) — an owner's amendment took effect immediately for
// every depositor of a shared vault. Amendments must wait a notice period so
// holders can exit under the terms they signed up for.
// ---------------------------------------------------------------------------
#[test]
fn p4_amendment_does_not_take_effect_before_the_notice_period() {
    let s = deploy_stack();
    let owner = Address::generate(&s.env);
    let signed = soroban_sdk::BytesN::from_array(&s.env, &[0x41; 32]);
    let amended = soroban_sdk::BytesN::from_array(&s.env, &[0x42; 32]);
    let targets = cash_only_targets(&s.env);
    s.env.mock_all_auths();
    s.policy.register_policy(
        &s.vault_id, &owner, &signed, &s.registry_id, &1000, &10_000, &10_000, &50, &500, &targets,
    );

    // Owner signs an amendment that drops the liquidity floor to 0.
    s.policy.update_policy(&s.vault_id, &amended, &0, &10_000, &10_000, &50, &500, &targets);

    // Depositors are still protected by the terms they joined under.
    assert_eq!(s.policy.get_policy_hash(&s.vault_id), signed, "amendment must not apply immediately");
    assert_eq!(s.policy.get_policy_config(&s.vault_id).unwrap().min_liquidity_sleeve_bps, 1000);

    // Holders can still exit under the old terms during the notice period.
    let holder = Address::generate(&s.env);
    s.usdc_admin.mint(&holder, &(100 * ONE));
    s.vault.deposit(&(100 * ONE), &holder, &holder, &holder);
    s.env.ledger().set_timestamp(T0 + constella_policy::PROTOCOL_MIN_NOTICE_SECONDS - 1);
    assert!(s.policy.try_activate_policy_update(&s.vault_id).is_err(), "one second early");
    let out = s.vault.redeem(&(100 * ONE), &holder, &holder, &holder);
    assert_eq!(out, 100 * ONE, "holder exits in full under the old terms during the notice period");

    // After the notice period anyone may finalize it - no signatures needed.
    s.env.ledger().set_timestamp(T0 + constella_policy::PROTOCOL_MIN_NOTICE_SECONDS);
    s.env.set_auths(&[]);
    s.policy.activate_policy_update(&s.vault_id);
    assert_eq!(s.policy.get_policy_hash(&s.vault_id), amended);
    assert_eq!(s.policy.get_policy_config(&s.vault_id).unwrap().min_liquidity_sleeve_bps, 0);
}

// ---------------------------------------------------------------------------
// W3 (caps) — the vault accepted unlimited deposits. AGENT-RULES Rule 6: all
// new contracts start with TVL caps and per-user caps; ROADMAP 3.2: $1M TVL cap.
// ---------------------------------------------------------------------------
#[test]
fn w3_deposits_are_capped() {
    let s = deploy_stack();
    let whale = Address::generate(&s.env);
    let huge = 10_000_000 * ONE; // $10M
    s.usdc_admin.mint(&whale, &huge);

    assert!(s.vault.max_deposit(&whale) < i128::MAX, "max_deposit must report a finite cap");
    assert!(s.vault.try_deposit(&huge, &whale, &whale, &whale).is_err(), "a $10M deposit must exceed the caps");
    assert_eq!(s.usdc.balance(&whale), huge, "rejected deposit moves no funds");
}

// ---------------------------------------------------------------------------
// W7 — the Collateral Passport hard-coded a 2% haircut (98% LTV) for every
// basket and reported every address as an eligible liquidator.
// COLLATERAL-PASSPORT Pillar 3 (haircut from composition) and Pillar 4 /
// VAULT-DESIGN (permissioned constituents need compliant liquidators).
// ---------------------------------------------------------------------------
#[test]
fn w7_passport_is_derived_from_the_basket_not_hard_coded() {
    let s = deploy_stack_with(false);
    let alice = Address::generate(&s.env);
    s.usdc_admin.mint(&alice, &(1000 * ONE));
    s.vault.deposit(&(1000 * ONE), &alice, &alice, &alice);

    // A 100% USDC basket is a "High-Cash Basket": 10% haircut, 90% LTV.
    let sheet = s.vault.get_risk_sheet();
    assert_eq!(sheet.recommended_haircut_bps, 1000, "cash basket haircut per Pillar 3");
    assert_eq!(sheet.recommended_ltv_bps, 9000);

    // Add a permissioned constituent (KYC'd fund token): random addresses are
    // no longer eligible liquidators.
    let registry = AssetRegistryClient::new(&s.env, &s.registry_id);
    let benji = s.env.register_stellar_asset_contract_v2(Address::generate(&s.env)).address();
    registry.add_asset(&AssetEntry {
        contract_address: benji.clone(),
        asset_id: Symbol::new(&s.env, "FRANKLIN_BENJI"),
        issuer: Symbol::new(&s.env, "FRANKLIN_TEMPLETON"),
        sleeve_type: RegSleeve::UsdGovFund,
        liquidity_tier: 1,
        permissionless: false,
        oracle_sources: Vec::from_array(&s.env, [Symbol::new(&s.env, "BENJI_A"), Symbol::new(&s.env, "BENJI_B")]),
        eligible_jurisdictions: Vec::new(&s.env),
        blocked_jurisdictions: Vec::new(&s.env),
        investor_classes_required: Vec::new(&s.env),
        is_active: true,
        added_at: T0,
    });
    let mut sleeves = Vec::new(&s.env);
    sleeves.push_back(SleeveState {
        asset_id: String::from_str(&s.env, "USDC"),
        contract_address: s.usdc_addr.clone(),
        target_weight_bps: 5000,
        band_bps: 500,
        current_balance: 1000 * ONE,
        sleeve_type: SleeveType::CashStable,
        liquidity_tier: 0,
    });
    sleeves.push_back(SleeveState {
        asset_id: String::from_str(&s.env, "FRANKLIN_BENJI"),
        contract_address: benji,
        target_weight_bps: 5000,
        band_bps: 500,
        current_balance: 0,
        sleeve_type: SleeveType::UsdGovFunds,
        liquidity_tier: 1,
    });
    s.vault.set_sleeves(&sleeves);
    assert!(!s.vault.is_eligible_liquidator(&Address::generate(&s.env)), "gated basket: no unverified liquidators");
}

// ---------------------------------------------------------------------------
// V5 — if the oracle had sources under the pseudo-sleeve "VAULT", the vault
// used them AS its share price and ignored what it actually holds, so the
// oracle admin could set NAV per share. VAULT-DESIGN: shares are priced from
// the vault's holdings; NAV-ORACLE: the vault PUBLISHES its NAV (output only).
// ---------------------------------------------------------------------------
#[test]
fn v5_share_price_comes_from_holdings_not_an_oracle_override() {
    let s = deploy_stack_with(false);
    let vault_key = Symbol::new(&s.env, "VAULT");
    // Oracle admin publishes a $2.00 "share price" with two consistent feeds.
    s.oracle.configure_sleeve(&vault_key, &200, &2);
    let dummy = Address::generate(&s.env);
    for id in ["OVERRIDE_A", "OVERRIDE_B"] {
        let mut src = oracle_source(&s.env, id, &dummy, 2 * ONE);
        src.sleeve = vault_key.clone();
        s.oracle.register_source(&src);
    }

    // The vault holds only USDC: a share is worth exactly $1.00.
    assert_eq!(s.vault.get_nav_deposit().unwrap().price, ONE, "deposit NAV must come from holdings");
    assert_eq!(s.vault.get_nav_conservative().unwrap().price, ONE);
    let alice = Address::generate(&s.env);
    s.usdc_admin.mint(&alice, &(100 * ONE));
    assert_eq!(s.vault.deposit(&(100 * ONE), &alice, &alice, &alice), 100 * ONE, "100 USDC buys 100 shares, not 50");
    assert_eq!(s.vault.redeem(&(100 * ONE), &alice, &alice, &alice), 100 * ONE);
}

// ---------------------------------------------------------------------------
// M3 — every contract had a public, unauthenticated `initialize`. Between
// deployment and initialization anyone could call it first and become admin.
// Fix: Soroban constructors (`__constructor`) run inside the deployment itself.
// ---------------------------------------------------------------------------
fn stranger_initializes(env: &Env, contract: &Address, args: soroban_sdk::Vec<soroban_sdk::Val>) -> bool {
    matches!(
        env.try_invoke_contract::<(), soroban_sdk::Error>(contract, &Symbol::new(env, "initialize"), args),
        Ok(Ok(()))
    )
}

#[test]
fn m3_fresh_deployments_cannot_be_taken_over() {
    let env = Env::default();
    env.ledger().set_timestamp(T0);
    let attacker = Address::generate(&env);
    let usdc = env.register_stellar_asset_contract_v2(Address::generate(&env)).address();

    let owner = Address::generate(&env);
    let registry = env.register(AssetRegistry, (owner.clone(),));
    assert!(!stranger_initializes(&env, &registry, (attacker.clone(),).into_val(&env)), "registry hijack");
    // The numéraire is in the closed universe before any vault uses it (audit M4).
    env.mock_all_auths();
    AssetRegistryClient::new(&env, &registry).add_asset(&AssetEntry {
        contract_address: usdc.clone(),
        asset_id: Symbol::new(&env, "USDC"),
        issuer: Symbol::new(&env, "CIRCLE"),
        sleeve_type: RegSleeve::Cash,
        liquidity_tier: 0,
        permissionless: true,
        oracle_sources: Vec::from_array(&env, [Symbol::new(&env, "USDC_A"), Symbol::new(&env, "USDC_B")]),
        eligible_jurisdictions: Vec::new(&env),
        blocked_jurisdictions: Vec::new(&env),
        investor_classes_required: Vec::new(&env),
        is_active: true,
        added_at: T0,
    });
    env.set_auths(&[]);

    let oracle = env.register(NavOracle, (owner.clone(), usdc.clone(), 7u32, 300u32));
    assert!(!stranger_initializes(&env, &oracle, (attacker.clone(), usdc.clone(), 7u32, 300u32).into_val(&env)), "oracle hijack");

    let policy = env.register(PolicyContract, (owner.clone(), oracle.clone()));
    assert!(!stranger_initializes(&env, &policy, (attacker.clone(), oracle.clone()).into_val(&env)), "policy hijack");

    let legit = VaultConfig {
        admin: owner.clone(),
        pause_authority: owner.clone(),
        numeraire: usdc,
        policy_contract: policy,
        oracle_contract: oracle,
        registry_contract: registry,
        treasury: owner.clone(),
        performance_fee_bps: 10,
        tvl_cap: 1_000_000 * ONE,
        per_user_cap: 100_000 * ONE,
    };
    let vault = env.register(StrategyVault, (legit.clone(), String::from_str(&env, "V"), String::from_str(&env, "V"), 7u32));
    let mut hostile = legit.clone();
    hostile.admin = attacker.clone();
    hostile.treasury = attacker.clone();
    hostile.performance_fee_bps = 1_000; // the maximum valid fee (D-D)
    let args = (hostile, String::from_str(&env, "Evil"), String::from_str(&env, "EVIL"), 7u32).into_val(&env);
    assert!(!stranger_initializes(&env, &vault, args), "vault hijack");
    assert_eq!(StrategyVaultClient::new(&env, &vault).get_config(), legit, "configuration unchanged");
}

// ---------------------------------------------------------------------------
// M4 — the vault always labelled its cash sleeve "USDC", even for a EURC
// vault, and accepted any token as numéraire. VAULT-DESIGN: numéraire is USDC
// or EURC; README Closed Universe: only registered, active assets are used.
// ---------------------------------------------------------------------------
fn eur_vault_config(env: &Env, admin: &Address, numeraire: &Address, registry: &Address) -> VaultConfig {
    let oracle = env.register(NavOracle, (admin.clone(), numeraire.clone(), 7u32, 300u32));
    let policy = env.register(PolicyContract, (admin.clone(), oracle.clone()));
    VaultConfig {
        admin: admin.clone(),
        pause_authority: admin.clone(),
        numeraire: numeraire.clone(),
        policy_contract: policy,
        oracle_contract: oracle,
        registry_contract: registry.clone(),
        treasury: admin.clone(),
        performance_fee_bps: 0,
        tvl_cap: 1_000_000 * ONE,
        per_user_cap: 100_000 * ONE,
    }
}

#[test]
fn m4_cash_sleeve_is_named_from_the_registry_and_numeraire_must_be_registered() {
    let env = Env::default();
    env.mock_all_auths();
    env.ledger().set_timestamp(T0);
    let admin = Address::generate(&env);
    let registry_id = env.register(AssetRegistry, (admin.clone(),));
    let eurc = env.register_stellar_asset_contract_v2(Address::generate(&env)).address();
    AssetRegistryClient::new(&env, &registry_id).add_asset(&AssetEntry {
        contract_address: eurc.clone(),
        asset_id: Symbol::new(&env, "EURC"),
        issuer: Symbol::new(&env, "CIRCLE"),
        sleeve_type: RegSleeve::Cash,
        liquidity_tier: 0,
        permissionless: true,
        oracle_sources: Vec::from_array(&env, [Symbol::new(&env, "EURC_A"), Symbol::new(&env, "EURC_B")]),
        eligible_jurisdictions: Vec::new(&env),
        blocked_jurisdictions: Vec::new(&env),
        investor_classes_required: Vec::new(&env),
        is_active: true,
        added_at: T0,
    });

    let cfg = eur_vault_config(&env, &admin, &eurc, &registry_id);
    let vault = env.register(StrategyVault, (cfg, String::from_str(&env, "Euro Vault"), String::from_str(&env, "cEUR"), 7u32));
    let cash = StrategyVaultClient::new(&env, &vault).get_sleeves().get(0).unwrap();
    assert_eq!(cash.asset_id, String::from_str(&env, "EURC"), "a EURC vault's cash sleeve must be labelled EURC");

    // A token that is not in the closed universe cannot be the numéraire.
    let rogue = env.register_stellar_asset_contract_v2(Address::generate(&env)).address();
    let cfg = eur_vault_config(&env, &admin, &rogue, &registry_id);
    let deployed = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        env.register(StrategyVault, (cfg, String::from_str(&env, "Rogue"), String::from_str(&env, "R"), 7u32))
    }));
    assert!(deployed.is_err(), "an unregistered numéraire must make deployment fail");
}

// ---------------------------------------------------------------------------
// W2 — share ledger lived in instance storage with no TTL management: one
// ever-growing entry loaded on every call, archived after the default TTL.
// W6 — share token was not SEP-41 complete.
// ---------------------------------------------------------------------------
/// (topics, data) of every event the vault emitted in the last invocation.
fn vault_events(s: &Stack) -> std::vec::Vec<(std::vec::Vec<soroban_sdk::xdr::ScVal>, soroban_sdk::xdr::ScVal)> {
    use soroban_sdk::testutils::Events as _;
    use soroban_sdk::xdr::ContractEventBody;
    let mut out = std::vec::Vec::new();
    for e in s.env.events().all().filter_by_contract(&s.vault_id).events() {
        let ContractEventBody::V0(body) = &e.body;
        out.push((body.topics.iter().cloned().collect(), body.data.clone()));
    }
    out
}

fn sym(name: &str) -> soroban_sdk::xdr::ScVal {
    soroban_sdk::xdr::ScVal::Symbol(name.try_into().unwrap())
}

fn sc(env: &Env, a: &Address) -> soroban_sdk::xdr::ScVal {
    soroban_sdk::xdr::ScVal::try_from_val(env, &a.to_val()).unwrap()
}

fn i128_val(v: i128) -> soroban_sdk::xdr::ScVal {
    soroban_sdk::xdr::ScVal::I128(soroban_sdk::xdr::Int128Parts { hi: (v >> 64) as i64, lo: v as u64 })
}

fn contract_error(code: u32) -> soroban_sdk::Error {
    soroban_sdk::Error::from_contract_error(code)
}

#[test]
fn w2_share_ledger_is_persistent_per_holder_with_ttl() {
    use stellar_tokens::fungible::{total_supply::TotalSupplyStorageKey, FungibleStorageKey, BALANCE_TTL_THRESHOLD};
    use soroban_sdk::testutils::storage::Persistent as _;
    let s = deploy_stack();
    let alice = Address::generate(&s.env);
    s.usdc_admin.mint(&alice, &(100 * ONE));
    s.vault.deposit(&(100 * ONE), &alice, &alice, &alice);
    // OZ extends a balance entry's TTL whenever it is accessed (a new entry
    // starts at the network minimum: 4096 ledgers here, ~120 days on mainnet).
    assert_eq!(s.vault.balance(&alice), 100 * ONE);

    s.env.as_contract(&s.vault_id, || {
        let bal_key = FungibleStorageKey::Balance(alice.clone());
        let p = s.env.storage().persistent();
        assert_eq!(p.get::<_, i128>(&bal_key), Some(100 * ONE), "balance must be a persistent per-holder entry");
        assert!(p.get_ttl(&bal_key) >= BALANCE_TTL_THRESHOLD, "balance TTL not extended on access");
        assert_eq!(p.get::<_, i128>(&TotalSupplyStorageKey::TotalSupply), Some(100 * ONE));
    });
}

#[test]
fn w2_instance_storage_does_not_grow_with_the_number_of_holders() {
    use soroban_sdk::testutils::storage::{Instance as _, Persistent as _};
    let s = deploy_stack();
    let instance_len = |s: &Stack| s.env.as_contract(&s.vault_id, || s.env.storage().instance().all().len());
    let first = Address::generate(&s.env);
    s.usdc_admin.mint(&first, &(10 * ONE));
    s.vault.deposit(&(10 * ONE), &first, &first, &first);
    let baseline = instance_len(&s);

    // Every call loads the whole instance entry, and entries are size-capped:
    // per-holder state must not live there.
    for _ in 0..20 {
        let holder = Address::generate(&s.env);
        s.usdc_admin.mint(&holder, &(10 * ONE));
        s.vault.deposit(&(10 * ONE), &holder, &holder, &holder);
        let until = s.env.ledger().sequence() + 1_000;
        s.vault.approve(&holder, &first, &ONE, &until);
    }
    assert_eq!(instance_len(&s), baseline, "per-holder state leaked into instance storage");
    assert!(s.env.as_contract(&s.vault_id, || s.env.storage().instance().get_ttl()) > 0);
    let persisted = s.env.as_contract(&s.vault_id, || s.env.storage().persistent().all().len());
    assert!(persisted >= 21, "each holder balance must be its own persistent entry");
}

#[test]
fn w6_approve_validates_live_until_ledger_and_reports_it() {
    let s = deploy_stack();
    let owner = Address::generate(&s.env);
    let spender = Address::generate(&s.env);
    let seq = s.env.ledger().sequence();

    // Already expired.
    authorize(&s, &owner, "approve", (owner.clone(), spender.clone(), 10 * ONE, seq - 1).into_val(&s.env));
    assert!(s.vault.try_approve(&owner, &spender, &(10 * ONE), &(seq - 1)).is_err());
    // Beyond the network's maximum entry lifetime.
    let too_far = s.env.ledger().max_live_until_ledger() + 1;
    authorize(&s, &owner, "approve", (owner.clone(), spender.clone(), 10 * ONE, too_far).into_val(&s.env));
    assert!(s.vault.try_approve(&owner, &spender, &(10 * ONE), &too_far).is_err());
    assert_eq!(s.vault.allowance(&owner, &spender), 0);

    // Valid approval: SEP-41 event data is [amount, live_until_ledger].
    let until = seq + 1_000;
    authorize(&s, &owner, "approve", (owner.clone(), spender.clone(), 10 * ONE, until).into_val(&s.env));
    s.vault.approve(&owner, &spender, &(10 * ONE), &until);
    assert_eq!(s.env.auths()[0].0, owner);
    let data = soroban_sdk::xdr::ScVal::Vec(Some(
        std::vec![i128_val(10 * ONE), soroban_sdk::xdr::ScVal::U32(until)].try_into().unwrap(),
    ));
    assert_eq!(
        vault_events(&s),
        std::vec![(std::vec![sym("approve"), sc(&s.env, &owner), sc(&s.env, &spender)], data)]
    );
    assert_eq!(s.vault.allowance(&owner, &spender), 10 * ONE);

    // The allowance lapses after live_until_ledger.
    s.env.ledger().set_sequence_number(until + 1);
    assert_eq!(s.vault.allowance(&owner, &spender), 0);
}

#[test]
fn w6_holder_can_burn_and_spender_can_burn_from_within_allowance() {
    let s = deploy_stack();
    let alice = Address::generate(&s.env);
    let spender = Address::generate(&s.env);
    let stranger = Address::generate(&s.env);
    s.usdc_admin.mint(&alice, &(100 * ONE));
    s.vault.deposit(&(100 * ONE), &alice, &alice, &alice);

    // A stranger cannot burn someone else's shares.
    authorize(&s, &stranger, "burn", (alice.clone(), ONE).into_val(&s.env));
    assert!(s.vault.try_burn(&alice, &ONE).is_err());

    authorize(&s, &alice, "burn", (alice.clone(), 10 * ONE).into_val(&s.env));
    s.vault.burn(&alice, &(10 * ONE));
    assert_eq!(s.env.auths()[0].0, alice);
    assert_eq!(
        vault_events(&s),
        std::vec![(std::vec![sym("burn"), sc(&s.env, &alice)], i128_val(10 * ONE))]
    );
    assert_eq!(s.vault.balance(&alice), 90 * ONE);
    assert_eq!(s.vault.total_supply(), 90 * ONE);

    // Cannot burn more than held.
    authorize(&s, &alice, "burn", (alice.clone(), 91 * ONE).into_val(&s.env));
    assert_eq!(s.vault.try_burn(&alice, &(91 * ONE)).err().unwrap().unwrap(), contract_error(6));

    let until = s.env.ledger().sequence() + 1_000;
    s.env.mock_all_auths();
    s.vault.approve(&alice, &spender, &(20 * ONE), &until);

    authorize(&s, &spender, "burn_from", (spender.clone(), alice.clone(), 15 * ONE).into_val(&s.env));
    s.vault.burn_from(&spender, &alice, &(15 * ONE));
    assert_eq!(s.env.auths()[0].0, spender);
    assert_eq!(
        vault_events(&s),
        std::vec![(std::vec![sym("burn"), sc(&s.env, &alice)], i128_val(15 * ONE))]
    );
    assert_eq!(s.vault.allowance(&alice, &spender), 5 * ONE);
    assert_eq!(s.vault.balance(&alice), 75 * ONE);
    assert_eq!(s.vault.total_supply(), 75 * ONE);

    // Cannot exceed the remaining allowance.
    authorize(&s, &spender, "burn_from", (spender.clone(), alice.clone(), 6 * ONE).into_val(&s.env));
    assert_eq!(
        s.vault.try_burn_from(&spender, &alice, &(6 * ONE)).err().unwrap().unwrap(),
        contract_error(7)
    );
}

#[test]
fn w6_fee_shares_are_announced_with_a_mint_event() {
    // D-D: a fee only exists when the vault made a real profit - here EURC
    // bought through real Soroswap appreciates 2 % over a year.
    let r = dd::funded();
    let alice = r.depositor.clone();
    let bob = Address::generate(&r.s.env);
    assert_eq!(r.s.vault.balance(&r.s.treasury), 0);
    dd::price(&r, ONE * 11_016 / 10_000, r.s.vault.get_last_fee_accrual() + dd::YEAR);
    authorize(&r.s, &alice, "transfer", (alice.clone(), bob.clone(), ONE).into_val(&r.s.env));
    r.s.vault.transfer(&alice, &bob, &ONE);
    let events = vault_events(&r.s); // events of the transfer call only

    let fee = r.s.vault.balance(&r.s.treasury);
    assert!(fee > 0, "fee must have accrued");
    let mints: std::vec::Vec<_> = events.iter().filter(|(t, _)| t[0] == sym("mint")).cloned().collect();
    assert_eq!(mints, std::vec![(std::vec![sym("mint"), sc(&r.s.env, &r.s.treasury)], i128_val(fee))]);
    assert!(events.iter().any(|(t, _)| t[0] == sym("FEE_ACCRUAL")), "FEE_ACCRUAL announced");
    assert_eq!(
        r.s.vault.balance(&alice) + r.s.vault.balance(&bob) + fee,
        r.s.vault.total_supply(),
        "sum of balances must equal total supply"
    );
}

// ---------------------------------------------------------------------------
// W4.2b — SEP-41 v0.5 `transfer(from, to: MuxedAddress, amount)`: exchanges
// and custodians credit customers by muxed id; a plain-Address-only transfer
// cannot receive to them.
// ---------------------------------------------------------------------------
#[test]
fn w6_transfer_accepts_a_muxed_destination_and_reports_its_id() {
    use soroban_sdk::testutils::MuxedAddress as _;
    use soroban_sdk::xdr::{ScMap, ScMapEntry, ScVal};
    let s = deploy_stack();
    let alice = Address::generate(&s.env);
    s.usdc_admin.mint(&alice, &(100 * ONE));
    s.vault.deposit(&(100 * ONE), &alice, &alice, &alice);

    // Only accounts (G...) can be muxed; generate an account-based M... address.
    let muxed = soroban_sdk::MuxedAddress::new(soroban_sdk::MuxedAddress::generate(&s.env), 42);
    let custodian = muxed.address();
    assert_eq!(muxed.id(), Some(42));
    authorize(&s, &alice, "transfer", (alice.clone(), muxed.clone(), 10 * ONE).into_val(&s.env));
    s.vault.transfer(&alice, &muxed, &(10 * ONE));
    assert_eq!(s.env.auths()[0].0, alice);

    let data = ScVal::Map(Some(ScMap(
        std::vec![
            ScMapEntry { key: sym("amount"), val: i128_val(10 * ONE) },
            ScMapEntry { key: sym("to_muxed_id"), val: ScVal::U64(42) },
        ]
        .try_into()
        .unwrap(),
    )));
    assert_eq!(
        vault_events(&s),
        std::vec![(std::vec![sym("transfer"), sc(&s.env, &alice), sc(&s.env, &custodian)], data)]
    );
    // Shares land on the underlying account; the id is routing metadata only.
    assert_eq!(s.vault.balance(&custodian), 10 * ONE);
    assert_eq!(s.vault.balance(&alice), 90 * ONE);
    assert_eq!(s.vault.total_supply(), 100 * ONE);
}

// ---------------------------------------------------------------------------
// W4.2b — SEP-56 v0.1.2 conformance: deposit/mint take (receiver, from,
// operator), withdraw/redeem take (receiver, owner, operator), operator
// authorizes; preview_* and query_asset exist. A third-party operator may only
// move `from`'s numeraire under an allowance `from` granted on the numeraire,
// and may only burn `owner`'s shares under an allowance on the vault shares.
// ---------------------------------------------------------------------------
fn authorize_tree(s: &Stack, who: &Address, fn_name: &'static str, args: Vec<soroban_sdk::Val>, subs: &[MockAuthInvoke]) {
    s.env.mock_auths(&[MockAuth {
        address: who,
        invoke: &MockAuthInvoke { contract: &s.vault_id, fn_name, args, sub_invokes: subs },
    }]);
}

fn assets_shares_map(assets: i128, shares: i128) -> soroban_sdk::xdr::ScVal {
    use soroban_sdk::xdr::{ScMap, ScMapEntry, ScVal};
    ScVal::Map(Some(ScMap(
        std::vec![
            ScMapEntry { key: sym("assets"), val: i128_val(assets) },
            ScMapEntry { key: sym("shares"), val: i128_val(shares) },
        ]
        .try_into()
        .unwrap(),
    )))
}

#[test]
fn sep56_operator_deposits_only_from_a_payer_who_approved_it() {
    let s = deploy_stack();
    assert_eq!(s.vault.query_asset(), s.usdc_addr);
    let payer = Address::generate(&s.env);
    let operator = Address::generate(&s.env);
    let receiver = Address::generate(&s.env);
    s.usdc_admin.mint(&payer, &(100 * ONE));
    let amt = 100 * ONE;
    let pull: Vec<soroban_sdk::Val> = (operator.clone(), payer.clone(), s.vault_id.clone(), amt).into_val(&s.env);
    let sub = [MockAuthInvoke { contract: &s.usdc_addr, fn_name: "transfer_from", args: pull, sub_invokes: &[] }];
    let args: Vec<soroban_sdk::Val> = (amt, receiver.clone(), payer.clone(), operator.clone()).into_val(&s.env);

    // No numeraire allowance from the payer: the operator cannot spend its funds.
    authorize_tree(&s, &operator, "deposit", args.clone(), &sub);
    assert!(s.vault.try_deposit(&amt, &receiver, &payer, &operator).is_err());
    assert_eq!(s.usdc.balance(&payer), amt);

    let until = s.env.ledger().sequence() + 1_000;
    s.env.mock_all_auths();
    s.usdc.approve(&payer, &operator, &amt, &until);

    // Only the operator signs this call.
    authorize_tree(&s, &operator, "deposit", args, &sub);
    let shares = s.vault.deposit(&amt, &receiver, &payer, &operator);
    assert!(s.env.auths().iter().all(|(a, _)| *a == operator), "only the operator may sign");
    assert_eq!(
        vault_events(&s).into_iter().filter(|(t, _)| t[0] == sym("deposit")).collect::<std::vec::Vec<_>>(),
        std::vec![(
            std::vec![sym("deposit"), sc(&s.env, &operator), sc(&s.env, &payer), sc(&s.env, &receiver)],
            assets_shares_map(amt, shares)
        )]
    );
    assert_eq!(s.vault.balance(&receiver), shares);
    assert_eq!(s.vault.balance(&operator), 0);
    assert_eq!(s.usdc.balance(&payer), 0);
    assert_eq!(s.usdc.balance(&s.vault_id), amt);
}

#[test]
fn sep56_operator_redeems_only_within_the_owners_share_allowance() {
    let s = deploy_stack();
    let owner = Address::generate(&s.env);
    let operator = Address::generate(&s.env);
    let receiver = Address::generate(&s.env);
    s.usdc_admin.mint(&owner, &(100 * ONE));
    s.vault.deposit(&(100 * ONE), &owner, &owner, &owner);

    // No share allowance: rejected with the vault's allowance error.
    let args: Vec<soroban_sdk::Val> = (20 * ONE, receiver.clone(), owner.clone(), operator.clone()).into_val(&s.env);
    authorize_tree(&s, &operator, "redeem", args.clone(), &[]);
    assert_eq!(
        s.vault.try_redeem(&(20 * ONE), &receiver, &owner, &operator).err().unwrap().unwrap(),
        contract_error(7)
    );

    let until = s.env.ledger().sequence() + 1_000;
    s.env.mock_all_auths(); // setup: the owner grants the share allowance
    s.vault.approve(&owner, &operator, &(30 * ONE), &until);
    authorize_tree(&s, &operator, "redeem", args, &[]);
    let assets = s.vault.redeem(&(20 * ONE), &receiver, &owner, &operator);
    assert_eq!(s.env.auths().len(), 1);
    assert_eq!(s.env.auths()[0].0, operator);
    assert_eq!(
        vault_events(&s).into_iter().filter(|(t, _)| t[0] == sym("withdraw")).collect::<std::vec::Vec<_>>(),
        std::vec![(
            std::vec![sym("withdraw"), sc(&s.env, &operator), sc(&s.env, &receiver), sc(&s.env, &owner)],
            assets_shares_map(assets, 20 * ONE)
        )]
    );
    assert_eq!(s.usdc.balance(&receiver), assets);
    assert_eq!(s.vault.balance(&owner), 80 * ONE);
    assert_eq!(s.vault.allowance(&owner, &operator), 10 * ONE);

    // withdraw also spends the allowance; 10 shares left cannot cover 11 assets' worth.
    let wargs: Vec<soroban_sdk::Val> = (11 * ONE, receiver.clone(), owner.clone(), operator.clone()).into_val(&s.env);
    authorize_tree(&s, &operator, "withdraw", wargs, &[]);
    assert_eq!(
        s.vault.try_withdraw(&(11 * ONE), &receiver, &owner, &operator).err().unwrap().unwrap(),
        contract_error(7)
    );
}

#[test]
fn sep56_previews_equal_execution_even_with_pending_fees() {
    // D-D: pending performance fees (real EURC appreciation between steps)
    // are priced into every preview exactly as execution mints them.
    let r = dd::funded();
    let a = r.depositor.clone();
    r.s.usdc_admin.mint(&a, &(10_000 * ONE));
    let mut px = ONE * 108 / 100;
    let mut later = |r: &R| {
        px = px * 10_100 / 10_000; // +1 % per step
        dd::price(r, px, r.s.env.ledger().timestamp() + 37 * 86_400);
    };
    later(&r);
    let p = r.s.vault.preview_deposit(&(1_000 * ONE));
    assert_eq!(r.s.vault.deposit(&(1_000 * ONE), &a, &a, &a), p, "preview_deposit");
    later(&r);
    let p = r.s.vault.preview_mint(&(500 * ONE));
    assert_eq!(r.s.vault.mint(&(500 * ONE), &a, &a, &a), p, "preview_mint");
    later(&r);
    let p = r.s.vault.preview_redeem(&(700 * ONE));
    assert_eq!(r.s.vault.redeem(&(700 * ONE), &a, &a, &a), p, "preview_redeem");
    later(&r);
    let p = r.s.vault.preview_withdraw(&(300 * ONE));
    assert_eq!(r.s.vault.withdraw(&(300 * ONE), &a, &a, &a), p, "preview_withdraw");
    assert!(r.s.vault.balance(&r.s.treasury) > 0, "fees must actually have accrued");
}

// ---------------------------------------------------------------------------
// W1a — policy-validated rebalancing through a REAL DEX. Soroswap router,
// factory and pair WASMs were fetched read-only from Stellar mainnet on
// 15 Nov 2026 (router CAG5LRYQ..., factory CA4HEQTL..., pair CC7CDFY2...;
// pair sha256 18051456... equals Soroswap's published pair_wasm_hash).
// ---------------------------------------------------------------------------
#[allow(clippy::too_many_arguments)] // generated client for Soroswap's own interface
mod soroswap_router {
    soroban_sdk::contractimport!(file = "testdata/soroswap_router_mainnet.wasm");
}
#[allow(clippy::too_many_arguments)] // generated client for Soroswap's own interface
mod soroswap_factory {
    soroban_sdk::contractimport!(file = "testdata/soroswap_factory_mainnet.wasm");
}
const SOROSWAP_PAIR_WASM: &[u8] = include_bytes!("../testdata/soroswap_pair_mainnet.wasm");

use w1::R;

mod w1 {
    use super::*;
    use constella_vault_strategy::{
        RebalanceProposal as VaultProposal, TradeOperation as VaultTrade, TradeRoute as VaultRoute,
    };

    const DELAY: u64 = 48 * 3600;

    pub(super) struct R {
        pub(super) s: Stack<'static>,
        pub(super) eurc: Address,
        pub(super) eurc_admin: token::StellarAssetClient<'static>,
        pub(super) router: soroswap_router::Client<'static>,
        pub(super) keeper: Address,
        pub(super) depositor: Address,
        pub(super) now: u64,
    }

    /// Full stack + EURC sleeve + a real Soroswap USDC/EURC pool at 1.08 with
    /// 10.8M / 10M liquidity (deep enough that a 5_000 USDC trade stays inside
    /// the signed 0.5 % value slippage: 0.3 % fee + ~0.05 % impact), the router configured through the 48h delay,
    /// oracle feeds refreshed, a keeper, and 10_000 USDC deposited.
    pub(super) fn setup() -> R {
        setup_with(|s| usdc_eurc_policy(s))
    }

    /// `setup` with a caller-chosen signed policy (W1b band / floor tests).
    pub(super) fn setup_with(policy: impl FnOnce(&Stack<'static>) -> Address) -> R {
        setup_with_stack(deploy_stack(), policy)
    }

    /// `setup_with` on a caller-built stack (e.g. a vault with a fee, D-D).
    pub(super) fn setup_with_stack(s: Stack<'static>, policy: impl FnOnce(&Stack<'static>) -> Address) -> R {
        let env = &s.env;
        let eurc = policy(&s);
        let eurc_admin = token::StellarAssetClient::new(env, &eurc);

        // Vault sleeves: USDC (cash, numéraire) + EURC.
        let mut sleeves = Vec::new(env);
        sleeves.push_back(SleeveState { asset_id: String::from_str(env, "USDC"), contract_address: s.usdc_addr.clone(),
            target_weight_bps: 5000, band_bps: 5000, current_balance: 0, sleeve_type: SleeveType::CashStable, liquidity_tier: 0 });
        sleeves.push_back(SleeveState { asset_id: String::from_str(env, "EURC"), contract_address: eurc.clone(),
            target_weight_bps: 5000, band_bps: 5000, current_balance: 0, sleeve_type: SleeveType::EurSovereign, liquidity_tier: 0 });
        s.vault.set_sleeves(&sleeves);

        // Real Soroswap: upload the pair code, deploy factory + router.
        let pair_hash = env.deployer().upload_contract_wasm(SOROSWAP_PAIR_WASM);
        let factory = soroswap_factory::Client::new(env, &env.register(soroswap_factory::WASM, ()));
        factory.initialize(&Address::generate(env), &pair_hash);
        let router = soroswap_router::Client::new(env, &env.register(soroswap_router::WASM, ()));
        router.initialize(&factory.address);
        let lp = Address::generate(env);
        s.usdc_admin.mint(&lp, &(10_800_000 * ONE));
        eurc_admin.mint(&lp, &(10_000_000 * ONE));
        router.add_liquidity(&s.usdc_addr, &eurc, &(10_800_000 * ONE), &(10_000_000 * ONE), &0, &0, &lp, &(T0 + 10_000));

        // Router through the 48h delay (a router can move vault funds).
        // Fresh vault, no shares yet: the first router is immediate (D-K).
        s.vault.propose_router(&VaultRoute::Soroswap, &router.address);
        let now = T0 + DELAY;
        env.ledger().set_timestamp(now);
        // Feeds refreshed after the wait (their feeders push).
        for (id, px) in [("USDC_A", ONE), ("USDC_B", ONE), ("EURC_A", ONE * 108 / 100), ("EURC_B", ONE * 108 / 100)] {
            s.oracle.update_price(&Symbol::new(env, id), &px, &200_000, &now);
        }
        let keeper = Address::generate(env);
        s.vault.set_keeper(&keeper);
        let alice = Address::generate(env);
        s.usdc_admin.mint(&alice, &(10_000 * ONE));
        s.vault.deposit(&(10_000 * ONE), &alice, &alice, &alice);
        let r = R { s, eurc, eurc_admin, router, keeper, depositor: alice, now };
        let _ = &r.eurc_admin;
        r
    }

    pub(super) fn proposal(r: &R, amount_in: i128, min_out: i128) -> VaultProposal {
        let env = &r.s.env;
        let mut w = Vec::new(env);
        w.push_back((Symbol::new(env, "USDC"), 9000u32));
        w.push_back((Symbol::new(env, "EURC"), 1000u32));
        VaultProposal {
            vault: r.s.vault_id.clone(),
            policy_hash: r.s.policy.get_policy_hash(&r.s.vault_id),
            operations: Vec::from_array(env, [VaultTrade {
                asset_in: r.s.usdc_addr.clone(), asset_out: r.eurc.clone(), amount_in, min_amount_out: min_out, route: VaultRoute::Soroswap,
            }]),
            weights_after: w,
            deadline: r.now + 600,
            proposer: r.keeper.clone(),
        }
    }

    pub(super) fn quote(r: &R, amount_in: i128) -> i128 {
        let path = Vec::from_array(&r.s.env, [r.s.usdc_addr.clone(), r.eurc.clone()]);
        r.router.router_get_amounts_out(&amount_in, &path).get(1).unwrap()
    }

    pub(super) fn as_keeper(r: &R, p: &VaultProposal) {
        authorize(&r.s, &r.keeper, "rebalance", (p.clone(),).into_val(&r.s.env));
    }

    pub(super) fn holdings(r: &R) -> (i128, i128) {
        let sl = r.s.vault.get_sleeves();
        (sl.get(0).unwrap().current_balance, sl.get(1).unwrap().current_balance)
    }

    #[test]
    fn a_policy_validated_swap_executes_through_real_soroswap() {
        let r = setup();
        let out = quote(&r, 1_000 * ONE);
        let p = proposal(&r, 1_000 * ONE, out);
        as_keeper(&r, &p);
        // The SDK's auth-snapshot code for env.auths() (test observation, run in
        // the host's shadow budget) exhausts the default test budget on this deep
        // cross-contract tree. Lift the harness cap, then enforce the REAL limit
        // explicitly: the rebalance must fit a mainnet transaction.
        r.s.env.cost_estimate().budget().reset_unlimited();
        r.s.vault.rebalance(&p);
        let used = r.s.env.cost_estimate().resources();
        assert!(used.instructions < 100_000_000, "rebalance needs {} instructions (mainnet tx limit 100M)", used.instructions);
        assert!(used.mem_bytes < 40 * 1024 * 1024, "rebalance needs {} bytes (mainnet tx limit 40 MB)", used.mem_bytes);
        assert!(r.s.env.auths().iter().all(|(a, _)| *a == r.keeper), "only the keeper signs");
        // Booked from measured token deltas, equal to the real balances.
        assert_eq!(holdings(&r), (9_000 * ONE, out));
        assert_eq!(r.s.usdc.balance(&r.s.vault_id), 9_000 * ONE);
        assert_eq!(token::Client::new(&r.s.env, &r.eurc).balance(&r.s.vault_id), out);
        // The funded EURC sleeve is priced per asset (1.08): the vault keeps working.
        let expected_total = 9_000 * ONE + out * 108 / 100;
        assert_eq!(r.s.vault.total_assets(), expected_total);
        r.s.env.mock_all_auths();
        let bob = Address::generate(&r.s.env);
        r.s.usdc_admin.mint(&bob, &(100 * ONE));
        assert!(r.s.vault.deposit(&(100 * ONE), &bob, &bob, &bob) > 0);
    }

    #[test]
    fn a_proposal_the_policy_rejects_changes_nothing() {
        let r = setup();
        // 2% below fair value: beyond the signed 0.5% slippage cap.
        let p = proposal(&r, 1_000 * ONE, 1_000 * ONE * 100 / 108 * 98 / 100);
        as_keeper(&r, &p);
        assert!(r.s.vault.try_rebalance(&p).is_err());
        assert_eq!(holdings(&r), (10_000 * ONE, 0));
        assert_eq!(r.s.usdc.balance(&r.s.vault_id), 10_000 * ONE);
    }

    #[test]
    fn only_the_designated_keeper_may_rebalance() {
        let r = setup();
        let mut p = proposal(&r, 1_000 * ONE, quote(&r, 1_000 * ONE));
        let stranger = Address::generate(&r.s.env);
        p.proposer = stranger.clone();
        authorize(&r.s, &stranger, "rebalance", (p.clone(),).into_val(&r.s.env));
        assert!(r.s.vault.try_rebalance(&p).is_err());
        assert_eq!(holdings(&r), (10_000 * ONE, 0));
    }

    #[test]
    fn router_changes_wait_48_hours() {
        let r = setup();
        r.s.env.mock_all_auths();
        let evil = Address::generate(&r.s.env);
        r.s.vault.propose_router(&VaultRoute::Soroswap, &evil);
        assert!(r.s.vault.try_activate_router(&VaultRoute::Soroswap).is_err(), "not before 48h");
        assert_eq!(r.s.vault.get_router(&VaultRoute::Soroswap), Some(r.router.address.clone()), "old router stays");
        // A stranger cannot propose a router.
        let stranger = Address::generate(&r.s.env);
        authorize(&r.s, &stranger, "propose_router", (VaultRoute::Soroswap, evil.clone()).into_val(&r.s.env));
        assert!(r.s.vault.try_propose_router(&VaultRoute::Soroswap, &evil).is_err());
    }

    #[test]
    fn a_front_run_that_moves_the_pool_reverts_the_whole_rebalance() {
        let r = setup();
        let p = proposal(&r, 1_000 * ONE, quote(&r, 1_000 * ONE));
        // Someone else buys EURC first (sandwich / price move).
        r.s.env.mock_all_auths();
        let whale = Address::generate(&r.s.env);
        r.s.usdc_admin.mint(&whale, &(50_000 * ONE));
        let path = Vec::from_array(&r.s.env, [r.s.usdc_addr.clone(), r.eurc.clone()]);
        r.router.swap_exact_tokens_for_tokens(&(50_000 * ONE), &0, &path, &whale, &(r.now + 600));
        as_keeper(&r, &p);
        assert!(r.s.vault.try_rebalance(&p).is_err(), "min_amount_out no longer reachable");
        assert_eq!(holdings(&r), (10_000 * ONE, 0));
    }

    #[test]
    fn a_trade_larger_than_the_sleeve_is_refused() {
        let r = setup();
        let p = proposal(&r, 10_001 * ONE, quote(&r, 10_001 * ONE));
        as_keeper(&r, &p);
        assert!(r.s.vault.try_rebalance(&p).is_err());
        assert_eq!(holdings(&r), (10_000 * ONE, 0));
    }

    #[test]
    fn a_paused_vault_cannot_rebalance() {
        let r = setup();
        r.s.env.mock_all_auths();
        r.s.vault.pause();
        let p = proposal(&r, 1_000 * ONE, quote(&r, 1_000 * ONE));
        as_keeper(&r, &p);
        assert!(r.s.vault.try_rebalance(&p).is_err());
    }
}

/// Audit W1b: after the trades, the vault's ACTUAL holdings (measured
/// balances x per-asset median prices) must satisfy the signed policy's
/// bands, caps and liquidity floor - not merely the weights the keeper claims.
mod w1b {
    use super::w1::*;
    use super::*;

    const ALLOCATION_OUT_OF_POLICY: u32 = 27;
    const ORACLE_UNAVAILABLE: u32 = 10;
    const SLEEVE_TARGET_MISMATCH: u32 = 28;
    const DELAY_48H: u64 = 48 * 3600;

    fn claim(r: &R, usdc_bps: u32, eurc_bps: u32, amount_in: i128) -> constella_vault_strategy::RebalanceProposal {
        let env = &r.s.env;
        let mut p = proposal(r, amount_in, quote(r, amount_in));
        p.weights_after = Vec::from_array(env, [(Symbol::new(env, "USDC"), usdc_bps), (Symbol::new(env, "EURC"), eurc_bps)]);
        p
    }

    #[test]
    fn a_claim_inside_the_bands_cannot_hide_an_actual_breach() {
        // Signed bands: USDC 85-95 %, EURC 5-15 %.
        let r = setup_with(|s| usdc_eurc_policy_with(s, (8500, 9500), (500, 1500), "cash", 1000));
        // The keeper CLAIMS 90/10 (valid) but trades half the vault (~50/50).
        let p = claim(&r, 9000, 1000, 5_000 * ONE);
        as_keeper(&r, &p);
        r.s.env.cost_estimate().budget().reset_unlimited();
        let res = r.s.vault.try_rebalance(&p);
        assert_eq!(res.unwrap_err().unwrap(), contract_error(ALLOCATION_OUT_OF_POLICY));
        // Atomic: the swap is reverted with everything else.
        assert_eq!(holdings(&r), (10_000 * ONE, 0));
        assert_eq!(r.s.usdc.balance(&r.s.vault_id), 10_000 * ONE);
    }

    #[test]
    fn an_actual_result_inside_the_bands_is_accepted() {
        let r = setup_with(|s| usdc_eurc_policy_with(s, (8500, 9500), (500, 1500), "cash", 1000));
        let p = claim(&r, 9000, 1000, 1_000 * ONE);
        as_keeper(&r, &p);
        r.s.env.cost_estimate().budget().reset_unlimited();
        r.s.vault.rebalance(&p);
        let used = r.s.env.cost_estimate().resources();
        assert!(used.instructions < 100_000_000, "rebalance + post-trade check needs {} instructions", used.instructions);
        assert!(used.mem_bytes < 40 * 1024 * 1024, "rebalance + post-trade check needs {} bytes", used.mem_bytes);
        assert_eq!(holdings(&r).0, 9_000 * ONE);
    }

    #[test]
    fn an_actual_breach_of_a_band_maximum_is_refused_too() {
        // EURC may be at most 15 %; trading 20 % of the vault breaches it.
        let r = setup_with(|s| usdc_eurc_policy_with(s, (0, 10_000), (0, 1500), "cash", 1000));
        let p = claim(&r, 9000, 1000, 2_000 * ONE);
        as_keeper(&r, &p);
        r.s.env.cost_estimate().budget().reset_unlimited();
        assert_eq!(r.s.vault.try_rebalance(&p).unwrap_err().unwrap(), contract_error(ALLOCATION_OUT_OF_POLICY));
        assert_eq!(holdings(&r), (10_000 * ONE, 0));
    }

    #[test]
    fn the_liquidity_floor_is_checked_on_actual_holdings() {
        // EURC is not cash under this policy; cash (USDC) must stay >= 60 %.
        let r = setup_with(|s| usdc_eurc_policy_with(s, (0, 10_000), (0, 10_000), "eur_sovereign", 6000));
        // Claims 70/30 (floor met) but actually trades to ~50/50.
        let p = claim(&r, 7000, 3000, 5_000 * ONE);
        as_keeper(&r, &p);
        r.s.env.cost_estimate().budget().reset_unlimited();
        assert_eq!(r.s.vault.try_rebalance(&p).unwrap_err().unwrap(), contract_error(ALLOCATION_OUT_OF_POLICY));
        assert_eq!(holdings(&r), (10_000 * ONE, 0));
        // The same policy accepts a trade that keeps the floor (~70/30).
        let ok = claim(&r, 7000, 3000, 3_000 * ONE);
        as_keeper(&r, &ok);
        r.s.vault.rebalance(&ok);
        assert_eq!(holdings(&r).0, 7_000 * ONE);
    }

    const LIQUIDITY_FLOOR_BREACHED: u32 = 9;
    const EXCEEDS_REDEMPTION_CAPACITY: u32 = 8;

    /// Spec formula (CONTRACTS-SPEC redemption capacity): cash that can leave
    /// while cash / total stays >= floor.
    fn instant(cash: i128, total: i128, floor_bps: i128) -> i128 {
        (cash * 10_000 - total * floor_bps) / (10_000 - floor_bps)
    }

    /// Formerly src/test.rs `test_t46_liquidity_sleeve_floor_protection`
    /// (ignored since audit V2 because its holdings were fabricated). Now the
    /// 20 / 80 basket is bought through real Soroswap and every expected value
    /// is derived from the measured balances and oracle prices.
    #[test]
    fn the_liquidity_floor_limits_instant_redemptions_on_real_holdings() {
        let r = setup_with(|s| usdc_eurc_policy_with(s, (1000, 3000), (7000, 9000), "eur_sovereign", 1000));
        let p = claim(&r, 2000, 8000, 8_000 * ONE);
        as_keeper(&r, &p);
        r.s.env.cost_estimate().budget().reset_unlimited();
        r.s.vault.rebalance(&p);
        let (cash, eurc) = holdings(&r);
        assert_eq!(cash, 2_000 * ONE);
        let eurc_value = eurc * 108 / 100;
        let total = cash + eurc_value;
        assert_eq!(r.s.vault.total_assets(), total);
        let cap = r.s.vault.get_redemption_capacity();
        assert_eq!(cap.instant, instant(cash, total, 1000));
        assert_eq!(cap.in_24h, eurc_value, "EURC is a tier-0 sleeve");
        assert!(cap.instant > 1_000 * ONE && cap.instant < cash);

        r.s.env.mock_all_auths();
        let holder = holder(&r);
        // Inside instant capacity: paid.
        r.s.vault.withdraw(&(500 * ONE), &holder, &holder, &holder);
        let cash = cash - 500 * ONE;
        let total = total - 500 * ONE;
        let room = r.s.vault.get_redemption_capacity().instant;
        assert_eq!(room, instant(cash, total, 1000));
        // Beyond the floor but within cash: LiquidityFloorBreached.
        assert_eq!(
            r.s.vault.try_withdraw(&(room + ONE), &holder, &holder, &holder).unwrap_err().unwrap(),
            contract_error(LIQUIDITY_FLOOR_BREACHED)
        );
        // Beyond the cash itself: ExceedsRedemptionCapacity.
        assert_eq!(
            r.s.vault.try_withdraw(&(cash + 1), &holder, &holder, &holder).unwrap_err().unwrap(),
            contract_error(EXCEEDS_REDEMPTION_CAPACITY)
        );
        // The EURC feeds are visible through the registry lookup.
        assert!(r.s.vault.get_oracle_status().iter().any(|o| o.source_id == Symbol::new(&r.s.env, "EURC_A")));
    }

    /// Formerly `test_exact_liquidity_floor_boundary`: withdrawing exactly the
    /// instant capacity lands cash on the floor (to the stroop), after which
    /// capacity is 0 and even one more stroop is refused.
    #[test]
    fn redeeming_exactly_to_the_floor_leaves_zero_capacity() {
        let r = setup_with(|s| usdc_eurc_policy_with(s, (500, 1500), (8500, 9500), "eur_sovereign", 1000));
        let p = claim(&r, 1000, 9000, 9_000 * ONE);
        as_keeper(&r, &p);
        r.s.env.cost_estimate().budget().reset_unlimited();
        r.s.vault.rebalance(&p);
        r.s.env.mock_all_auths();
        let holder = holder(&r);
        let room = r.s.vault.get_redemption_capacity().instant;
        assert!(room > 0, "a little over 10 % cash after swap fees");
        assert_eq!(r.s.vault.max_withdraw(&holder), room);
        r.s.vault.withdraw(&room, &holder, &holder, &holder);

        let (cash, eurc) = holdings(&r);
        let total = cash + eurc * 108 / 100;
        assert!(cash * 10_000 >= total * 1000, "never below the floor");
        assert!(cash * 10_000 - total * 1000 < 9000, "on the floor to the stroop");
        assert_eq!(r.s.vault.get_redemption_capacity().instant, 0);
        assert_eq!(r.s.vault.max_withdraw(&holder), 0);
        assert_eq!(r.s.vault.max_redeem(&holder), 0);
        let floor = contract_error(LIQUIDITY_FLOOR_BREACHED);
        assert_eq!(r.s.vault.try_withdraw(&1, &holder, &holder, &holder).unwrap_err().unwrap(), floor);
        assert_eq!(r.s.vault.try_redeem(&ONE, &holder, &holder, &holder).unwrap_err().unwrap(), floor);
    }

    /// Formerly `test_dual_nav_asymmetric_max_redeem` (its 50 % feed spread is
    /// impossible since O5 caps the breaker at 5 %). After a real purchase the
    /// two EURC feeds diverge within the 2 % breaker: redemptions are priced at
    /// the conservative (minimum) NAV, so max_redeem never pays out more cash
    /// than the vault has - at the median NAV the same shares would.
    #[test]
    fn redemptions_use_the_conservative_nav_after_a_real_purchase() {
        let r = setup_with(|s| usdc_eurc_policy_with(s, (0, 10_000), (0, 10_000), "eur_sovereign", 0));
        let p = claim(&r, 5000, 5000, 5_000 * ONE);
        as_keeper(&r, &p);
        r.s.env.cost_estimate().budget().reset_unlimited();
        r.s.vault.rebalance(&p);
        r.s.env.mock_all_auths();
        // One EURC feeder now reports 1.065 (1.4 % below the other).
        r.s.oracle.update_price(&Symbol::new(&r.s.env, "EURC_B"), &(ONE * 1065 / 1000), &200_000, &r.now);
        let low = r.s.oracle.collateral_price(&r.eurc).unwrap().price;
        let med = r.s.oracle.asset_price(&r.eurc).unwrap().price;
        assert_eq!(low, ONE * 1065 / 1000);
        assert!(med > low);

        let (cash, eurc) = holdings(&r);
        assert_eq!(cash, 5_000 * ONE);
        let supply = r.s.vault.total_supply();
        let cons = (cash + eurc * low / ONE) * ONE / supply;
        let dep = (cash + eurc * med / ONE) * ONE / supply;
        assert_eq!(r.s.vault.get_nav_conservative().unwrap().price, cons);
        assert_eq!(r.s.vault.get_nav_deposit().unwrap().price, dep);

        let holder = holder(&r);
        assert_eq!(r.s.vault.get_redemption_capacity().instant, cash, "0 % floor: all cash");
        let max_red = r.s.vault.max_redeem(&holder);
        assert_eq!(max_red, cash * ONE / cons);
        assert!(max_red * dep / ONE > cash, "at the median NAV these shares would overdraw the cash");
        let out = r.s.vault.redeem(&max_red, &holder, &holder, &holder);
        assert!(out <= cash && out >= cash - 1, "paid at the conservative NAV: {out}");
    }

    /// Once a policy is bound, the vault's sleeve targets come from it: the
    /// admin can neither re-weight a sleeve nor add one the policy does not
    /// declare.
    #[test]
    fn sleeve_targets_must_match_the_signed_policy() {
        let r = setup();
        let env = &r.s.env;
        r.s.env.mock_all_auths();
        let current = r.s.vault.get_sleeves();
        // Re-weighting to 60 / 40 contradicts the signed 50 / 50.
        let mut reweighted = current.clone();
        let mut a = reweighted.get(0).unwrap();
        a.target_weight_bps = 6000;
        reweighted.set(0, a);
        let mut b = reweighted.get(1).unwrap();
        b.target_weight_bps = 4000;
        reweighted.set(1, b);
        assert_eq!(r.s.vault.try_set_sleeves(&reweighted).unwrap_err().unwrap(), contract_error(SLEEVE_TARGET_MISMATCH));
        // A registered asset the policy does not declare cannot become a sleeve.
        let other = r.s.env.register_stellar_asset_contract_v2(Address::generate(env)).address();
        AssetRegistryClient::new(env, &r.s.registry_id).add_asset(&AssetEntry {
            contract_address: other.clone(),
            asset_id: Symbol::new(env, "OTHER"),
            issuer: Symbol::new(env, "SOMEONE"),
            sleeve_type: RegSleeve::Cash,
            liquidity_tier: 0,
            permissionless: true,
            oracle_sources: Vec::from_array(env, [Symbol::new(env, "OTHER_A"), Symbol::new(env, "OTHER_B")]),
            eligible_jurisdictions: Vec::new(env),
            blocked_jurisdictions: Vec::new(env),
            investor_classes_required: Vec::new(env),
            is_active: true,
            added_at: T0,
        });
        let mut extra = current.clone();
        extra.push_back(SleeveState { asset_id: String::from_str(env, "OTHER"), contract_address: other, target_weight_bps: 0,
            band_bps: 0, current_balance: 0, sleeve_type: SleeveType::EurSovereign, liquidity_tier: 0 });
        assert_eq!(r.s.vault.try_set_sleeves(&extra).unwrap_err().unwrap(), contract_error(SLEEVE_TARGET_MISMATCH));
        // The layout that matches the signed targets is accepted.
        r.s.vault.set_sleeves(&current);
        assert_eq!(r.s.vault.get_sleeves(), current);
    }

    /// A policy amendment (owner-signed, after the 48 h notice) changes the
    /// targets the vault uses at once - nobody has to re-run set_sleeves.
    /// The empty-vault risk sheet is target-weighted, so it must follow the
    /// signed targets, and get_sleeves must report them.
    #[test]
    fn an_amended_policy_drives_the_vault_targets_without_set_sleeves() {
        let r = setup();
        let env = &r.s.env;
        r.s.env.mock_all_auths();
        // Empty the vault so the risk sheet weights by targets.
        let holder = holder(&r);
        r.s.vault.redeem(&r.s.vault.balance(&holder), &holder, &holder, &holder);
        assert_eq!(r.s.vault.total_assets(), 0);
        // Signed 50/50: USDC cash haircut 10 %, EURC (EurSovereign) 15 %.
        assert_eq!(r.s.vault.get_risk_sheet().recommended_haircut_bps, 1250);

        // The owner amends to 20/80; it takes effect after the notice period.
        let mut targets = Vec::new(env);
        for (id, w) in [("USDC", 2000u32), ("EURC", 8000u32)] {
            targets.push_back(SleeveTarget { asset_id: Symbol::new(env, id), target_weight_bps: w, min_band_bps: 0,
                max_band_bps: 10_000, sleeve_type: Symbol::new(env, "cash") });
        }
        r.s.policy.update_policy(&r.s.vault_id, &soroban_sdk::BytesN::from_array(env, &[0x78; 32]),
            &1000, &10_000, &10_000, &50, &500, &targets);
        env.ledger().set_timestamp(r.now + DELAY_48H + 1);
        r.s.policy.activate_policy_update(&r.s.vault_id);

        // 0.2 * 10 % + 0.8 * 15 % = 14 %.
        assert_eq!(r.s.vault.get_risk_sheet().recommended_haircut_bps, 1400);
        let shown = r.s.vault.get_sleeves();
        assert_eq!((shown.get(0).unwrap().target_weight_bps, shown.get(1).unwrap().target_weight_bps), (2000, 8000));
        // What get_sleeves shows is a layout set_sleeves accepts.
        r.s.vault.set_sleeves(&shown);
    }

    /// A sleeve the amended policy no longer declares has a target of 0.
    #[test]
    fn a_sleeve_dropped_by_an_amendment_has_a_zero_target() {
        let r = setup();
        let env = &r.s.env;
        r.s.env.mock_all_auths();
        let holder = holder(&r);
        r.s.vault.redeem(&r.s.vault.balance(&holder), &holder, &holder, &holder);
        let targets = Vec::from_array(env, [SleeveTarget { asset_id: Symbol::new(env, "USDC"), target_weight_bps: 10_000,
            min_band_bps: 0, max_band_bps: 10_000, sleeve_type: Symbol::new(env, "cash") }]);
        r.s.policy.update_policy(&r.s.vault_id, &soroban_sdk::BytesN::from_array(env, &[0x79; 32]),
            &1000, &10_000, &10_000, &50, &500, &targets);
        env.ledger().set_timestamp(r.now + DELAY_48H + 1);
        r.s.policy.activate_policy_update(&r.s.vault_id);
        let shown = r.s.vault.get_sleeves();
        assert_eq!((shown.get(0).unwrap().target_weight_bps, shown.get(1).unwrap().target_weight_bps), (10_000, 0));
        assert_eq!(r.s.vault.get_risk_sheet().recommended_haircut_bps, 1000, "all cash");
    }

    /// The setup's only depositor (holds every share).
    fn holder(r: &R) -> Address {
        let h = r.depositor.clone();
        assert_eq!(r.s.vault.balance(&h), r.s.vault.total_supply());
        h
    }

    /// Audit V4 regression on a REAL acquisition: once a sleeve holds EURC
    /// bought through Soroswap, losing its price stops every valuation path
    /// with OracleUnavailable - nothing falls back to par or to zero.
    #[test]
    fn a_funded_sleeve_without_a_valid_price_stops_valuation() {
        let r = setup();
        let p = proposal(&r, 1_000 * ONE, quote(&r, 1_000 * ONE));
        as_keeper(&r, &p);
        r.s.env.cost_estimate().budget().reset_unlimited();
        r.s.vault.rebalance(&p);
        assert!(holdings(&r).1 > 0, "EURC sleeve funded by a real swap");

        // Both EURC feeds go stale (staleness limit 1h); USDC is cash.
        r.s.env.ledger().set_timestamp(r.now + 3_601);
        let err = contract_error(ORACLE_UNAVAILABLE);
        assert_eq!(r.s.vault.try_total_assets().unwrap_err().unwrap(), err);
        assert_eq!(r.s.vault.try_get_redemption_capacity().unwrap_err().unwrap(), err);
        assert_eq!(r.s.vault.try_get_risk_sheet().unwrap_err().unwrap(), err);
        assert_eq!(r.s.vault.try_preview_deposit(&(100 * ONE)).unwrap_err().unwrap(), err);
        assert_eq!(r.s.vault.try_convert_to_assets(&ONE).unwrap_err().unwrap(), err);
        assert!(r.s.vault.get_nav_deposit().is_none() && r.s.vault.get_nav_conservative().is_none());
        r.s.env.mock_all_auths();
        let bob = Address::generate(&r.s.env);
        r.s.usdc_admin.mint(&bob, &(100 * ONE));
        assert!(r.s.vault.try_deposit(&(100 * ONE), &bob, &bob, &bob).is_err(), "no deposit at an unknown price");
    }
}

/// Decision D-H / Blend adapter: the vault supplies USDC into a REAL Blend v2
/// pool (mainnet WASMs via constella-testkit), holds the position as bTokens,
/// values it at the oracle's live-b_rate price and withdraws it again - every
/// leg policy-validated, measured on the vault's own balances, and re-checked
/// against the signed policy afterwards.
mod blend_sleeve {
    use super::*;
    use constella_testkit::blend::{self, pool::Request, BORROW, RATE_SCALE, SUPPLY_COLLATERAL};
    use constella_vault_strategy::{RebalanceProposal as VP, TradeOperation as VT, TradeRoute as VR};

    const ROUTE_UNAVAILABLE: u32 = 24;
    const SLEEVE_HAS_HOLDINGS: u32 = 16;
    const NOW: u64 = 1_731_600_000;

    struct X {
        s: Stack<'static>,
        b: blend::BlendEnv<'static>,
        pool: Address,
        keeper: Address,
        alice: Address,
        owner: Address,
        eurc: Address,
    }

    fn setup() -> X {
        setup_with(false)
    }

    /// `with_eurc`: also an EURC sleeve (priced by two feeds, declared in the
    /// policy) - a token that is NOT the Blend position's underlying.
    fn setup_with(with_eurc: bool) -> X {
        let s = deploy_stack();
        let env = &s.env;
        env.cost_estimate().budget().reset_unlimited();
        env.ledger().set_timestamp(NOW); // Blend's backstop epoch is 2015
        let b = blend::deploy(env, &s.usdc_admin, &s.oracle.address);
        let pool = b.pool.address.clone();
        s.oracle.set_blend_factory(&b.factory.address);
        s.oracle.register_blend_position(&pool, &s.usdc_addr);
        AssetRegistryClient::new(env, &s.registry_id).add_asset(&AssetEntry {
            contract_address: pool.clone(),
            asset_id: Symbol::new(env, "BLEND_USDC_SUPPLY"),
            issuer: Symbol::new(env, "BLEND"),
            sleeve_type: RegSleeve::Lending,
            liquidity_tier: 1,
            permissionless: true,
            oracle_sources: Vec::from_array(env, [Symbol::new(env, "BLEND_B_RATE")]),
            eligible_jurisdictions: Vec::new(env),
            blocked_jurisdictions: Vec::new(env),
            investor_classes_required: Vec::new(env),
            is_active: true,
            added_at: NOW,
        });
        let eurc = s.env.register_stellar_asset_contract_v2(Address::generate(env)).address();
        let mut layout: std::vec::Vec<(&str, &str, u32)> = std::vec![("USDC", "cash", 5000), ("BLEND_USDC_SUPPLY", "lending", 5000)];
        if with_eurc {
            AssetRegistryClient::new(env, &s.registry_id).add_asset(&AssetEntry {
                contract_address: eurc.clone(),
                asset_id: Symbol::new(env, "EURC"),
                issuer: Symbol::new(env, "CIRCLE"),
                sleeve_type: RegSleeve::Cash,
                liquidity_tier: 0,
                permissionless: true,
                oracle_sources: Vec::from_array(env, [Symbol::new(env, "EURC_A"), Symbol::new(env, "EURC_B")]),
                eligible_jurisdictions: Vec::new(env),
                blocked_jurisdictions: Vec::new(env),
                investor_classes_required: Vec::new(env),
                is_active: true,
                added_at: NOW,
            });
            let key = Symbol::new(env, "EURC");
            s.oracle.configure_sleeve(&key, &200, &2);
            for id in ["EURC_A", "EURC_B"] {
                let mut src = oracle_source(env, id, &eurc, ONE * 108 / 100);
                src.sleeve = key.clone();
                src.timestamp = env.ledger().timestamp();
                s.oracle.register_source(&src);
            }
            layout = std::vec![("USDC", "cash", 4000), ("BLEND_USDC_SUPPLY", "lending", 3000), ("EURC", "eur_sovereign", 3000)];
        }
        let mut targets = Vec::new(env);
        for &(id, kind, w) in layout.iter() {
            targets.push_back(SleeveTarget { asset_id: Symbol::new(env, id), target_weight_bps: w, min_band_bps: 0,
                max_band_bps: 10_000, sleeve_type: Symbol::new(env, kind) });
        }
        let owner = Address::generate(env);
        s.policy.register_policy(&s.vault_id, &owner, &soroban_sdk::BytesN::from_array(env, &[0xb1; 32]), &s.registry_id,
            &1000, &10_000, &10_000, &50, &500, &targets);
        let w = |i: usize| layout[i].2;
        let mut sleeves = Vec::new(env);
        sleeves.push_back(SleeveState { asset_id: String::from_str(env, "USDC"), contract_address: s.usdc_addr.clone(),
            target_weight_bps: w(0), band_bps: 5000, current_balance: 0, sleeve_type: SleeveType::CashStable, liquidity_tier: 0 });
        sleeves.push_back(SleeveState { asset_id: String::from_str(env, "BLEND_USDC_SUPPLY"), contract_address: pool.clone(),
            target_weight_bps: w(1), band_bps: 5000, current_balance: 0, sleeve_type: SleeveType::Lending, liquidity_tier: 1 });
        if with_eurc {
            sleeves.push_back(SleeveState { asset_id: String::from_str(env, "EURC"), contract_address: eurc.clone(),
                target_weight_bps: w(2), band_bps: 5000, current_balance: 0, sleeve_type: SleeveType::EurSovereign, liquidity_tier: 0 });
        }
        s.vault.set_sleeves(&sleeves);
        let keeper = Address::generate(env);
        s.vault.set_keeper(&keeper);
        let alice = Address::generate(env);
        s.usdc_admin.mint(&alice, &(10_000 * ONE));
        s.vault.deposit(&(10_000 * ONE), &alice, &alice, &alice);
        X { s, b, pool, keeper, alice, owner, eurc }
    }

    fn leg(x: &X, asset_in: &Address, asset_out: &Address, amount_in: i128, min_out: i128, route: VR) -> VP {
        let env = &x.s.env;
        VP {
            vault: x.s.vault_id.clone(),
            policy_hash: x.s.policy.get_policy_hash(&x.s.vault_id),
            operations: Vec::from_array(env, [VT { asset_in: asset_in.clone(), asset_out: asset_out.clone(), amount_in,
                min_amount_out: min_out, route }]),
            weights_after: Vec::from_array(env, [(Symbol::new(env, "USDC"), 7000u32), (Symbol::new(env, "BLEND_USDC_SUPPLY"), 3000u32)]),
            deadline: env.ledger().timestamp() + 600,
            proposer: x.keeper.clone(),
        }
    }

    fn run(x: &X, p: &VP) -> Result<(), soroban_sdk::Error> {
        authorize(&x.s, &x.keeper, "rebalance", (p.clone(),).into_val(&x.s.env));
        match x.s.vault.try_rebalance(p) {
            Ok(_) => Ok(()),
            Err(e) => Err(e.unwrap()),
        }
    }

    fn b_tokens(x: &X) -> i128 {
        x.b.pool.get_positions(&x.s.vault_id).supply.get(x.b.usdc_index).unwrap_or(0)
    }

    fn booked(x: &X) -> (i128, i128) {
        let sl = x.s.vault.get_sleeves();
        (sl.get(0).unwrap().current_balance, sl.get(1).unwrap().current_balance)
    }

    fn supply_3000(x: &X) {
        let p = leg(x, &x.s.usdc_addr, &x.pool, 3_000 * ONE, 3_000 * ONE * 999 / 1000, VR::Blend);
        run(x, &p).unwrap();
    }

    /// A borrower creates real utilization (USDC collateral, USDC debt).
    fn borrow(x: &X, collateral: i128, debt: i128) {
        let env = &x.s.env;
        env.mock_all_auths();
        let who = Address::generate(env);
        x.s.usdc_admin.mint(&who, &collateral);
        x.b.pool.submit(&who, &who, &who, &Vec::from_array(env, [
            Request { request_type: SUPPLY_COLLATERAL, address: x.s.usdc_addr.clone(), amount: collateral },
            Request { request_type: BORROW, address: x.s.usdc_addr.clone(), amount: debt },
        ]));
    }

    #[test]
    fn a_supply_into_real_blend_is_measured_and_booked_in_btokens() {
        let x = setup();
        let p = leg(&x, &x.s.usdc_addr, &x.pool, 3_000 * ONE, 3_000 * ONE * 999 / 1000, VR::Blend);
        authorize(&x.s, &x.keeper, "rebalance", (p.clone(),).into_val(&x.s.env));
        x.s.vault.rebalance(&p);
        let used = x.s.env.cost_estimate().resources();
        assert!(used.instructions < 100_000_000, "{} instructions (mainnet tx limit 100M)", used.instructions);
        assert!(used.mem_bytes < 40 * 1024 * 1024, "{} bytes (mainnet tx limit 40 MB)", used.mem_bytes);
        assert!(x.s.env.auths().iter().all(|(a, _)| *a == x.keeper), "only the keeper signs");
        // Fresh reserve: 1 bToken = 1 USDC. Booked = the pool's own record.
        assert_eq!(b_tokens(&x), 3_000 * ONE);
        assert_eq!(booked(&x), (7_000 * ONE, 3_000 * ONE));
        assert_eq!(x.s.usdc.balance(&x.s.vault_id), 7_000 * ONE);
        assert!(x.b.pool.get_positions(&x.s.vault_id).collateral.is_empty(), "plain supply: never collateral");
        assert_eq!(x.s.vault.total_assets(), 10_000 * ONE);
    }

    /// Step 19: the lending part comes back as dollars, straight from the pool, in the same confirmation.
    #[test]
    fn in_kind_the_lending_part_is_paid_in_dollars() {
        let x = setup();
        supply_3000(&x);
        x.s.env.mock_all_auths();
        let got = x.s.vault.redeem_in_kind(&(2_500 * ONE), &x.alice, &x.alice, &x.alice);
        assert_eq!(got.paid, Vec::from_array(&x.s.env, [(x.s.usdc_addr.clone(), 2_500 * ONE)]), "1,750 of cash and 750 of lending");
        assert!(got.owed.is_empty());
        assert_eq!(x.s.usdc.balance(&x.alice), 2_500 * ONE);
        assert_eq!(booked(&x), (5_250 * ONE, 2_250 * ONE));
        assert_eq!(b_tokens(&x), 2_250 * ONE);
        // Everything: nothing is left behind.
        x.s.vault.redeem_in_kind(&(7_500 * ONE), &x.alice, &x.alice, &x.alice);
        assert_eq!(booked(&x), (0, 0));
        assert_eq!((x.s.vault.total_supply(), x.s.usdc.balance(&x.alice)), (0, 10_000 * ONE));
    }

    /// Found by review: one piece that cannot be delivered must not keep the rest from leaving.
    #[test]
    fn in_kind_an_empty_lending_pool_keeps_that_part_for_the_holder_and_pays_the_rest() {
        let x = setup();
        supply_3000(&x);
        // The pool has lent nearly everything out (moved away here: in this pool every borrower brings more than they take).
        x.s.env.mock_all_auths();
        let elsewhere = Address::generate(&x.s.env);
        x.s.usdc.transfer(&x.pool, &elsewhere, &(2_900 * ONE));
        let bob = Address::generate(&x.s.env);
        let got = x.s.vault.redeem_in_kind(&(9_000 * ONE), &bob, &x.alice, &x.alice);
        assert_eq!(x.s.usdc.balance(&bob), 6_300 * ONE, "nine tenths of the cash");
        assert_eq!((got.paid.len(), got.owed), (1, Vec::from_array(&x.s.env, [(x.pool.clone(), 2_700 * ONE)])));
        assert_eq!(booked(&x), (700 * ONE, 300 * ONE), "out of the books: the others' share is what it was");
        assert_eq!((b_tokens(&x), x.s.vault.get_owed_in_kind(&bob, &x.pool)), (3_000 * ONE, 2_700 * ONE));
        // Not yet; not by a stranger; never out of the others' cash.
        assert_eq!(x.s.vault.try_collect_in_kind(&bob, &x.pool, &(2_700 * ONE), &bob).unwrap_err().unwrap(), contract_error(33));
        assert_eq!(x.s.vault.try_settle_claim(&bob, &x.pool).unwrap_err().unwrap(), contract_error(30));
        let thief = Address::generate(&x.s.env);
        authorize(&x.s, &thief, "collect_in_kind", (bob.clone(), x.pool.clone(), ONE, thief.clone()).into_val(&x.s.env));
        assert!(x.s.vault.try_collect_in_kind(&bob, &x.pool, &ONE, &thief).is_err());
        // The cash comes back, and bob collects it in two parts.
        x.s.env.mock_all_auths();
        x.s.usdc.transfer(&elsewhere, &x.pool, &(2_900 * ONE));
        x.s.vault.collect_in_kind(&bob, &x.pool, &(700 * ONE), &bob);
        assert_eq!(x.s.vault.get_owed_in_kind(&bob, &x.pool), 2_000 * ONE);
        x.s.vault.collect_in_kind(&bob, &x.pool, &(2_000 * ONE), &bob);
        assert!(x.s.usdc.balance(&bob) >= 9_000 * ONE - 2 && x.s.usdc.balance(&bob) < 9_001 * ONE, "{}", x.s.usdc.balance(&bob));
        assert_eq!((b_tokens(&x), x.s.vault.get_claim_total(&x.pool)), (300 * ONE, 0));
        assert_eq!(x.s.vault.try_collect_in_kind(&bob, &x.pool, &ONE, &bob).unwrap_err().unwrap(), contract_error(30), "once");
    }

    /// Audit A3: Blend v2's supply rate, computed from the pool's live data
    /// with Blend's own interest model (pool/src/pool/interest.rs: three-part
    /// curve, kink at 95 %, ir_mod; supply = borrow x util x (1 - bstop_rate)),
    /// must match what the REAL pool then accrues. ceil/floor as in Blend.
    fn mul_ceil(a: i128, b: i128, s: i128) -> i128 { (a * b + s - 1) / s }
    fn div_ceil(a: i128, b: i128, s: i128) -> i128 { (a * s + b - 1) / b }
    const S7: i128 = 10_000_000;

    /// (borrow APR, supply APR), 7 decimals; the same function as
    /// services/ai-engine/src/yields.py (cross-checked by test vectors).
    fn blend_rates(c: &blend::pool::ReserveConfig, d: &blend::pool::ReserveData, bstop_rate: u32) -> (i128, i128) {
        let liabilities = mul_ceil(d.d_supply, d.d_rate, RATE_SCALE);
        let supply = d.b_supply * d.b_rate / RATE_SCALE;
        let util = if liabilities == 0 { 0 } else if liabilities >= supply { S7 } else { div_ceil(liabilities, supply, S7) };
        let target = c.util as i128;
        let (r0, r1, r2, r3) = (c.r_base as i128, c.r_one as i128, c.r_two as i128, c.r_three as i128);
        let borrow = if util <= target {
            mul_ceil(mul_ceil(div_ceil(util, target, S7), r1, S7) + r0, d.ir_mod, S7)
        } else if util <= 9_500_000 {
            mul_ceil(mul_ceil(div_ceil(util - target, 9_500_000 - target, S7), r2, S7) + r1 + r0, d.ir_mod, S7)
        } else {
            mul_ceil(div_ceil(util - 9_500_000, 500_000, S7), r3, S7) + mul_ceil(d.ir_mod, r2 + r1 + r0, S7)
        };
        let supply_apr = borrow * util / S7 * (S7 - bstop_rate as i128) / S7;
        (borrow, supply_apr)
    }

    #[test]
    fn the_blend_supply_rate_formula_matches_what_the_real_pool_accrues() {
        let x = setup();
        supply_3000(&x);
        borrow(&x, 20_000 * ONE, 10_000 * ONE);
        let env = &x.s.env;
        let r0 = x.b.pool.get_reserve(&x.s.usdc_addr);
        let bstop = x.b.pool.get_config().bstop_rate;
        let (borrow_apr, supply_apr) = blend_rates(&r0.config, &r0.data, bstop);
        assert!(supply_apr > 0 && supply_apr < borrow_apr);
        std::println!("VECTOR util_target={} r=({},{},{},{}) ir_mod={} b_rate={} d_rate={} b_supply={} d_supply={} bstop={} -> borrow={} supply={}",
            r0.config.util, r0.config.r_base, r0.config.r_one, r0.config.r_two, r0.config.r_three, r0.data.ir_mod, r0.data.b_rate,
            r0.data.d_rate, r0.data.b_supply, r0.data.d_supply, bstop, borrow_apr, supply_apr);
        let day = 86_400u64;
        env.ledger().set_timestamp(env.ledger().timestamp() + day);
        let r1 = x.b.pool.get_reserve(&x.s.usdc_addr);
        // Measured: the b_rate growth over one day, annualised (Blend accrues
        // simple interest per load, over a 365-day year).
        let measured = (r1.data.b_rate - r0.data.b_rate) * S7 * 31_536_000 / (r0.data.b_rate * day as i128);
        let err = (measured - supply_apr).abs() * 10_000 / supply_apr; // in bps of the rate
        assert!(err <= 1, "formula {supply_apr} vs real pool {measured} ({err} bps off)");
    }

    #[test]
    fn interest_earned_in_blend_raises_the_share_price() {
        let x = setup();
        supply_3000(&x);
        borrow(&x, 20_000 * ONE, 10_000 * ONE); // 15k power >= 13.3k
        x.s.env.ledger().set_timestamp(x.s.env.ledger().timestamp() + 30 * 24 * 3600);
        let rate = x.b.pool.get_reserve(&x.s.usdc_addr).data.b_rate;
        assert!(rate > RATE_SCALE);
        let price = ONE * rate / RATE_SCALE; // the oracle's price per bToken
        let expected = 7_000 * ONE + b_tokens(&x) * price / ONE;
        assert!(expected > 10_000 * ONE);
        assert_eq!(x.s.vault.total_assets(), expected);
        assert!(x.s.vault.convert_to_assets(&ONE) > ONE, "every share is worth more");
        // A further supply now buys FEWER bTokens than USDC; the books follow
        // the pool's own record exactly.
        let before = b_tokens(&x);
        let p = leg(&x, &x.s.usdc_addr, &x.pool, 1_000 * ONE, 1_000 * ONE * RATE_SCALE / rate * 999 / 1000, VR::Blend);
        run(&x, &p).unwrap();
        let bought = b_tokens(&x) - before;
        assert!(bought < 1_000 * ONE);
        assert_eq!(booked(&x), (6_000 * ONE, b_tokens(&x)));
    }

    #[test]
    fn a_withdraw_returns_the_position_with_its_interest_as_cash() {
        let x = setup();
        supply_3000(&x);
        borrow(&x, 20_000 * ONE, 10_000 * ONE);
        x.s.env.ledger().set_timestamp(x.s.env.ledger().timestamp() + 30 * 24 * 3600);
        let held = b_tokens(&x);
        let rate = x.b.pool.get_reserve(&x.s.usdc_addr).data.b_rate;
        let worth = held * rate / RATE_SCALE;
        let p = leg(&x, &x.pool, &x.s.usdc_addr, held, worth * 999 / 1000, VR::Blend);
        authorize(&x.s, &x.keeper, "rebalance", (p.clone(),).into_val(&x.s.env));
        x.s.vault.rebalance(&p);
        assert_eq!(b_tokens(&x), 0);
        let (cash, blend_booked) = booked(&x);
        assert_eq!(blend_booked, 0);
        let received = cash - 7_000 * ONE;
        assert!(received > 3_000 * ONE && received <= worth && received >= worth - 1, "{received} vs {worth}");
        assert_eq!(x.s.usdc.balance(&x.s.vault_id), cash);
    }

    /// Blend's liquidity risk is real: a withdraw that would push utilization
    /// to 100 % reverts inside Blend, and the whole rebalance with it.
    #[test]
    fn a_withdraw_the_pool_cannot_pay_reverts_atomically() {
        let x = setup();
        let env = &x.s.env;
        env.mock_all_auths();
        // EURC collateral priced by Constella's oracle (two feeds).
        let eurc = env.register_stellar_asset_contract_v2(Address::generate(env)).address();
        blend::add_reserve(env, &x.b, &eurc, 7);
        let sleeve = Symbol::new(env, "EURC");
        x.s.oracle.configure_sleeve(&sleeve, &200, &2);
        for (id, px) in [("EURC_A", 10_800_000i128), ("EURC_B", 10_700_000i128)] {
            let mut src = oracle_source(env, id, &eurc, px);
            src.sleeve = sleeve.clone();
            src.timestamp = env.ledger().timestamp();
            x.s.oracle.register_source(&src);
        }
        supply_3000(&x);
        // Borrow 95 % of the vault's 3,000 (Blend's max_util) against EURC.
        env.mock_all_auths();
        let who = Address::generate(env);
        token::StellarAssetClient::new(env, &eurc).mint(&who, &(10_000 * ONE));
        x.b.pool.submit(&who, &who, &who, &Vec::from_array(env, [
            Request { request_type: SUPPLY_COLLATERAL, address: eurc.clone(), amount: 10_000 * ONE },
            Request { request_type: BORROW, address: x.s.usdc_addr.clone(), amount: 2_850 * ONE },
        ]));
        let held = b_tokens(&x);
        let rate = x.b.pool.get_reserve(&x.s.usdc_addr).data.b_rate;
        let worth = |b: i128| b * rate / RATE_SCALE;
        // Fair value minus 0.1 % (inside the signed 0.5 %): the POLICY accepts,
        // and Blend itself refuses - utilization would reach 100 %.
        let all = leg(&x, &x.pool, &x.s.usdc_addr, held, worth(held) * 999 / 1000, VR::Blend);
        assert_eq!(run(&x, &all), Err(contract_error(1207)), "Blend InvalidUtilRate, not a policy rejection");
        assert_eq!(b_tokens(&x), held);
        assert_eq!(booked(&x), (7_000 * ONE, held));
        assert_eq!(x.s.usdc.balance(&x.s.vault_id), 7_000 * ONE);
        // What the pool can pay, it pays.
        let some = leg(&x, &x.pool, &x.s.usdc_addr, 100 * ONE, worth(100 * ONE) * 999 / 1000, VR::Blend);
        run(&x, &some).unwrap();
        assert!(booked(&x).0 >= 7_099 * ONE);
        assert_eq!(booked(&x).1, b_tokens(&x));
    }

    #[test]
    fn a_blend_position_is_never_routed_through_an_amm() {
        let x = setup();
        // A real Soroswap router IS configured (through the 48 h delay), so the
        // refusal comes from the Blend guard, not from a missing router.
        let _router = real_soroswap(&x, None);
        let p = leg(&x, &x.s.usdc_addr, &x.pool, 1_000 * ONE, 999 * ONE, VR::Soroswap);
        assert_eq!(run(&x, &p), Err(contract_error(ROUTE_UNAVAILABLE)));
        assert_eq!(booked(&x), (10_000 * ONE, 0));
    }

    /// A Blend leg must pair the position with ITS underlying: supplying "from
    /// EURC" would otherwise move the vault's USDC while booking the spend
    /// against the EURC sleeve.
    #[test]
    fn a_blend_leg_must_use_the_positions_own_underlying() {
        let x = setup_with(true);
        let env = &x.s.env;
        env.mock_all_auths();
        // The vault first buys real EURC through a real Soroswap pool.
        let router = real_soroswap(&x, Some(&x.eurc));
        for id in ["EURC_A", "EURC_B"] {
            x.s.oracle.update_price(&Symbol::new(env, id), &(ONE * 108 / 100), &200_000, &env.ledger().timestamp());
        }
        let path = Vec::from_array(env, [x.s.usdc_addr.clone(), x.eurc.clone()]);
        let out = router.router_get_amounts_out(&(1_000 * ONE), &path).get(1).unwrap();
        let mut buy = leg(&x, &x.s.usdc_addr, &x.eurc, 1_000 * ONE, out, VR::Soroswap);
        buy.weights_after = Vec::from_array(env, [(Symbol::new(env, "USDC"), 9000u32), (Symbol::new(env, "BLEND_USDC_SUPPLY"), 0u32),
            (Symbol::new(env, "EURC"), 1000u32)]);
        run(&x, &buy).unwrap();
        assert_eq!(x.s.vault.get_sleeves().get(2).unwrap().current_balance, out);

        // Now a policy-valid "supply from EURC" into the USDC position.
        let mut p = leg(&x, &x.eurc, &x.pool, 500 * ONE, 500 * ONE * 108 / 100 * 999 / 1000, VR::Blend);
        p.weights_after = buy.weights_after.clone();
        let usdc_before = x.s.usdc.balance(&x.s.vault_id);
        assert_eq!(run(&x, &p), Err(contract_error(ROUTE_UNAVAILABLE)));
        assert_eq!(x.s.usdc.balance(&x.s.vault_id), usdc_before, "no USDC moved");
        assert_eq!(b_tokens(&x), 0);
        assert_eq!(x.s.vault.get_sleeves().get(2).unwrap().current_balance, out, "EURC books untouched");

        // And a withdraw must pay out the position's underlying, not EURC.
        let mut fund = leg(&x, &x.s.usdc_addr, &x.pool, 1_000 * ONE, 999 * ONE, VR::Blend);
        fund.weights_after = buy.weights_after.clone();
        run(&x, &fund).unwrap();
        let held = b_tokens(&x);
        let mut out_wrong = leg(&x, &x.pool, &x.eurc, 500 * ONE, 500 * ONE * 100 / 108 * 999 / 1000, VR::Blend);
        out_wrong.weights_after = buy.weights_after.clone();
        let usdc_before = x.s.usdc.balance(&x.s.vault_id);
        assert_eq!(run(&x, &out_wrong), Err(contract_error(ROUTE_UNAVAILABLE)));
        assert_eq!(b_tokens(&x), held);
        assert_eq!(x.s.usdc.balance(&x.s.vault_id), usdc_before);
        assert_eq!(x.s.vault.get_sleeves().get(2).unwrap().current_balance, out, "EURC books untouched");
    }

    /// A real Soroswap factory + router, configured on the vault through the
    /// 48 h delay; with `pair`, a deep USDC/`pair` pool at 1.08.
    fn real_soroswap<'a>(x: &X, pair: Option<&Address>) -> soroswap_router::Client<'a> {
        let env = &x.s.env;
        env.mock_all_auths();
        let pair_hash = env.deployer().upload_contract_wasm(SOROSWAP_PAIR_WASM);
        let factory = soroswap_factory::Client::new(env, &env.register(soroswap_factory::WASM, ()));
        factory.initialize(&Address::generate(env), &pair_hash);
        let router = soroswap_router::Client::new(env, &env.register(soroswap_router::WASM, ()));
        router.initialize(&factory.address);
        if let Some(other) = pair {
            let lp = Address::generate(env);
            x.s.usdc_admin.mint(&lp, &(10_800_000 * ONE));
            token::StellarAssetClient::new(env, other).mint(&lp, &(10_000_000 * ONE));
            router.add_liquidity(&x.s.usdc_addr, other, &(10_800_000 * ONE), &(10_000_000 * ONE), &0, &0, &lp,
                &(env.ledger().timestamp() + 10_000));
        }
        x.s.vault.propose_router(&VR::Soroswap, &router.address);
        env.ledger().set_timestamp(env.ledger().timestamp() + 48 * 3600);
        x.s.vault.activate_router(&VR::Soroswap);
        router
    }

    /// Audit V6 with three sleeves (USDC cash, Blend position, EURC): when EURC
    /// is frozen, the Blend position is still priced, so a frozen redemption
    /// pays its share of cash + Blend in cash - limited by the cash actually
    /// held and by the liquidity floor over the priced part.
    #[test]
    fn v6_cash_and_floor_limits_apply_to_the_priced_part() {
        let x = setup_with(true);
        let env = &x.s.env;
        env.mock_all_auths();
        let router = real_soroswap(&x, Some(&x.eurc));
        for id in ["EURC_A", "EURC_B"] {
            x.s.oracle.update_price(&Symbol::new(env, id), &(ONE * 108 / 100), &200_000, &env.ledger().timestamp());
        }
        let w = |u: u32, b: u32, e: u32| Vec::from_array(env, [(Symbol::new(env, "USDC"), u), (Symbol::new(env, "BLEND_USDC_SUPPLY"), b),
            (Symbol::new(env, "EURC"), e)]);
        let mut fund = leg(&x, &x.s.usdc_addr, &x.pool, 3_000 * ONE, 2_997 * ONE, VR::Blend);
        fund.weights_after = w(5000, 3000, 2000);
        run(&x, &fund).unwrap();
        let path = Vec::from_array(env, [x.s.usdc_addr.clone(), x.eurc.clone()]);
        let out = router.router_get_amounts_out(&(2_000 * ONE), &path).get(1).unwrap();
        let mut buy = leg(&x, &x.s.usdc_addr, &x.eurc, 2_000 * ONE, out, VR::Soroswap);
        buy.weights_after = w(5000, 3000, 2000);
        run(&x, &buy).unwrap();
        // EURC feeds go stale; the Blend position (USDC underlying) stays priced.
        env.ledger().set_timestamp(env.ledger().timestamp() + 3_601);
        env.mock_all_auths();
        let alice = x.alice.clone();
        // 90 %: 0.9 x (5,000 cash + 3,000 Blend) = 7,200 > 5,000 cash held.
        assert_eq!(x.s.vault.try_redeem_frozen(&(9_000 * ONE), &alice, &alice, &alice).unwrap_err().unwrap(), contract_error(8));
        // 60 %: 4,800 cash leaves 200 cash of 3,200 priced = 6.25 % < 10 % floor.
        assert_eq!(x.s.vault.try_redeem_frozen(&(6_000 * ONE), &alice, &alice, &alice).unwrap_err().unwrap(), contract_error(9));
        // 20 %: 1,600 cash; Blend units are NOT claimed (still priced), EURC is.
        let got = x.s.vault.redeem_frozen(&(2_000 * ONE), &alice, &alice, &alice);
        assert_eq!(got.cash, 1_600 * ONE);
        assert_eq!(got.claims, Vec::from_array(env, [(x.eurc.clone(), out * 2_000 / 10_000)]));
        assert_eq!(b_tokens(&x), 3_000 * ONE, "Blend position untouched");
    }

    /// A funded Blend sleeve cannot be dropped from the layout, even after the
    /// policy stops declaring it: its bTokens are read from the pool itself.
    #[test]
    fn a_funded_blend_sleeve_cannot_be_removed() {
        let x = setup();
        supply_3000(&x);
        let env = &x.s.env;
        env.mock_all_auths();
        let usdc_only = Vec::from_array(env, [SleeveTarget { asset_id: Symbol::new(env, "USDC"), target_weight_bps: 10_000,
            min_band_bps: 0, max_band_bps: 10_000, sleeve_type: Symbol::new(env, "cash") }]);
        x.s.policy.update_policy(&x.s.vault_id, &soroban_sdk::BytesN::from_array(env, &[0xb2; 32]),
            &1000, &10_000, &10_000, &50, &500, &usdc_only);
        env.ledger().set_timestamp(env.ledger().timestamp() + 48 * 3600 + 1);
        x.s.policy.activate_policy_update(&x.s.vault_id);
        let _ = &x.owner;
        let mut cash_only = Vec::new(env);
        let mut usdc = x.s.vault.get_sleeves().get(0).unwrap();
        usdc.target_weight_bps = 10_000;
        cash_only.push_back(usdc);
        assert_eq!(x.s.vault.try_set_sleeves(&cash_only).unwrap_err().unwrap(), contract_error(SLEEVE_HAS_HOLDINGS));
        let _ = &x.alice;
    }
}

/// Audit V6: a funded sleeve without a valid price no longer traps every
/// holder. `redeem` stays halted (no fair share price); `redeem_frozen` pays
/// the priced part now and records the frozen units as a claim, settled in
/// cash at the conservative price once the asset is priced again. Real
/// holdings throughout (EURC bought through real Soroswap).
mod v6 {
    use super::w1::*;
    use super::*;

    const ORACLE_UNAVAILABLE: u32 = 10;
    const NO_FROZEN_SLEEVE: u32 = 29;
    const NO_CLAIM: u32 = 30;
    const EXCEEDS_REDEMPTION_CAPACITY: u32 = 8;

    /// W1 setup, buy `usdc_in` of EURC through real Soroswap, then let both
    /// EURC feeds go stale (limit 1 h). Returns (r, EURC held).
    fn frozen(usdc_in: i128) -> (R, i128) {
        let r = setup();
        let mut p = proposal(&r, usdc_in, quote(&r, usdc_in));
        let env = &r.s.env;
        let cash_bps = ((10_000 * ONE - usdc_in) * 10_000 / (10_000 * ONE)) as u32;
        p.weights_after = Vec::from_array(env, [(Symbol::new(env, "USDC"), cash_bps), (Symbol::new(env, "EURC"), 10_000 - cash_bps)]);
        as_keeper(&r, &p);
        env.cost_estimate().budget().reset_unlimited();
        r.s.vault.rebalance(&p);
        let held = holdings(&r).1;
        env.ledger().set_timestamp(r.now + 3_601);
        env.mock_all_auths();
        (r, held)
    }

    /// A1 (storage rent): a claim is money owed - its entries are renewed for
    /// 30 days whenever they are written or settled-against.
    #[test]
    fn a1_claim_entries_are_renewed_when_written() {
        use soroban_sdk::testutils::storage::Persistent as _;
        let (r, _) = frozen(3_000 * ONE);
        let alice = r.depositor.clone();
        r.s.vault.redeem_frozen(&(1_000 * ONE), &alice, &alice, &alice);
        let env = &r.s.env;
        env.as_contract(&r.s.vault.address, || {
            let claim = (Symbol::new(env, "Claim"), alice.clone(), r.eurc.clone());
            assert!(env.storage().persistent().get_ttl(&claim) >= 29 * 17_280);
            // Claim totals are instance data, renewed on every vault call.
        });
    }

    fn resume(r: &R, a: i128, b: i128) {
        let env = &r.s.env;
        let t = env.ledger().timestamp();
        r.s.oracle.update_price(&Symbol::new(env, "EURC_A"), &a, &200_000, &t);
        r.s.oracle.update_price(&Symbol::new(env, "EURC_B"), &b, &200_000, &t);
    }

    #[test]
    fn redeem_stays_halted_but_redeem_frozen_pays_the_priced_part_and_records_a_claim() {
        let (r, held) = frozen(3_000 * ONE);
        let alice = r.depositor.clone();
        assert_eq!(r.s.vault.try_redeem(&(1_000 * ONE), &alice, &alice, &alice).unwrap_err().unwrap(), contract_error(ORACLE_UNAVAILABLE));
        assert!(r.s.vault.try_deposit(&ONE, &alice, &alice, &alice).is_err(), "deposits stay halted: no fair price");

        let units = held * 1_000 / 10_000;
        let preview = r.s.vault.preview_redeem_frozen(&(1_000 * ONE));
        assert_eq!(preview.cash, 700 * ONE, "10 % of the priced part: 7,000 USDC");
        assert_eq!(preview.claims, Vec::from_array(&r.s.env, [(r.eurc.clone(), units)]));
        let got = r.s.vault.redeem_frozen(&(1_000 * ONE), &alice, &alice, &alice);
        assert_eq!(got, preview);

        assert_eq!(r.s.usdc.balance(&alice), 700 * ONE);
        assert_eq!(r.s.vault.balance(&alice), 9_000 * ONE);
        assert_eq!(r.s.vault.get_claim(&alice, &r.eurc), units);
        assert_eq!(r.s.vault.get_claim_total(&r.eurc), units);
        assert_eq!(holdings(&r), (6_300 * ONE, held - units), "claimed units left the sleeve's books");
        assert_eq!(token::Client::new(&r.s.env, &r.eurc).balance(&r.s.vault_id), held, "but are still held for the claim");
    }

    #[test]
    fn remaining_holders_keep_their_per_share_value() {
        let (r, held) = frozen(3_000 * ONE);
        let per_share = |cash: i128, eurc: i128, supply: i128| (cash + eurc * 108 / 100) * ONE / supply;
        let before = per_share(7_000 * ONE, held, 10_000 * ONE);
        let alice = r.depositor.clone();
        r.s.vault.redeem_frozen(&(2_500 * ONE), &alice, &alice, &alice);
        resume(&r, ONE * 108 / 100, ONE * 108 / 100);
        let after = r.s.vault.total_assets() * ONE / r.s.vault.total_supply();
        assert_eq!(after, per_share(holdings(&r).0, holdings(&r).1, r.s.vault.total_supply()));
        assert!(after >= before && after - before <= 1, "before {before}, after {after}");
    }

    #[test]
    fn a_claim_settles_in_cash_at_the_conservative_price_once_priced_again() {
        let (r, held) = frozen(3_000 * ONE);
        let alice = r.depositor.clone();
        r.s.vault.redeem_frozen(&(1_000 * ONE), &alice, &alice, &alice);
        let units = held * 1_000 / 10_000;
        assert_eq!(r.s.vault.try_settle_claim(&alice, &r.eurc).unwrap_err().unwrap(), contract_error(ORACLE_UNAVAILABLE));
        let bob = Address::generate(&r.s.env);
        assert_eq!(r.s.vault.try_settle_claim(&bob, &r.eurc).unwrap_err().unwrap(), contract_error(NO_CLAIM));

        resume(&r, ONE * 108 / 100, ONE * 107 / 100);
        // Permissionless: nobody signs; the vault pays only the holder.
        r.s.env.set_auths(&[]);
        let paid = r.s.vault.settle_claim(&alice, &r.eurc);
        assert_eq!(paid, units * (ONE * 107 / 100) / ONE, "conservative (minimum) price");
        assert_eq!(r.s.usdc.balance(&alice), 700 * ONE + paid);
        assert_eq!(r.s.vault.get_claim(&alice, &r.eurc), 0);
        assert_eq!(r.s.vault.get_claim_total(&r.eurc), 0);
        assert_eq!(holdings(&r), (6_300 * ONE - paid, held), "units back on the books, cash out");
        assert_eq!(r.s.vault.try_settle_claim(&alice, &r.eurc).unwrap_err().unwrap(), contract_error(NO_CLAIM), "once");
    }

    #[test]
    fn a_paused_vault_neither_redeems_frozen_nor_settles() {
        let (r, _) = frozen(3_000 * ONE);
        let alice = r.depositor.clone();
        r.s.vault.redeem_frozen(&(1_000 * ONE), &alice, &alice, &alice);
        resume(&r, ONE * 108 / 100, ONE * 108 / 100);
        r.s.vault.pause();
        assert_eq!(r.s.vault.try_redeem_frozen(&ONE, &alice, &alice, &alice).unwrap_err().unwrap(), contract_error(4));
        assert_eq!(r.s.vault.try_settle_claim(&alice, &r.eurc).unwrap_err().unwrap(), contract_error(4));
    }

    #[test]
    fn redeem_frozen_is_only_for_a_vault_with_a_frozen_sleeve() {
        let r = setup();
        r.s.env.mock_all_auths();
        let alice = r.depositor.clone();
        assert_eq!(r.s.vault.try_redeem_frozen(&ONE, &alice, &alice, &alice).unwrap_err().unwrap(), contract_error(NO_FROZEN_SLEEVE));
    }

    #[test]
    fn only_the_owner_or_an_approved_operator_can_redeem_frozen() {
        let (r, _) = frozen(3_000 * ONE);
        let alice = r.depositor.clone();
        let mallory = Address::generate(&r.s.env);
        // Mallory signs for herself, but has no allowance on Alice's shares.
        authorize(&r.s, &mallory, "redeem_frozen", (ONE, mallory.clone(), alice.clone(), mallory.clone()).into_val(&r.s.env));
        assert_eq!(r.s.vault.try_redeem_frozen(&ONE, &mallory, &alice, &mallory).unwrap_err().unwrap(), contract_error(7),
            "InsufficientAllowance");
        // Nor can she act as Alice without Alice's signature.
        authorize(&r.s, &mallory, "redeem_frozen", (ONE, mallory.clone(), alice.clone(), alice.clone()).into_val(&r.s.env));
        assert!(r.s.vault.try_redeem_frozen(&ONE, &mallory, &alice, &alice).is_err());
        assert_eq!(r.s.vault.balance(&alice), 10_000 * ONE);
        assert_eq!(r.s.vault.get_claim(&mallory, &r.eurc), 0);
    }

    #[test]
    fn a_settlement_the_cash_cannot_cover_waits_with_the_claim_intact() {
        let (r, held) = frozen(9_000 * ONE);
        let alice = r.depositor.clone();
        let got = r.s.vault.redeem_frozen(&(9_000 * ONE), &alice, &alice, &alice);
        assert_eq!(got.cash, 900 * ONE);
        resume(&r, ONE * 108 / 100, ONE * 107 / 100);
        let units = held * 9_000 / 10_000;
        assert_eq!(r.s.vault.try_settle_claim(&alice, &r.eurc).unwrap_err().unwrap(), contract_error(EXCEEDS_REDEMPTION_CAPACITY));
        assert_eq!(r.s.vault.get_claim(&alice, &r.eurc), units);
        assert_eq!(holdings(&r), (100 * ONE, held - units));
    }

    /// If the issuer claws tokens back while claims are outstanding, the
    /// settlement is capped pro rata to the reserved units still held - the
    /// remaining holders never pay cash for units that are gone.
    #[test]
    fn a_clawback_meanwhile_caps_the_settlement_pro_rata() {
        let (r, held) = frozen(3_000 * ONE);
        let alice = r.depositor.clone();
        r.s.vault.redeem_frozen(&(5_000 * ONE), &alice, &alice, &alice);
        let units = held * 5_000 / 10_000;
        let booked = holdings(&r).1;
        r.eurc_admin.clawback(&r.s.vault_id, &(units / 2));
        resume(&r, ONE * 108 / 100, ONE * 107 / 100);
        assert_eq!(holdings(&r).1, booked, "the remaining holders' units are untouched");
        let present = held - units / 2 - booked;
        let paid_units = units * present / units;
        let paid = r.s.vault.settle_claim(&alice, &r.eurc);
        assert_eq!(paid, paid_units * (ONE * 107 / 100) / ONE);
        assert!(paid_units < units);
        let real = token::Client::new(&r.s.env, &r.eurc).balance(&r.s.vault_id);
        assert_eq!(holdings(&r).1, real, "books equal the real balance after settlement");
        assert_eq!(r.s.vault.get_claim_total(&r.eurc), 0);
    }
}

/// Decision D-D: holders pay 10 % of PROFIT above the per-share high-water
/// mark (conservative NAV), never more than 0.20 %/yr of assets, at most once
/// per day, and nothing when the vault earns nothing. Real profit: EURC bought
/// through a real Soroswap pool, then its two price feeds move.
mod dd {
    use super::w1::*;
    use super::*;

    pub(super) const FEE_BPS: u32 = 1_000;
    pub(super) const YEAR: u64 = 31_536_000;
    const DAY: u64 = 86_400;

    /// W1 stack with a 10 % performance fee; 5,000 USDC of EURC bought.
    pub(super) fn funded() -> R {
        let r = setup_with_stack(deploy_stack_cfg(true, FEE_BPS), usdc_eurc_policy);
        let env = &r.s.env;
        let mut p = proposal(&r, 5_000 * ONE, quote(&r, 5_000 * ONE));
        p.weights_after = Vec::from_array(env, [(Symbol::new(env, "USDC"), 5000u32), (Symbol::new(env, "EURC"), 5000u32)]);
        as_keeper(&r, &p);
        env.cost_estimate().budget().reset_unlimited();
        r.s.vault.rebalance(&p);
        env.mock_all_auths();
        r
    }

    /// Both EURC feeds report `px` at time `at` (ledger moved there).
    pub(super) fn price(r: &R, px: i128, at: u64) {
        let env = &r.s.env;
        env.ledger().set_timestamp(at);
        env.mock_all_auths();
        for id in ["EURC_A", "EURC_B"] {
            r.s.oracle.update_price(&Symbol::new(env, id), &px, &200_000, &at);
        }
    }

    /// Independent model of the D-D formula from on-chain state:
    /// (fee shares, high-water mark afterwards, fee by profit, cap).
    fn model(r: &R, px: i128, elapsed: u64) -> (i128, i128, i128, i128) {
        let (cash, eurc) = holdings(r);
        let total = cash + eurc * px / ONE;
        let supply = r.s.vault.total_supply();
        let hwm = r.s.vault.get_high_water_mark();
        let nav = total * ONE / supply;
        if nav <= hwm {
            return (0, hwm, 0, 0);
        }
        let by_profit = (nav - hwm) * supply / ONE * FEE_BPS as i128 / 10_000;
        let cap = total * 20 * elapsed as i128 / (10_000 * YEAR as i128);
        let fee = by_profit.min(cap);
        let shares = fee * supply / (total - fee);
        (shares, total * ONE / (supply + shares), by_profit, cap)
    }

    #[test]
    fn profit_pays_ten_percent_when_the_cap_does_not_bind() {
        let r = funded();
        let last = r.s.vault.get_last_fee_accrual();
        let px = ONE * 11_016 / 10_000; // EURC +2 % (the minimum)
        price(&r, px, last + YEAR);
        // The other feed reports higher: profit is measured on the MINIMUM,
        // so a single high (or manipulated) source cannot create a fee.
        r.s.oracle.update_price(&Symbol::new(&r.s.env, "EURC_B"), &(ONE * 11_070 / 10_000), &200_000, &(last + YEAR));
        let (shares, hwm, by_profit, cap) = model(&r, px, YEAR);
        assert!(by_profit > 0 && by_profit < cap, "profit-bound case: {by_profit} < {cap}");
        assert_eq!(r.s.vault.accrue_fees(), shares);
        assert_eq!(r.s.vault.balance(&r.s.treasury), shares);
        assert_eq!(r.s.vault.get_high_water_mark(), hwm);
        // The treasury's shares are worth 10 % of the profit: never more, and
        // less only by rounding in the holders' favour (NAV per share floors to
        // 7 decimals, times ~shares/ONE units, plus the share floor).
        let worth = r.s.vault.convert_to_assets(&shares);
        assert!(worth <= by_profit && by_profit - worth <= shares / ONE + 2, "worth {worth} vs fee {by_profit}");
    }

    #[test]
    fn the_annual_cap_binds_on_fast_profit_and_the_rest_is_forgiven() {
        let r = funded();
        let last = r.s.vault.get_last_fee_accrual();
        let px = ONE * 11_016 / 10_000;
        price(&r, px, last + 2 * DAY);
        let (shares, hwm, by_profit, cap) = model(&r, px, 2 * DAY);
        assert!(cap < by_profit, "cap-bound case: {cap} < {by_profit}");
        assert_eq!(r.s.vault.accrue_fees(), shares);
        assert_eq!(r.s.vault.get_high_water_mark(), hwm);
        // Same price a day later: nothing more is charged for that profit.
        price(&r, px, last + 3 * DAY);
        assert_eq!(r.s.vault.accrue_fees(), 0);
    }

    #[test]
    fn no_fee_below_the_high_water_mark_and_only_on_new_highs() {
        let r = funded();
        let last = r.s.vault.get_last_fee_accrual();
        let up = ONE * 11_016 / 10_000;
        price(&r, up, last + YEAR);
        assert!(r.s.vault.accrue_fees() > 0);
        let treasury = r.s.vault.balance(&r.s.treasury);
        // Down 2 %, then back to the old peak: no fee either time.
        price(&r, ONE * 108 / 100, last + YEAR + DAY);
        assert_eq!(r.s.vault.accrue_fees(), 0);
        price(&r, up, last + YEAR + 2 * DAY);
        assert_eq!(r.s.vault.accrue_fees(), 0, "recovering a loss is not profit");
        // Above the peak: a fee on the excess only.
        let higher = ONE * 11_124 / 10_000;
        price(&r, higher, last + 2 * YEAR);
        let (shares, _, _, _) = model(&r, higher, YEAR - 2 * DAY);
        assert!(shares > 0);
        assert_eq!(r.s.vault.accrue_fees(), shares);
        assert_eq!(r.s.vault.balance(&r.s.treasury), treasury + shares);
    }

    #[test]
    fn fees_crystallize_at_most_once_a_day() {
        let r = funded();
        let last = r.s.vault.get_last_fee_accrual();
        price(&r, ONE * 11_016 / 10_000, last + YEAR);
        assert!(r.s.vault.accrue_fees() > 0);
        let at = r.s.vault.get_last_fee_accrual();
        price(&r, ONE * 11_124 / 10_000, at + 3_600);
        assert_eq!(r.s.vault.accrue_fees(), 0, "no second fee within the day");
        assert_eq!(r.s.vault.get_last_fee_accrual(), at);
        price(&r, ONE * 11_124 / 10_000, at + DAY);
        assert!(r.s.vault.accrue_fees() > 0);
    }

    #[test]
    fn no_fee_while_a_funded_sleeve_is_unpriced_and_that_time_is_forfeited() {
        let r = funded();
        let last = r.s.vault.get_last_fee_accrual();
        // A year with stale EURC feeds: no fee, no panic; the clock moves on.
        r.s.env.ledger().set_timestamp(last + YEAR);
        assert_eq!(r.s.vault.accrue_fees(), 0);
        assert_eq!(r.s.vault.get_last_fee_accrual(), last + YEAR);
        // Priced again a day later: the cap covers only that day.
        let px = ONE * 11_016 / 10_000;
        price(&r, px, last + YEAR + DAY);
        let (shares, _, by_profit, cap) = model(&r, px, DAY);
        assert!(cap < by_profit);
        assert_eq!(r.s.vault.accrue_fees(), shares);
    }

    #[test]
    fn a_vault_that_earns_nothing_pays_nothing() {
        let s = deploy_stack_cfg(true, FEE_BPS);
        let alice = Address::generate(&s.env);
        s.usdc_admin.mint(&alice, &(1_000 * ONE));
        s.vault.deposit(&(1_000 * ONE), &alice, &alice, &alice);
        s.env.ledger().set_timestamp(T0 + YEAR);
        assert_eq!(s.vault.accrue_fees(), 0);
        assert_eq!(s.vault.balance(&s.treasury), 0);
        assert_eq!(s.vault.total_supply(), 1_000 * ONE);
    }

    #[test]
    fn the_fee_rate_is_capped_at_ten_percent_in_the_constructor() {
        let ok = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| deploy_stack_cfg(true, FEE_BPS)));
        assert!(ok.is_ok());
        let too_high = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| deploy_stack_cfg(true, FEE_BPS + 1)));
        assert!(too_high.is_err(), "a fee above 10 % of profit is refused");
    }
}

/// Decision D-A / audit A1b: the vault currency, declared in the signed
/// policy as the "numeraire" sleeve, is exempt from the concentration caps on
/// chain - so the AI engine's Cash Reserve allocation (>= 85 % USDC) passes
/// both policy checks, while EURC still counts toward Circle.
mod a1b {
    use super::w1::*;
    use super::*;

    const ALLOCATION_OUT_OF_POLICY: u32 = 27;
    const REBALANCE_REJECTED: u32 = 23;
    const INVALID_SLEEVE_CONFIG: u32 = 17;

    /// Real caps: 25 % single asset, 30 % issuer, 10 % floor.
    fn cash_reserve(usdc_type: &'static str) -> R {
        setup_with(move |s| usdc_eurc_policy_cfg(s, (0, 10_000), (0, 10_000), usdc_type, "cash", 1000, 2500, 3000))
    }

    fn buy_eurc(r: &R, usdc_in: i128) -> Result<(), soroban_sdk::Error> {
        let env = &r.s.env;
        let mut p = proposal(r, usdc_in, quote(r, usdc_in));
        let cash = ((10_000 * ONE - usdc_in) * 10_000 / (10_000 * ONE)) as u32;
        p.weights_after = Vec::from_array(env, [(Symbol::new(env, "USDC"), cash), (Symbol::new(env, "EURC"), 10_000 - cash)]);
        as_keeper(r, &p);
        env.cost_estimate().budget().reset_unlimited();
        match r.s.vault.try_rebalance(&p) {
            Ok(_) => Ok(()),
            Err(e) => Err(e.unwrap()),
        }
    }

    #[test]
    fn a_cash_reserve_rebalance_passes_on_chain_with_the_currency_declared() {
        let r = cash_reserve("numeraire");
        buy_eurc(&r, 1_500 * ONE).unwrap(); // 85 % USDC / ~15 % EURC
        assert_eq!(holdings(&r).0, 8_500 * ONE);
    }

    #[test]
    fn without_the_declaration_the_same_allocation_is_refused() {
        let r = cash_reserve("cash");
        assert_eq!(buy_eurc(&r, 1_500 * ONE), Err(contract_error(REBALANCE_REJECTED)), "85 % USDC breaches the 25 % cap");
        assert_eq!(holdings(&r), (10_000 * ONE, 0));
    }

    #[test]
    fn eurc_still_counts_toward_circle_on_chain() {
        // 35 % EURC (> 30 % Circle cap; the single-asset cap is lifted so the
        // issuer cap alone decides) - claim says 70/30, actual ~65/35.
        let r = setup_with(|s| usdc_eurc_policy_cfg(s, (0, 10_000), (0, 10_000), "numeraire", "cash", 1000, 10_000, 3000));
        let env = &r.s.env;
        let mut p = proposal(&r, 3_500 * ONE, quote(&r, 3_500 * ONE));
        p.weights_after = Vec::from_array(env, [(Symbol::new(env, "USDC"), 7000u32), (Symbol::new(env, "EURC"), 3000u32)]);
        as_keeper(&r, &p);
        env.cost_estimate().budget().reset_unlimited();
        assert_eq!(r.s.vault.try_rebalance(&p).unwrap_err().unwrap(), contract_error(ALLOCATION_OUT_OF_POLICY));
        assert_eq!(holdings(&r), (10_000 * ONE, 0));
    }

    #[test]
    fn the_vault_binds_only_its_own_currency_as_the_numeraire() {
        let s = deploy_stack();
        let env = &s.env;
        let eurc = env.register_stellar_asset_contract_v2(Address::generate(env)).address();
        AssetRegistryClient::new(env, &s.registry_id).add_asset(&AssetEntry {
            contract_address: eurc, asset_id: Symbol::new(env, "EURC"), issuer: Symbol::new(env, "CIRCLE"),
            sleeve_type: RegSleeve::Cash, liquidity_tier: 0, permissionless: true,
            oracle_sources: Vec::from_array(env, [Symbol::new(env, "A"), Symbol::new(env, "B")]),
            eligible_jurisdictions: Vec::new(env), blocked_jurisdictions: Vec::new(env),
            investor_classes_required: Vec::new(env), is_active: true, added_at: T0,
        });
        let sleeves = |cur: &str, kind: &str| Vec::from_array(env, [
            PolicySleeveTargetRef { asset_id: Symbol::new(env, cur), target_weight_bps: 10_000, min_band_bps: 0, max_band_bps: 10_000,
                sleeve_type: Symbol::new(env, kind) }]);
        env.mock_all_auths_allowing_non_root_auth();
        let owner = Address::generate(env);
        let h = soroban_sdk::BytesN::from_array(env, &[0xd1; 32]);
        // EURC is not this USDC vault's currency.
        assert_eq!(s.vault.try_bind_policy(&owner, &h, &1000, &2500, &3000, &50, &500, &sleeves("EURC", "numeraire")).unwrap_err().unwrap(),
            contract_error(INVALID_SLEEVE_CONFIG));
        s.vault.bind_policy(&owner, &h, &1000, &2500, &3000, &50, &500, &sleeves("USDC", "numeraire"));
        assert!(s.vault.get_policy_hash().is_some());
    }
}

/// Decision D-K: a vault's FIRST router takes effect immediately while no
/// shares exist (nobody to protect yet, e.g. a fresh testnet or factory
/// vault); once anyone holds shares - or once a router was ever set - every
/// change waits 48 h.
mod dk {
    use super::*;
    use constella_vault_strategy::TradeRoute as VaultRoute;

    #[test]
    fn the_first_router_is_immediate_while_the_vault_has_no_shares() {
        let s = deploy_stack();
        s.env.mock_all_auths();
        let router = Address::generate(&s.env);
        s.vault.propose_router(&VaultRoute::Soroswap, &router);
        // Set in the same call: no pending window for a depositor to fall into.
        assert_eq!(s.vault.get_router(&VaultRoute::Soroswap), Some(router.clone()));
        assert!(s.vault.try_activate_router(&VaultRoute::Soroswap).is_err(), "nothing pending");
        // A second change (still no shares) waits: a router was already set.
        let other = Address::generate(&s.env);
        s.vault.propose_router(&VaultRoute::Soroswap, &other);
        assert!(s.vault.try_activate_router(&VaultRoute::Soroswap).is_err());
        assert_eq!(s.vault.get_router(&VaultRoute::Soroswap), Some(router));
    }

    #[test]
    fn once_anyone_holds_shares_even_the_first_router_waits_48_hours() {
        let s = deploy_stack();
        s.env.mock_all_auths();
        let user = Address::generate(&s.env);
        s.usdc_admin.mint(&user, &(100 * ONE));
        s.vault.deposit(&(100 * ONE), &user, &user, &user);
        let router = Address::generate(&s.env);
        s.vault.propose_router(&VaultRoute::Soroswap, &router);
        assert!(s.vault.try_activate_router(&VaultRoute::Soroswap).is_err());
        s.env.ledger().set_timestamp(s.env.ledger().timestamp() + 48 * 3600);
        s.vault.activate_router(&VaultRoute::Soroswap);
        assert_eq!(s.vault.get_router(&VaultRoute::Soroswap), Some(router));
    }
}

/// Audit A3 (real yield numbers): the vault records its own conservative NAV
/// per share at most once a day (bounded history), so realised yield comes
/// from the chain itself - never an invented number.
mod a3 {
    use super::w1::*;
    use super::*;

    fn with_eurc() -> R {
        let r = setup();
        let env = &r.s.env;
        let usdc_in = 3_000 * ONE;
        let mut p = proposal(&r, usdc_in, quote(&r, usdc_in));
        p.weights_after = Vec::from_array(env, [(Symbol::new(env, "USDC"), 7000u32), (Symbol::new(env, "EURC"), 3000u32)]);
        as_keeper(&r, &p);
        env.cost_estimate().budget().reset_unlimited();
        r.s.vault.rebalance(&p);
        env.mock_all_auths();
        r
    }

    fn next_day(r: &R, eurc_px: i128) {
        let env = &r.s.env;
        env.ledger().with_mut(|l| { l.timestamp += 86_400; l.sequence_number += 17_280; });
        let t = env.ledger().timestamp();
        // The two EURC feeds differ by 0.5 % (inside the deviation limit), so
        // the conservative NAV (minimum) differs from the deposit NAV (median).
        for (id, px) in [("USDC_A", ONE), ("USDC_B", ONE), ("EURC_A", eurc_px), ("EURC_B", eurc_px + eurc_px / 200)] {
            r.s.oracle.update_price(&Symbol::new(env, id), &px, &200_000, &t);
        }
    }

    #[test]
    fn one_conservative_nav_point_per_day_from_the_chain() {
        let r = with_eurc();
        assert!(r.s.vault.get_nav_history().is_empty());
        let mut px = ONE * 108 / 100;
        for _ in 0..3 {
            next_day(&r, px);
            r.s.vault.accrue_fees();
            r.s.vault.accrue_fees(); // same day: no second point
            px += ONE / 100;
        }
        let h = r.s.vault.get_nav_history();
        assert_eq!(h.len(), 3);
        let last = h.last().unwrap();
        assert_eq!(last.timestamp, r.s.env.ledger().timestamp());
        assert_eq!(last.nav, r.s.vault.get_nav_conservative().unwrap().price, "the vault's own conservative NAV");
        assert!(h.get(0).unwrap().nav < h.get(1).unwrap().nav && h.get(1).unwrap().nav < h.get(2).unwrap().nav, "EURC rose");
    }

    #[test]
    fn unpriced_days_record_nothing_and_history_is_bounded() {
        let r = with_eurc();
        let env = &r.s.env;
        // A day with stale feeds (no push): no point.
        env.ledger().with_mut(|l| { l.timestamp += 86_400; l.sequence_number += 17_280; });
        r.s.vault.accrue_fees();
        assert!(r.s.vault.get_nav_history().is_empty());
        for _ in 0..(constella_vault_strategy::NAV_HISTORY_MAX + 5) {
            next_day(&r, ONE * 108 / 100);
            r.s.vault.accrue_fees();
        }
        let h = r.s.vault.get_nav_history();
        assert_eq!(h.len(), constella_vault_strategy::NAV_HISTORY_MAX);
        assert_eq!(h.last().unwrap().timestamp, env.ledger().timestamp(), "oldest dropped, newest kept");
    }
}

/// Audit L1 / decision D-N - the Collateral Passport, end to end on the REAL
/// Blend v2 pool: a Blend pool priced by the Constella collateral feed lists
/// vault SHARES as collateral (at the vault's own recommended LTV); a
/// depositor borrows USDC against their shares; when the vault cannot value
/// itself the share has no price and borrowing halts; with fresh prices it
/// resumes.
mod collateral_passport {
    use super::w1::*;
    use super::*;
    use constella_collateral_oracle::{Asset as CAsset, CollateralOracle, CollateralOracleClient};
    use constella_testkit::blend::{self, pool::Request, BORROW, FILL_USER_LIQUIDATION, REPAY, SUPPLY, SUPPLY_COLLATERAL, WITHDRAW_COLLATERAL};

    fn refresh(r: &R) {
        let env = &r.s.env;
        let t = env.ledger().timestamp();
        for (id, px) in [("USDC_A", ONE), ("USDC_B", ONE), ("EURC_A", ONE * 108 / 100), ("EURC_B", ONE * 108 / 100)] {
            r.s.oracle.update_price(&Symbol::new(env, id), &px, &200_000, &t);
        }
    }

    struct P { r: R, feed: CollateralOracleClient<'static>, b: blend::BlendEnv<'static> }

    fn setup() -> P {
        let r = super::w1::setup();
        let env = &r.s.env;
        // Vault 70 % USDC / 30 % EURC: its value depends on EURC's price.
        let usdc_in = 3_000 * ONE;
        let mut p = proposal(&r, usdc_in, quote(&r, usdc_in));
        p.weights_after = Vec::from_array(env, [(Symbol::new(env, "USDC"), 7000u32), (Symbol::new(env, "EURC"), 3000u32)]);
        as_keeper(&r, &p);
        env.cost_estimate().budget().reset_unlimited();
        r.s.vault.rebalance(&p);
        env.mock_all_auths();
        let admin = Address::generate(env);
        let feed = CollateralOracleClient::new(env, &env.register(CollateralOracle, (admin, r.s.oracle.address.clone())));
        feed.list_vault(&r.s.vault.address);
        let b = blend::deploy(env, &r.s.usdc_admin, &feed.address); // a week passes
        refresh(&r);
        // List the share token at the vault's own recommended LTV.
        let kit = r.s.vault.get_listing_kit();
        let mut cfg = blend::default_reserve(7);
        cfg.c_factor = kit.recommended_ltv_bps * 1_000; // bps -> 7 decimals
        cfg.l_factor = 0; // collateral only: nobody may borrow the basket shares others have locked (step 18)
        b.pool.queue_set_reserve(&r.s.vault.address, &cfg);
        env.ledger().set_timestamp(env.ledger().timestamp() + 7 * 24 * 3600 + 1);
        b.pool.set_reserve(&r.s.vault.address);
        refresh(&r);
        // A lender provides USDC to borrow.
        let lender = Address::generate(env);
        r.s.usdc_admin.mint(&lender, &(50_000 * ONE));
        b.pool.submit(&lender, &lender, &lender, &Vec::from_array(env, [
            Request { request_type: SUPPLY, address: r.s.usdc_addr.clone(), amount: 50_000 * ONE }]));
        P { r, feed, b }
    }

    fn post_and_borrow(p: &P, shares: i128, debt: i128) -> Result<(), ()> {
        let env = &p.r.s.env;
        let who = &p.r.depositor;
        let mut reqs = Vec::new(env);
        if shares > 0 {
            reqs.push_back(Request { request_type: SUPPLY_COLLATERAL, address: p.r.s.vault.address.clone(), amount: shares });
        }
        reqs.push_back(Request { request_type: BORROW, address: p.r.s.usdc_addr.clone(), amount: debt });
        p.b.pool.try_submit(who, who, who, &reqs).map(|_| ()).map_err(|_| ())
    }

    #[test]
    fn the_feed_quotes_shares_at_the_vaults_conservative_nav_and_assets_via_the_nav_oracle() {
        let p = setup();
        let share = p.feed.lastprice(&CAsset::Stellar(p.r.s.vault.address.clone())).unwrap();
        assert_eq!(share.price, p.r.s.vault.get_nav_conservative().unwrap().price);
        let usdc = p.feed.lastprice(&CAsset::Stellar(p.r.s.usdc_addr.clone()));
        let direct = constella_nav_oracle::NavOracleClient::new(&p.r.s.env, &p.r.s.oracle.address)
            .lastprice(&constella_nav_oracle::Asset::Stellar(p.r.s.usdc_addr.clone()));
        assert_eq!(usdc.map(|x| x.price), direct.map(|x| x.price));
        assert_eq!(p.feed.decimals(), 7);
    }

    #[test]
    fn shares_are_collateral_on_real_blend_and_borrowing_halts_when_the_vault_cannot_value_itself() {
        let p = setup();
        let env = &p.r.s.env;
        let shares = p.r.s.vault.balance(&p.r.depositor);
        assert!(shares > 0);
        let before = p.r.s.usdc.balance(&p.r.depositor);
        post_and_borrow(&p, shares / 2, 1_000 * ONE).expect("borrow against vault shares");
        assert_eq!(p.r.s.usdc.balance(&p.r.depositor), before + 1_000 * ONE);
        assert_eq!(p.b.pool.get_positions(&p.r.depositor).collateral.len(), 1, "shares held as collateral");

        // Feeds go stale (limit 1 h): the vault cannot value EURC, the share
        // has no price, and Blend cannot lend against it.
        env.ledger().set_timestamp(env.ledger().timestamp() + 3_601);
        assert!(p.r.s.vault.get_nav_conservative().is_none());
        assert!(p.feed.lastprice(&CAsset::Stellar(p.r.s.vault.address.clone())).is_none());
        // USDC itself is still priced: the share's missing price is the ONLY cause.
        assert!(p.feed.lastprice(&CAsset::Stellar(p.r.s.usdc_addr.clone())).is_some());
        assert!(post_and_borrow(&p, 0, 100 * ONE).is_err(), "no price -> no lending");

        // Fresh prices: lending resumes.
        refresh(&p.r);
        post_and_borrow(&p, 0, 100 * ONE).expect("borrowing resumes with valid prices");
    }

    #[test]
    fn listing_is_admin_only_permanent_and_requires_a_compatible_vault() {
        let p = setup();
        let env = &p.r.s.env;
        env.mock_all_auths();
        assert_eq!(p.feed.try_list_vault(&p.r.s.vault.address).unwrap_err().unwrap(),
            soroban_sdk::Error::from_contract_error(1), "already listed - and there is no delist");
        // A feed over a DIFFERENT (real) NAV oracle refuses this vault.
        let other = env.register(constella_nav_oracle::NavOracle, (Address::generate(env), p.r.s.usdc_addr.clone(), 7u32, 300u32));
        let admin2 = Address::generate(env);
        let feed2 = CollateralOracleClient::new(env, &env.register(CollateralOracle, (admin2.clone(), other)));
        assert_eq!(feed2.try_list_vault(&p.r.s.vault.address).unwrap_err().unwrap(), soroban_sdk::Error::from_contract_error(2));
        // Only the admin lists: a stranger's signature is not enough.
        let feed3 = CollateralOracleClient::new(env, &env.register(CollateralOracle, (Address::generate(env), p.r.s.oracle.address.clone())));
        let stranger = Address::generate(env);
        env.mock_auths(&[MockAuth { address: &stranger, invoke: &MockAuthInvoke {
            contract: &feed3.address, fn_name: "list_vault", args: (p.r.s.vault.address.clone(),).into_val(env), sub_invokes: &[] } }]);
        assert!(feed3.try_list_vault(&p.r.s.vault.address).is_err());
        assert!(!feed3.is_listed(&p.r.s.vault.address));
        let _ = admin2;
    }

    fn submit(p: &P, who: &Address, reqs: &[(u32, Address, i128)]) -> Result<(), ()> {
        let env = &p.r.s.env;
        let mut v = Vec::new(env);
        for (t, a, n) in reqs {
            v.push_back(Request { request_type: *t, address: a.clone(), amount: *n });
        }
        p.b.pool.try_submit(who, who, who, &v).map(|_| ()).map_err(|_| ())
    }

    fn later(p: &P, seconds: u64) {
        let env = &p.r.s.env;
        env.ledger().with_mut(|l| { l.timestamp += seconds; l.sequence_number += (seconds / 5) as u32; });
        refresh(&p.r);
    }

    /// Step 18: the whole life of a loan. One signature locks and borrows, one repays and unlocks, and the borrower
    /// ends with every share they started with. Asking to repay more than the debt is refunded, because interest
    /// keeps growing between reading the debt and paying it.
    #[test]
    fn a_borrower_gets_every_share_back_after_repaying() {
        let p = setup();
        let (env, who) = (&p.r.s.env, p.r.depositor.clone());
        let (share, usdc) = (p.r.s.vault.address.clone(), p.r.s.usdc_addr.clone());
        let shares = p.r.s.vault.balance(&who);
        let cash = p.r.s.usdc.balance(&who);
        submit(&p, &who, &[(SUPPLY_COLLATERAL, share.clone(), shares), (BORROW, usdc.clone(), 1_000 * ONE)]).expect("lock all and borrow");
        assert_eq!(p.r.s.vault.balance(&who), 0);
        assert_eq!(p.r.s.vault.balance(&p.b.pool.address), shares);
        later(&p, 30 * 86_400);
        // The shares can't leave while the loan needs them.
        assert!(submit(&p, &who, &[(WITHDRAW_COLLATERAL, share.clone(), shares)]).is_err(), "unlocking under a loan is refused");
        p.r.s.usdc_admin.mint(&who, &(100 * ONE)); // interest has to come from somewhere
        let before = p.r.s.usdc.balance(&who);
        submit(&p, &who, &[(REPAY, usdc.clone(), 1_050 * ONE), (WITHDRAW_COLLATERAL, share.clone(), i64::MAX as i128)]).expect("repay all and unlock");
        let paid = before - p.r.s.usdc.balance(&who);
        assert!(paid > 1_000 * ONE && paid < 1_050 * ONE, "the rest of the 1,050 came back: paid {paid}");
        assert_eq!(p.r.s.vault.balance(&who), shares, "every share is back");
        let pos = p.b.pool.get_positions(&who);
        assert!(pos.collateral.is_empty() && pos.liabilities.is_empty(), "nothing left open");
        assert!(p.r.s.usdc.balance(&who) < cash + 100 * ONE, "borrowing cost interest");
        let _ = env;
    }

    /// Step 18 (found by review, 19 Dec 2026): with a liability factor above zero, strangers could borrow the shares
    /// others have locked, and the owner could not unlock them. Blend never lets it be set to zero later.
    #[test]
    fn nobody_can_borrow_the_shares_others_have_locked() {
        let p = setup();
        let env = &p.r.s.env;
        let (share, usdc) = (p.r.s.vault.address.clone(), p.r.s.usdc_addr.clone());
        let shares = p.r.s.vault.balance(&p.r.depositor);
        submit(&p, &p.r.depositor, &[(SUPPLY_COLLATERAL, share.clone(), shares / 2)]).expect("lock");
        let stranger = Address::generate(env);
        p.r.s.usdc_admin.mint(&stranger, &(100_000 * ONE));
        for n in [1, ONE, shares / 10] {
            assert!(submit(&p, &stranger, &[(SUPPLY_COLLATERAL, usdc.clone(), 100_000 * ONE), (BORROW, share.clone(), n)]).is_err(), "borrowed {n} locked shares");
        }
        assert_eq!(p.r.s.vault.balance(&stranger), 0);
    }

    /// Borrowing stops exactly at the basket's own recommended limit, however it is approached.
    #[test]
    fn borrowing_over_the_limit_is_refused() {
        let p = setup();
        let (share, usdc) = (p.r.s.vault.address.clone(), p.r.s.usdc_addr.clone());
        let who = p.r.depositor.clone();
        let shares = p.r.s.vault.balance(&who);
        let value = shares * p.r.s.vault.get_nav_conservative().unwrap().price / ONE;
        let limit = value * p.r.s.vault.get_listing_kit().recommended_ltv_bps as i128 / 10_000 * 75 / 100; // the test kit's USDC factor
        assert!(submit(&p, &who, &[(SUPPLY_COLLATERAL, share.clone(), shares), (BORROW, usdc.clone(), limit + ONE)]).is_err());
        submit(&p, &who, &[(SUPPLY_COLLATERAL, share, shares), (BORROW, usdc.clone(), limit - ONE)]).expect("just under the limit");
        assert!(submit(&p, &who, &[(BORROW, usdc, 2 * ONE)]).is_err(), "and not a second time either");
    }

    /// A loan that outgrows its collateral can be closed by anyone: the lender is paid, the borrower keeps the rest.
    #[test]
    fn an_unhealthy_loan_is_liquidated_and_the_lender_is_paid() {
        let p = setup();
        let env = &p.r.s.env;
        let (share, usdc) = (p.r.s.vault.address.clone(), p.r.s.usdc_addr.clone());
        let who = p.r.depositor.clone();
        let shares = p.r.s.vault.balance(&who);
        let value = shares * p.r.s.vault.get_nav_conservative().unwrap().price / ONE;
        let limit = value * p.r.s.vault.get_listing_kit().recommended_ltv_bps as i128 / 10_000 * 75 / 100;
        submit(&p, &who, &[(SUPPLY_COLLATERAL, share.clone(), shares), (BORROW, usdc.clone(), limit - ONE)]).unwrap();
        let one = |a: &Address| Vec::from_array(env, [a.clone()]);
        assert!(p.b.pool.try_new_auction(&0, &who, &one(&usdc), &one(&share), &50).is_err(), "a healthy loan can't be touched");
        for _ in 0..18 {
            later(&p, 30 * 86_400); // interest alone takes it over the limit
        }
        let owed = p.b.pool.get_positions(&who).liabilities.get(p.b.usdc_index).unwrap();
        let mut sold = None;
        for pct in 1..=100u32 {
            if p.b.pool.try_new_auction(&0, &who, &one(&usdc), &one(&share), &pct).is_ok() {
                sold = Some(pct);
                break;
            }
        }
        let pct = sold.expect("an unhealthy loan can be put up for sale");
        later(&p, 200 * 5); // the point where the full lot is offered for the full debt
        let buyer = Address::generate(env);
        p.r.s.usdc_admin.mint(&buyer, &(100_000 * ONE));
        submit(&p, &buyer, &[(SUPPLY_COLLATERAL, usdc.clone(), 50_000 * ONE), (FILL_USER_LIQUIDATION, who.clone(), 100), (REPAY, usdc.clone(), 40_000 * ONE)]).expect("buyer takes over part of the debt and pays it");
        let after = p.b.pool.get_positions(&who);
        assert!(after.liabilities.get(p.b.usdc_index).unwrap_or(0) < owed, "the debt went down ({pct}% sold)");
        assert!(after.collateral.len() <= 1);
        let left = after.collateral.values().iter().sum::<i128>();
        assert!(left > 0 || after.liabilities.is_empty(), "the borrower keeps what wasn't sold");
    }
}

// ---------------------------------------------------------------------------
// Step 19 (20 Dec 2026): baskets on a thin market got stuck, going in (97 % cash for half a day) and coming out (a holder
// could take 47 % and wait for the rest). docs/plans/STEP-19-EVERY-DEPOSIT-INVESTED.md
// ---------------------------------------------------------------------------
mod step19 {
    use super::w1::*;
    use super::*;
    use constella_vault_strategy::{RebalanceProposal as VP, TradeOperation as VT, TradeRoute as VR};

    const ALLOCATION_OUT_OF_POLICY: u32 = 27;
    const DAILY_LOSS_LIMIT: u32 = 32;

    /// Half dollars, half euros, five points of room, at most 55 % in euros, at least 10 % cash. Signed once, never changed here.
    fn tight() -> R {
        setup_with(|s| usdc_eurc_policy_cfg(s, (4500, 5500), (4500, 5500), "numeraire", "eur_sovereign", 1000, 5500, 5500))
    }

    fn price(r: &R, asset: &Address) -> i128 { if *asset == r.eurc { ONE * 108 / 100 } else { ONE } }

    fn got_for(r: &R, a_in: &Address, a_out: &Address, amount: i128) -> i128 {
        r.router.router_get_amounts_out(&amount, &Vec::from_array(&r.s.env, [a_in.clone(), a_out.clone()])).get(1).unwrap()
    }

    /// The keeper states where the basket is heading (its signed targets) and what it trades now.
    fn going_to_target(r: &R, ops: std::vec::Vec<(Address, Address, i128, i128)>) -> VP {
        let env = &r.s.env;
        let mut p = proposal(r, 1, 1);
        p.weights_after = Vec::from_array(env, [(Symbol::new(env, "USDC"), 5000u32), (Symbol::new(env, "EURC"), 5000u32)]);
        p.deadline = env.ledger().timestamp() + 600;
        let mut v = Vec::new(env);
        for (asset_in, asset_out, amount_in, min_amount_out) in ops {
            v.push_back(VT { asset_in, asset_out, amount_in, min_amount_out, route: VR::Soroswap });
        }
        p.operations = v;
        p
    }

    fn send(r: &R, p: &VP) -> Result<(), soroban_sdk::Error> {
        as_keeper(r, p);
        r.s.env.cost_estimate().budget().reset_unlimited();
        match r.s.vault.try_rebalance(p) { Ok(_) => Ok(()), Err(e) => Err(e.unwrap()) }
    }

    fn trade(r: &R, a_in: &Address, a_out: &Address, amount: i128) -> Result<(), soroban_sdk::Error> {
        let min = got_for(r, a_in, a_out, amount);
        send(r, &going_to_target(r, std::vec![(a_in.clone(), a_out.clone(), amount, min)]))
    }
    fn buy(r: &R, usd: i128) -> Result<(), soroban_sdk::Error> { trade(r, &r.s.usdc_addr.clone(), &r.eurc.clone(), usd * ONE) }
    fn sell(r: &R, eur: i128) -> Result<(), soroban_sdk::Error> { trade(r, &r.eurc.clone(), &r.s.usdc_addr.clone(), eur * ONE) }
    fn out() -> soroban_sdk::Error { contract_error(ALLOCATION_OUT_OF_POLICY) }
    fn euro_share(r: &R) -> i128 { let (c, e) = holdings(r); let e = e * 108 / 100; e * 10_000 / (c + e) }

    /// Half and half, then alice takes out what she can in dollars.
    fn after_a_big_withdrawal() -> R {
        let r = tight();
        buy(&r, 5_000).unwrap();
        r.s.env.mock_all_auths();
        let a = r.depositor.clone();
        r.s.vault.withdraw(&(4_000 * ONE), &a, &a, &a);
        assert!(euro_share(&r) > 8_000, "over every limit: {}", euro_share(&r));
        r
    }

    #[test]
    fn a_basket_fills_in_small_steps_with_its_signed_rules_unchanged() {
        let r = tight();
        for i in 1..=5 {
            buy(&r, 1_000).unwrap();
            assert_eq!(holdings(&r).0, (10_000 - 1_000 * i) * ONE);
        }
        let t = r.s.policy.get_sleeve_targets(&r.s.vault_id);
        assert!(t.iter().all(|t| (t.min_band_bps, t.max_band_bps) == (4500, 5500)), "nobody signed anything new");
        // At its target now: the ordinary rule is back, and a trade that leaves the range is refused.
        assert_eq!(buy(&r, 700).unwrap_err(), out());
    }

    #[test]
    fn a_basket_empties_in_small_steps_after_a_big_withdrawal() {
        let r = after_a_big_withdrawal();
        let mut last = euro_share(&r);
        let mut steps = 0;
        while last > 5_500 {
            sell(&r, 300).unwrap();
            assert!(euro_share(&r) < last);
            last = euro_share(&r);
            steps += 1;
        }
        assert!(steps >= 5, "in steps: {steps}");
    }

    #[test]
    fn a_step_away_from_the_rules_is_refused_both_ways() {
        let r = after_a_big_withdrawal();
        let h = holdings(&r);
        assert_eq!(buy(&r, 10).unwrap_err(), out());
        assert_eq!(buy(&r, 900).unwrap_err(), out());
        assert_eq!(holdings(&r), h);
        let r = tight(); // all cash: buying euros is the only way, and not past the other side
        assert_eq!(buy(&r, 6_000).unwrap_err(), out(), "from too few euros straight to too many");
        assert_eq!(holdings(&r), (10_000 * ONE, 0));
    }

    #[test]
    fn trading_there_and_back_without_getting_closer_is_refused() {
        let r = tight();
        let (u, e) = (r.s.usdc_addr.clone(), r.eurc.clone());
        let got = got_for(&r, &u, &e, 1_000 * ONE);
        let back = got * 108 / 100 * 9951 / 10_000;
        let p = going_to_target(&r, std::vec![(u.clone(), e.clone(), 1_000 * ONE, got), (e, u, got, back)]);
        assert_eq!(send(&r, &p).unwrap_err(), out(), "it ends where it started, only poorer");
        // Hiding it behind a little real progress does not help either.
        let (u, e) = (r.s.usdc_addr.clone(), r.eurc.clone());
        let keep = 20 * ONE;
        let p = going_to_target(&r, std::vec![(u.clone(), e.clone(), 1_000 * ONE, got), (e, u, got - keep, (got - keep) * 108 / 100 * 9951 / 10_000)]);
        assert_eq!(send(&r, &p).unwrap_err(), out());
        assert_eq!(holdings(&r), (10_000 * ONE, 0));
    }

    /// The rule must agree with the signed policy: "no limit broken" here is exactly "accepted" there.
    #[test]
    fn the_vault_and_the_policy_agree_on_what_is_inside_the_limits() {
        let r = tight();
        let env = &r.s.env;
        for (c, e) in [(10_000, 0), (5_000, 5_000), (4_500, 5_500), (4_499, 5_501), (5_500, 4_500), (5_501, 4_499), (900, 9_100), (0, 10_000)] {
            let h = Vec::from_array(env, [(Symbol::new(env, "USDC"), c as i128 * ONE), (Symbol::new(env, "EURC"), e as i128 * ONE)]);
            let policy = r.s.policy.validate_holdings(&r.s.vault_id, &h).is_valid;
            let mine = env.as_contract(&r.s.vault_id, || constella_vault_strategy::limits_broken(env, &h));
            assert_eq!(policy, mine.iter().all(|x| x == 0), "{c}/{e}: {mine:?}");
        }
    }

    // ------------------------------------------------------------------ a limit on what trading may cost
    fn round_trip(r: &R, usd: i128) -> Result<(), soroban_sdk::Error> {
        let (u, e) = (r.s.usdc_addr.clone(), r.eurc.clone());
        let got = got_for(r, &u, &e, usd * ONE);
        let p = going_to_target(r, std::vec![(u.clone(), e.clone(), usd * ONE, got), (e, u, got, got * 108 / 100 * 9951 / 10_000)]);
        send(r, &p)
    }

    #[test]
    fn a_stolen_keeper_key_cannot_wear_a_basket_down() {
        let r = setup_with(|s| usdc_eurc_policy_cfg(s, (0, 10_000), (0, 10_000), "numeraire", "eur_sovereign", 0, 10_000, 10_000));
        let start = r.s.vault.total_assets();
        let mut n = 0;
        let stopped = loop {
            match round_trip(&r, 1_000) { Ok(()) => n += 1, Err(e) => break e }
            assert!(n < 50, "never stopped");
        };
        assert_eq!(stopped, contract_error(DAILY_LOSS_LIMIT));
        assert!(n >= 1, "ordinary trading is not blocked");
        let lost = start - r.s.vault.total_assets();
        assert!(lost > 0 && lost <= start * 50 / 10_000, "lost {lost}: over half a percent of the basket");
        assert_eq!(r.s.vault.trade_loss().lost, lost);
        // Still stopped later that day, for small trades too; open again the next day.
        let env = &r.s.env;
        let t = env.ledger().timestamp();
        env.ledger().set_timestamp(t + 20 * 3600);
        refresh(&r);
        assert_eq!(round_trip(&r, 1_000).unwrap_err(), contract_error(DAILY_LOSS_LIMIT));
        env.ledger().set_timestamp(t + 24 * 3600);
        refresh(&r);
        round_trip(&r, 1_000).unwrap();
        assert!(r.s.vault.trade_loss().lost < lost, "a new day starts at zero");
    }

    fn refresh(r: &R) {
        let env = &r.s.env;
        env.mock_all_auths();
        let now = env.ledger().timestamp();
        for (id, px) in [("USDC_A", ONE), ("USDC_B", ONE), ("EURC_A", ONE * 108 / 100), ("EURC_B", ONE * 108 / 100)] {
            r.s.oracle.update_price(&Symbol::new(env, id), &px, &200_000, &now);
        }
    }

    #[test]
    fn filling_and_emptying_a_whole_basket_on_one_day_stays_under_the_limit() {
        let r = tight();
        for _ in 0..5 { buy(&r, 1_000).unwrap(); }
        r.s.env.mock_all_auths();
        let a = r.depositor.clone();
        r.s.vault.withdraw(&(4_000 * ONE), &a, &a, &a);
        while euro_share(&r) > 5_500 { sell(&r, 300).unwrap(); }
    }

    // ------------------------------------------------------------------ taking your share as it is
    #[test]
    fn a_holder_takes_an_exact_share_of_everything_whatever_the_market_does() {
        let r = after_a_big_withdrawal(); // 6,000-odd shares, far over the limits, under any floor for a normal exit
        let env = &r.s.env;
        let a = r.depositor.clone();
        let all = r.s.vault.balance(&a);
        assert!(r.s.vault.try_redeem(&all, &a, &a, &a).is_err(), "in dollars: not possible");
        let (cash, euro) = holdings(&r);
        let (had, eurc) = (r.s.usdc.balance(&a), token::Client::new(env, &r.eurc));
        // a third first
        let third = all / 3;
        let got = r.s.vault.redeem_in_kind(&third, &a, &a, &a);
        assert_eq!(got.paid, Vec::from_array(env, [(r.s.usdc_addr.clone(), cash * third / all), (r.eurc.clone(), euro * third / all)]));
        assert_eq!((r.s.usdc.balance(&a) - had, eurc.balance(&a)), (cash * third / all, euro * third / all));
        // then everything
        r.s.vault.redeem_in_kind(&(all - third), &a, &a, &a);
        assert_eq!((r.s.usdc.balance(&a) - had, eurc.balance(&a)), (cash, euro), "to the last unit");
        assert_eq!((holdings(&r), r.s.vault.total_supply()), ((0, 0), 0));
    }

    #[test]
    fn the_others_lose_nothing_when_someone_leaves_in_kind() {
        let r = tight();
        buy(&r, 5_000).unwrap();
        let env = &r.s.env;
        env.mock_all_auths();
        let bob = Address::generate(env);
        r.s.usdc_admin.mint(&bob, &(3_333 * ONE));
        r.s.vault.deposit(&(3_333 * ONE), &bob, &bob, &bob);
        let per_share = |r: &R| { let (c, e) = holdings(r); (c * ONE + e * price(r, &r.eurc)) * 1_000 / r.s.vault.total_supply() };
        next_day(&r);
        let before = per_share(&r);
        let a = r.depositor.clone();
        assert_eq!(r.s.vault.try_redeem_in_kind(&1, &a, &a, &a).unwrap_err().unwrap(), contract_error(5), "worth less than one unit of anything");
        for n in [7, 12_345_678_901, 3_000 * ONE] { r.s.vault.redeem_in_kind(&n, &a, &a, &a); }
        let after = per_share(&r);
        assert!(after >= before && after - before < 1_000, "{before} -> {after}");
        assert_eq!(r.s.usdc.balance(&r.s.vault_id), holdings(&r).0, "the books match the tokens");
        assert_eq!(token::Client::new(env, &r.eurc).balance(&r.s.vault_id), holdings(&r).1);
    }

    #[test]
    fn in_kind_needs_no_price() {
        let r = tight();
        buy(&r, 5_000).unwrap();
        r.s.env.ledger().set_timestamp(r.now + 3 * 86_400); // every feed is stale
        r.s.env.mock_all_auths();
        let a = r.depositor.clone();
        assert!(r.s.vault.try_redeem(&ONE, &a, &a, &a).is_err());
        let (cash, euro) = holdings(&r);
        r.s.vault.redeem_in_kind(&r.s.vault.balance(&a), &a, &a, &a);
        assert_eq!((r.s.usdc.balance(&a), token::Client::new(&r.s.env, &r.eurc).balance(&a)), (cash, euro));
    }

    #[test]
    fn in_kind_follows_the_same_permissions_as_every_other_exit() {
        let r = tight();
        buy(&r, 5_000).unwrap();
        let env = &r.s.env;
        let (a, thief) = (r.depositor.clone(), Address::generate(env));
        // Only the operator's own signature counts, and an operator needs the owner's allowance.
        authorize(&r.s, &thief, "redeem_in_kind", (ONE, thief.clone(), a.clone(), thief.clone()).into_val(env));
        assert_eq!(r.s.vault.try_redeem_in_kind(&ONE, &thief, &a, &thief).unwrap_err().unwrap(), contract_error(7));
        authorize(&r.s, &thief, "redeem_in_kind", (ONE, thief.clone(), a.clone(), a.clone()).into_val(env));
        assert!(r.s.vault.try_redeem_in_kind(&ONE, &thief, &a, &a).is_err(), "signed by somebody else");
        env.mock_all_auths();
        r.s.vault.approve(&a, &thief, &(5 * ONE), &(env.ledger().sequence() + 100));
        r.s.vault.redeem_in_kind(&(5 * ONE), &thief, &a, &thief);
        assert_eq!(r.s.vault.try_redeem_in_kind(&ONE, &thief, &a, &thief).unwrap_err().unwrap(), contract_error(7), "used up");
        // Amounts.
        let all = r.s.vault.balance(&a);
        assert_eq!(r.s.vault.try_redeem_in_kind(&(all + 1), &a, &a, &a).unwrap_err().unwrap(), contract_error(6));
        assert_eq!(r.s.vault.try_redeem_in_kind(&0, &a, &a, &a).unwrap_err().unwrap(), contract_error(5));
        assert_eq!(r.s.vault.try_redeem_in_kind(&-1, &a, &a, &a).unwrap_err().unwrap(), contract_error(5));
        // A pause stops it like every exit (at most 7 days, decision D-T).
        r.s.vault.pause();
        assert_eq!(r.s.vault.try_redeem_in_kind(&ONE, &a, &a, &a).unwrap_err().unwrap(), contract_error(4));
    }

    #[test]
    fn units_reserved_for_someone_elses_claim_are_not_handed_out() {
        let r = tight();
        buy(&r, 5_000).unwrap();
        let env = &r.s.env;
        env.mock_all_auths();
        let (a, bob) = (r.depositor.clone(), Address::generate(env));
        r.s.vault.transfer(&a, &bob, &(2_000 * ONE));
        // Euro feeds stop; bob leaves with a claim on his euros.
        env.ledger().set_timestamp(r.now + 3_601);
        r.s.vault.redeem_frozen(&(2_000 * ONE), &bob, &bob, &bob);
        let owed = r.s.vault.get_claim(&bob, &r.eurc);
        assert!(owed > 0);
        // Alice takes everything that is hers: exactly bob's euros stay.
        r.s.vault.redeem_in_kind(&r.s.vault.balance(&a), &a, &a, &a);
        assert_eq!(token::Client::new(env, &r.eurc).balance(&r.s.vault_id), owed);
        assert_eq!(r.s.vault.get_claim(&bob, &r.eurc), owed);
    }

    fn next_day(r: &R) {
        later(r, 28 * 3600);
    }

    /// Found by the attack review: deposits are priced by the oracle, an exit in kind pays the real assets. With a price that lags
    /// the market, buying and leaving in one go took the difference from everybody else.
    #[test]
    fn nobody_can_jump_in_and_straight_out_with_the_real_assets() {
        let r = tight();
        buy(&r, 5_000).unwrap();
        let env = &r.s.env;
        env.mock_all_auths();
        let (a, bob, friend) = (r.depositor.clone(), Address::generate(env), Address::generate(env));
        let fresh_shares = contract_error(34);
        r.s.usdc_admin.mint(&bob, &(4_000 * ONE));
        let got = r.s.vault.deposit(&(4_000 * ONE), &bob, &bob, &bob);
        assert_eq!(r.s.vault.fresh_shares(&bob).0, got);
        assert_eq!(r.s.vault.try_redeem_in_kind(&got, &bob, &bob, &bob).unwrap_err().unwrap(), fresh_shares);
        assert_eq!(r.s.vault.try_redeem_in_kind(&7, &bob, &bob, &bob).unwrap_err().unwrap(), fresh_shares, "not even a little");
        // Passing them on does not make them older.
        r.s.vault.transfer(&bob, &friend, &got);
        assert_eq!((r.s.vault.fresh_shares(&friend).0, r.s.vault.fresh_shares(&bob).0), (got, 0));
        assert_eq!(r.s.vault.try_redeem_in_kind(&got, &friend, &friend, &friend).unwrap_err().unwrap(), fresh_shares);
        // Nor does mixing them with settled ones.
        next_day(&r);
        r.s.usdc_admin.mint(&bob, &(1_000 * ONE));
        let more = r.s.vault.deposit(&(1_000 * ONE), &friend, &bob, &bob);
        assert_eq!(r.s.vault.try_redeem_in_kind(&(got + 1), &friend, &friend, &friend).unwrap_err().unwrap(), fresh_shares);
        r.s.vault.redeem_in_kind(&got, &friend, &friend, &friend);
        assert_eq!((r.s.vault.balance(&friend), r.s.vault.fresh_shares(&friend).0), (more, more), "the settled ones left");
        assert_eq!(r.s.vault.try_redeem_in_kind(&7, &friend, &friend, &friend).unwrap_err().unwrap(), fresh_shares);
        // Dollars are never held back.
        r.s.vault.redeem(&(more / 2), &friend, &friend, &friend);
        let _ = a;
    }

    fn later(r: &R, seconds: u64) {
        r.s.env.ledger().set_timestamp(r.s.env.ledger().timestamp() + seconds);
        refresh(r);
    }

    fn two_holders() -> (R, Address, Address) {
        let r = tight();
        buy(&r, 5_000).unwrap();
        r.s.env.mock_all_auths();
        let (a, bob) = (r.depositor.clone(), Address::generate(&r.s.env));
        r.s.usdc_admin.mint(&bob, &(6_000 * ONE));
        (r, a, bob)
    }

    /// Found by the second attack review: waiting times used to be averaged, so a little new money mixed with a lot of nearly
    /// settled money got out in minutes - and a lending pool mixes everybody's.
    #[test]
    fn mixing_new_shares_with_old_ones_never_lets_the_new_ones_out_early() {
        let (r, a, bob) = two_holders();
        let pool = Address::generate(&r.s.env); // stands for any contract that holds many people's shares
        r.s.vault.transfer(&a, &pool, &(9_000 * ONE)); // fresh since the start
        later(&r, 22 * 3600);
        let got = r.s.vault.deposit(&(10 * ONE), &bob, &bob, &bob);
        let until = r.s.vault.fresh_shares(&bob).1;
        r.s.vault.transfer(&bob, &pool, &got);
        r.s.vault.transfer(&pool, &bob, &got);
        assert_eq!(r.s.vault.fresh_shares(&bob), (got, until), "in and out of the pool: the same wait");
        // Bob collects old shares around his new ones: the old ones settle on time, the new ones do not settle with them.
        r.s.vault.transfer(&a, &bob, &(1_000 * ONE));
        later(&r, 6 * 3600);
        assert_eq!(r.s.vault.fresh_shares(&bob), (got, until));
        r.s.vault.redeem_in_kind(&(1_000 * ONE), &bob, &bob, &bob);
        assert_eq!(r.s.vault.try_redeem_in_kind(&got, &bob, &bob, &bob).unwrap_err().unwrap(), contract_error(34));
        r.s.env.ledger().set_timestamp(until - 1);
        refresh(&r);
        assert!(r.s.vault.try_redeem_in_kind(&got, &bob, &bob, &bob).is_err());
        r.s.env.ledger().set_timestamp(until);
        refresh(&r);
        r.s.vault.redeem_in_kind(&got, &bob, &bob, &bob);
    }

    #[test]
    fn a_stranger_cannot_keep_someone_waiting_by_sending_them_fresh_shares() {
        let (r, a, bob) = two_holders();
        let mine = r.s.vault.fresh_shares(&a);
        assert_eq!(mine.0, 10_000 * ONE);
        assert!(mine.1 >= r.now + 86_400 && mine.1 < r.now + 86_400 + 4 * 3600);
        r.s.vault.deposit(&(100 * ONE), &bob, &bob, &bob);
        let mut sent = 0;
        for _ in 0..12 {
            later(&r, 2 * 3600);
            sent += r.s.vault.deposit(&ONE, &a, &bob, &bob);
        }
        r.s.env.ledger().set_timestamp(mine.1);
        refresh(&r);
        assert!(r.s.vault.fresh_shares(&a).0 <= sent, "only the specks wait");
        r.s.vault.redeem_in_kind(&(10_000 * ONE), &a, &a, &a); // all of hers, on time
    }

    #[test]
    fn a_basket_that_is_only_yours_can_be_taken_whole_at_once() {
        let r = tight();
        buy(&r, 5_000).unwrap();
        r.s.env.mock_all_auths();
        let (a, friend) = (r.depositor.clone(), Address::generate(&r.s.env));
        assert_eq!(r.s.vault.fresh_shares(&a).0, 10_000 * ONE);
        r.s.vault.transfer(&a, &friend, &ONE); // a speck of somebody else's cannot hold her up
        r.s.vault.transfer(&a, &r.s.treasury, &(50 * ONE)); // nor can the fee's shares
        r.s.vault.redeem_in_kind(&(9_000 * ONE), &a, &a, &a);
        assert_eq!(r.s.vault.fresh_shares(&a).0, 949 * ONE);
        // A hundred dollars of somebody else's does: that is real money to protect, however small its share.
        r.s.vault.transfer(&a, &friend, &(100 * ONE));
        assert_eq!(r.s.vault.try_redeem_in_kind(&(800 * ONE), &a, &a, &a).unwrap_err().unwrap(), contract_error(34));
    }

    /// Half a percent of a basket is still somebody's fifty dollars (second attack review: "1 % or less" used to count as nobody).
    #[test]
    fn a_small_holder_next_to_a_large_one_is_protected_too() {
        let r = tight();
        buy(&r, 5_000).unwrap();
        r.s.env.mock_all_auths();
        let (a, friend) = (r.depositor.clone(), Address::generate(&r.s.env));
        r.s.vault.transfer(&a, &friend, &(50 * ONE));
        assert_eq!(r.s.vault.try_redeem_in_kind(&(9_000 * ONE), &a, &a, &a).unwrap_err().unwrap(), contract_error(34));
    }

    #[test]
    fn the_vault_itself_cannot_be_the_receiver() {
        let r = tight();
        buy(&r, 5_000).unwrap();
        r.s.env.mock_all_auths();
        let a = r.depositor.clone();
        assert_eq!(r.s.vault.try_redeem_in_kind(&ONE, &r.s.vault_id, &a, &a).unwrap_err().unwrap(), contract_error(3));
        assert_eq!(r.s.vault.balance(&a), 10_000 * ONE);
    }

    #[test]
    fn a_step_fits_the_network_limits() {
        let r = tight();
        let p = going_to_target(&r, std::vec![(r.s.usdc_addr.clone(), r.eurc.clone(), 1_000 * ONE, got_for(&r, &r.s.usdc_addr, &r.eurc, 1_000 * ONE))]);
        as_keeper(&r, &p);
        r.s.env.cost_estimate().budget().reset_unlimited();
        r.s.vault.rebalance(&p);
        let used = r.s.env.cost_estimate().resources();
        assert!(used.instructions < 150_000_000 && used.mem_bytes < 40 * 1024 * 1024, "{} instructions (limit 400M), {} bytes", used.instructions, used.mem_bytes);
    }

    /// An account that may not hold euros (no trustline, or frozen by the issuer) still gets everything else.
    #[test]
    fn a_token_that_cannot_be_sent_is_kept_for_the_holder() {
        let r = tight();
        buy(&r, 5_000).unwrap();
        let env = &r.s.env;
        env.mock_all_auths();
        let (a, other) = (r.depositor.clone(), Address::generate(env));
        let eurc = token::Client::new(env, &r.eurc);
        r.eurc_admin.mint(&a, &1);
        r.eurc_admin.set_authorized(&a, &false);
        let (cash, euro) = holdings(&r);
        let got = r.s.vault.redeem_in_kind(&(4_000 * ONE), &a, &a, &a);
        let kept = euro * 4_000 / 10_000;
        assert_eq!(got.owed, Vec::from_array(env, [(r.eurc.clone(), kept)]));
        assert_eq!(r.s.usdc.balance(&a), cash * 4_000 / 10_000);
        // It never turns into the others' cash, even though euros have a price.
        assert_eq!(r.s.vault.try_settle_claim(&a, &r.eurc).unwrap_err().unwrap(), contract_error(30));
        // The others' value is untouched, and nobody else can walk off with the kept euros.
        assert_eq!(holdings(&r), (cash - cash * 4_000 / 10_000, euro - kept));
        // Alice sends them to an account that can hold them.
        assert_eq!(r.s.vault.collect_in_kind(&a, &r.eurc, &kept, &other), (r.eurc.clone(), kept));
        assert_eq!((eurc.balance(&other), r.s.vault.get_claim_total(&r.eurc)), (kept, 0));
        assert_eq!(eurc.balance(&r.s.vault_id), holdings(&r).1);
    }

    /// The issuer takes tokens back: everyone who is waiting shares the loss, as with `redeem_frozen`.
    #[test]
    fn a_clawback_is_shared_by_those_who_wait_and_never_paid_by_the_others() {
        let r = tight();
        buy(&r, 5_000).unwrap();
        let env = &r.s.env;
        env.mock_all_auths();
        let (a, other) = (r.depositor.clone(), Address::generate(env));
        r.eurc_admin.mint(&a, &1);
        r.eurc_admin.set_authorized(&a, &false);
        r.s.vault.redeem_in_kind(&(4_000 * ONE), &a, &a, &a);
        let kept = r.s.vault.get_owed_in_kind(&a, &r.eurc);
        r.eurc_admin.clawback(&r.s.vault_id, &(kept / 2));
        let booked = holdings(&r).1;
        let (_, got) = r.s.vault.collect_in_kind(&a, &r.eurc, &kept, &other);
        assert!((got - (kept - kept / 2)).abs() <= 1, "{got} of {kept}");
        assert!(token::Client::new(env, &r.eurc).balance(&r.s.vault_id) >= booked - 1);
    }
}

/// Step 20 (piece C4b): the new asset kinds (gold, bitcoin, foreign government bonds) end to end on the REAL registry,
/// policy, price contract, vault and Soroswap. Every basket is USDC (the vault's currency) plus the asset(s) under test,
/// priced by two sources and traded through a real Soroswap USDC/asset pool seeded at the oracle price. Prices are
/// realistic (gold 3,650 USD, bitcoin 45,000, CETES 0.0597; all tokens 7 decimals) so decimals and sizing are exercised.
mod step20 {
    use super::*;
    use constella_vault_strategy::{RebalanceProposal as VP, TradeOperation as VT, TradeRoute as VR};

    const DELAY: u64 = 48 * 3600;
    const POOL_USD: i128 = 5_000_000; // dollars of USDC on the pool's side; the asset side is worth the same
    const DEVIATION_300: u32 = 300; // owner decision 21 Dec: gold and bitcoin on testnet

    #[derive(Clone, Copy, PartialEq, Debug)]
    enum Kind {
        Gold,
        Bitcoin,
        Cetes,
    }

    impl Kind {
        fn id(self) -> &'static str { match self { Kind::Gold => "GOLD", Kind::Bitcoin => "BTC", Kind::Cetes => "CETES" } }
        fn feeds(self) -> [&'static str; 2] { match self { Kind::Gold => ["GOLD_A", "GOLD_B"], Kind::Bitcoin => ["BTC_A", "BTC_B"], Kind::Cetes => ["CETES_A", "CETES_B"] } }
        fn issuer(self) -> &'static str { match self { Kind::Gold => "MATRIXDOCK", Kind::Bitcoin => "TESTBTC", Kind::Cetes => "ETHERFUSE" } }
        /// How the owner signs the holding in the policy.
        fn label(self) -> &'static str { match self { Kind::Gold => "gold", Kind::Bitcoin => "bitcoin", Kind::Cetes => "foreign_sovereign" } }
        fn registry(self) -> RegSleeve { match self { Kind::Gold => RegSleeve::Gold, Kind::Bitcoin => RegSleeve::Bitcoin, Kind::Cetes => RegSleeve::ForeignSovereign } }
        fn held(self) -> SleeveType { match self { Kind::Gold => SleeveType::Gold, Kind::Bitcoin => SleeveType::Bitcoin, Kind::Cetes => SleeveType::ForeignSovereign } }
        /// USD per whole token, 7 decimals.
        fn price(self) -> i128 { match self { Kind::Gold => 3_650 * ONE, Kind::Bitcoin => 45_000 * ONE, Kind::Cetes => 597_000 } }
    }

    struct W {
        s: Stack<'static>,
        assets: std::vec::Vec<(Kind, Address)>,
        router: soroswap_router::Client<'static>,
        keeper: Address,
        alice: Address,
    }

    impl W {
        fn addr(&self, k: Kind) -> Address { self.assets.iter().find(|(x, _)| *x == k).unwrap().1.clone() }
        fn token(&self, k: Kind) -> token::Client<'static> { token::Client::new(&self.s.env, &self.addr(k)) }
        fn cash(&self) -> i128 { self.s.vault.get_sleeves().get(0).unwrap().current_balance }
        fn held(&self, k: Kind) -> i128 {
            self.s.vault.get_sleeves().iter().find(|x| x.contract_address == self.addr(k)).unwrap().current_balance
        }
    }

    /// USDC + `kinds`, each asset at a 10 % target (USDC the rest), bands 0-30 % for the assets and 50-100 % for USDC,
    /// at most 25 % in one asset or issuer, at least 10 % cash, 0.5 % slippage. A real Soroswap pool per asset, the
    /// oracle sleeve of each asset at `threshold_bps` between its two sources, a keeper and 10,000 USDC deposited.
    fn world(kinds: &[Kind], threshold_bps: u32) -> W {
        let s = deploy_stack_with(false);
        let env = &s.env;
        let registry = AssetRegistryClient::new(env, &s.registry_id);

        let mut assets = std::vec::Vec::new();
        let mut targets = Vec::new(env);
        targets.push_back(SleeveTarget {
            asset_id: Symbol::new(env, "USDC"),
            target_weight_bps: 10_000 - 1_000 * kinds.len() as u32,
            min_band_bps: 5_000,
            max_band_bps: 10_000,
            sleeve_type: Symbol::new(env, "numeraire"),
        });
        for &k in kinds {
            let sac = env.register_stellar_asset_contract_v2(Address::generate(env));
            let addr = sac.address();
            registry.add_asset(&AssetEntry {
                contract_address: addr.clone(),
                asset_id: Symbol::new(env, k.id()),
                issuer: Symbol::new(env, k.issuer()),
                sleeve_type: k.registry(),
                liquidity_tier: 1,
                permissionless: true,
                oracle_sources: Vec::from_array(env, [Symbol::new(env, k.feeds()[0]), Symbol::new(env, k.feeds()[1])]),
                eligible_jurisdictions: Vec::new(env),
                blocked_jurisdictions: Vec::new(env),
                investor_classes_required: Vec::new(env),
                is_active: true,
                added_at: T0,
            });
            let key = Symbol::new(env, k.id());
            s.oracle.configure_sleeve(&key, &threshold_bps, &2);
            for feed in k.feeds() {
                let mut src = oracle_source(env, feed, &addr, k.price());
                src.sleeve = key.clone();
                s.oracle.register_source(&src);
            }
            targets.push_back(SleeveTarget {
                asset_id: key,
                target_weight_bps: 1_000,
                min_band_bps: 0,
                max_band_bps: 3_000,
                sleeve_type: Symbol::new(env, k.label()),
            });
            assets.push((k, addr));
        }
        let owner = Address::generate(env);
        s.policy.register_policy(
            &s.vault_id, &owner, &soroban_sdk::BytesN::from_array(env, &[0x20; 32]), &s.registry_id,
            &1_000, &2_500, &2_500, &50, &500, &targets,
        );

        let mut sleeves = Vec::new(env);
        sleeves.push_back(SleeveState { asset_id: String::from_str(env, "USDC"), contract_address: s.usdc_addr.clone(),
            target_weight_bps: 10_000 - 1_000 * kinds.len() as u32, band_bps: 5_000, current_balance: 0,
            sleeve_type: SleeveType::CashStable, liquidity_tier: 0 });
        for (k, addr) in &assets {
            sleeves.push_back(SleeveState { asset_id: String::from_str(env, k.id()), contract_address: addr.clone(),
                target_weight_bps: 1_000, band_bps: 3_000, current_balance: 0, sleeve_type: k.held(), liquidity_tier: 1 });
        }
        s.vault.set_sleeves(&sleeves);

        // Real Soroswap, one pool per asset, seeded at the oracle price and POOL_USD deep on each side.
        let pair_hash = env.deployer().upload_contract_wasm(SOROSWAP_PAIR_WASM);
        let factory = soroswap_factory::Client::new(env, &env.register(soroswap_factory::WASM, ()));
        factory.initialize(&Address::generate(env), &pair_hash);
        let router = soroswap_router::Client::new(env, &env.register(soroswap_router::WASM, ()));
        router.initialize(&factory.address);
        let lp = Address::generate(env);
        for (k, addr) in &assets {
            let usd = POOL_USD * ONE;
            let units = usd * ONE / k.price();
            s.usdc_admin.mint(&lp, &usd);
            token::StellarAssetClient::new(env, addr).mint(&lp, &units);
            router.add_liquidity(&s.usdc_addr, addr, &usd, &units, &0, &0, &lp, &(T0 + 10_000));
        }
        s.vault.propose_router(&VR::Soroswap, &router.address); // a fresh vault: the first router is immediate
        env.ledger().set_timestamp(T0 + DELAY);
        let keeper = Address::generate(env);
        s.vault.set_keeper(&keeper);
        let alice = Address::generate(env);
        let w = W { s, assets, router, keeper, alice };
        refresh(&w);
        w.s.usdc_admin.mint(&w.alice, &(10_000 * ONE));
        w.s.vault.deposit(&(10_000 * ONE), &w.alice, &w.alice, &w.alice);
        w
    }

    /// Every feeder pushes its price again, as of the ledger's time.
    fn refresh(w: &W) {
        let env = &w.s.env;
        env.mock_all_auths();
        let now = env.ledger().timestamp();
        for (k, _) in &w.assets {
            for feed in k.feeds() {
                w.s.oracle.update_price(&Symbol::new(env, feed), &k.price(), &200_000, &now);
            }
        }
    }

    fn later(w: &W, seconds: u64) {
        let env = &w.s.env;
        env.ledger().set_timestamp(env.ledger().timestamp() + seconds);
        refresh(w);
    }

    fn quote(w: &W, a_in: &Address, a_out: &Address, amount: i128) -> i128 {
        w.router.router_get_amounts_out(&amount, &Vec::from_array(&w.s.env, [a_in.clone(), a_out.clone()])).get(1).unwrap()
    }

    /// The keeper's proposal: buy each `(asset, usd)` for its USDC at the pool's own quote less `give_up_bps`, heading for
    /// the signed targets.
    fn proposal(w: &W, buys: &[(Kind, i128)], give_up_bps: i128) -> VP {
        let env = &w.s.env;
        let mut ops = Vec::new(env);
        for &(k, usd) in buys {
            let got = quote(w, &w.s.usdc_addr, &w.addr(k), usd * ONE);
            ops.push_back(VT { asset_in: w.s.usdc_addr.clone(), asset_out: w.addr(k), amount_in: usd * ONE,
                min_amount_out: got * (10_000 - give_up_bps) / 10_000, route: VR::Soroswap });
        }
        let mut weights = Vec::new(env);
        weights.push_back((Symbol::new(env, "USDC"), 10_000 - 1_000 * w.assets.len() as u32));
        for (k, _) in &w.assets {
            weights.push_back((Symbol::new(env, k.id()), 1_000u32));
        }
        VP {
            vault: w.s.vault_id.clone(),
            policy_hash: w.s.policy.get_policy_hash(&w.s.vault_id),
            operations: ops,
            weights_after: weights,
            deadline: env.ledger().timestamp() + 600,
            proposer: w.keeper.clone(),
        }
    }

    /// The simulation budget's own cap is lifted here (the SDK's auth snapshot of a deep call tree, not the contracts,
    /// exhausts it: see w1); the multi-market test below does NOT lift it.
    fn send(w: &W, p: &VP) -> Result<(), soroban_sdk::Error> {
        authorize(&w.s, &w.keeper, "rebalance", (p.clone(),).into_val(&w.s.env));
        w.s.env.cost_estimate().budget().reset_unlimited();
        match w.s.vault.try_rebalance(p) { Ok(_) => Ok(()), Err(e) => Err(e.unwrap()) }
    }

    fn buy(w: &W, k: Kind, usd: i128) -> Result<(), soroban_sdk::Error> { send(w, &proposal(w, &[(k, usd)], 0)) }

    // -------------------------------------------------------------------------------------------- 1. a keeper buys
    fn a_keeper_buys_the_asset_through_real_soroswap(k: Kind) {
        let w = world(&[k], DEVIATION_300);
        let p = proposal(&w, &[(k, 1_000)], 0);
        let out = p.operations.get(0).unwrap().min_amount_out;
        assert!(out > 0);
        // At the oracle price 1,000 USD buys 1000/price tokens, less the pool's 0.3 % fee and a sliver of impact.
        let fair = 1_000 * ONE * ONE / k.price();
        assert!(out < fair && out > fair * 9_950 / 10_000, "{k:?}: got {out} for fair {fair}");

        // Beyond the signed 0.5 % slippage: refused, nothing moves.
        let greedy = proposal(&w, &[(k, 1_000)], 200);
        assert!(send(&w, &greedy).is_err(), "{k:?}: 2 % under the pool's quote is beyond the signed 0.5 %");
        assert_eq!((w.cash(), w.held(k)), (10_000 * ONE, 0));

        send(&w, &p).unwrap();
        assert!(w.s.env.auths().iter().all(|(a, _)| *a == w.keeper), "only the keeper signs");
        // Booked from measured token deltas, equal to the real balances.
        assert_eq!((w.cash(), w.held(k)), (9_000 * ONE, out));
        assert_eq!(w.s.usdc.balance(&w.s.vault_id), 9_000 * ONE);
        assert_eq!(w.token(k).balance(&w.s.vault_id), out);
        // The basket is worth what it was, less the trade's cost (about 0.3 % of 1,000 USD), priced per asset.
        let total = w.s.vault.total_assets();
        assert_eq!(total, 9_000 * ONE + out * k.price() / ONE);
        assert!(total < 10_000 * ONE && total > 10_000 * ONE - 5 * ONE, "{k:?}: total {total}");
    }

    // -------------------------------------------------------------------------------------------- 2. both exits
    fn a_depositor_leaves_in_dollars_and_in_kind(k: Kind) {
        let w = world(&[k], DEVIATION_300);
        buy(&w, k, 1_000).unwrap();
        let env = &w.s.env;
        env.mock_all_auths();
        let bob = Address::generate(env);
        w.s.usdc_admin.mint(&bob, &(1_000 * ONE));
        w.s.vault.deposit(&(1_000 * ONE), &bob, &bob, &bob); // someone else stays, so alice's fresh shares must wait their day
        let a = w.alice.clone();

        // The instant part, in dollars: exactly what was asked, and the asset stays in the basket.
        let (usd_before, asset_before) = (w.s.usdc.balance(&a), w.held(k));
        let shares = w.s.vault.withdraw(&(2_000 * ONE), &a, &a, &a);
        assert!(shares > 0);
        assert_eq!(w.s.usdc.balance(&a) - usd_before, 2_000 * ONE);
        assert_eq!((w.held(k), w.token(k).balance(&w.s.vault_id)), (asset_before, asset_before));
        assert_eq!(w.token(k).balance(&a), 0, "dollars means dollars");

        // The rest in kind, after the day fresh shares wait: the asset token itself, in proportion.
        later(&w, 28 * 3600);
        env.mock_all_auths();
        let all = w.s.vault.balance(&a);
        let (cash, units, supply) = (w.cash(), w.held(k), w.s.vault.total_supply());
        let third = all / 3;
        let got = w.s.vault.redeem_in_kind(&third, &a, &a, &a);
        let (want_cash, want_units) = (cash * third / supply, units * third / supply);
        assert!(want_units > 0);
        assert_eq!(got.paid, Vec::from_array(env, [(w.s.usdc_addr.clone(), want_cash), (w.addr(k), want_units)]));
        assert!(got.owed.is_empty());
        assert_eq!(w.token(k).balance(&a), want_units, "the asset token itself reached the depositor");
        assert_eq!(w.token(k).balance(&w.s.vault_id), units - want_units);
        assert_eq!(w.held(k), units - want_units, "the books follow the tokens");
        // Then everything that is left of hers.
        let rest = w.s.vault.balance(&a);
        w.s.vault.redeem_in_kind(&rest, &a, &a, &a);
        assert_eq!(w.s.vault.balance(&a), 0);
        assert!(w.token(k).balance(&a) > want_units);
    }

    // -------------------------------------------------------------------------------------------- 3. no borrowing power
    fn the_risk_sheet_gives_the_kind_no_borrowing_power(k: Kind) {
        let w = world(&[k], DEVIATION_300);
        let cash_only = w.s.vault.get_risk_sheet();
        assert_eq!(cash_only.recommended_haircut_bps, 1_000, "all cash: cash's own 10 %");
        buy(&w, k, 1_000).unwrap();
        let sheet = w.s.vault.get_risk_sheet();
        let (c, a) = (w.cash(), w.held(k) * k.price() / ONE);
        let total = c + a;
        // The asset is weighted at a 100 % haircut: ceil((10 % of cash + 100 % of the asset) / total).
        let expected = (c * 1_000 + a * 10_000 + total - 1) / total;
        assert_eq!(sheet.recommended_haircut_bps as i128, expected, "{k:?}");
        assert_eq!(sheet.recommended_ltv_bps as i128, 10_000 - expected);
        // In dollars: what can be borrowed is 90 % of the cash and nothing for the asset (to a basis point of rounding).
        let power = sheet.recommended_ltv_bps as i128 * total;
        assert!(power <= 9_000 * c && power >= 9_000 * c - total, "{k:?}: power {power} vs 90% of cash {}", 9_000 * c);
        // And it is a weaker sheet than the same money in an asset with a number: the asset adds nothing, only dilutes.
        assert!(sheet.recommended_haircut_bps > cash_only.recommended_haircut_bps);
    }

    // -------------------------------------------------------------------------------------------- 6. the kind must be the registry's
    fn a_holding_must_carry_its_registry_kind(k: Kind) {
        let w = world(&[k], DEVIATION_300);
        w.s.env.mock_all_auths();
        let right = w.s.vault.get_sleeves();
        for wrong in [SleeveType::Equity, SleeveType::UsdGovFunds, SleeveType::EurSovereign, SleeveType::Gold, SleeveType::Bitcoin, SleeveType::ForeignSovereign, SleeveType::CorporateCredit] {
            if wrong == k.held() { continue; }
            let mut sleeves = right.clone();
            let mut s = sleeves.get(1).unwrap();
            s.sleeve_type = wrong;
            sleeves.set(1, s);
            assert!(w.s.vault.try_set_sleeves(&sleeves).is_err(), "{k:?} held as {wrong:?} must be refused");
        }
        w.s.vault.set_sleeves(&right); // its own kind is fine
    }

    macro_rules! per_kind {
        ($($name:ident => $body:ident),* $(,)?) => {$(
            mod $name {
                use super::*;
                #[test] fn gold() { $body(Kind::Gold) }
                #[test] fn bitcoin() { $body(Kind::Bitcoin) }
                #[test] fn cetes() { $body(Kind::Cetes) }
            }
        )*};
    }
    per_kind! {
        keeper_buys => a_keeper_buys_the_asset_through_real_soroswap,
        exits => a_depositor_leaves_in_dollars_and_in_kind,
        no_borrowing_power => the_risk_sheet_gives_the_kind_no_borrowing_power,
        registry_kind => a_holding_must_carry_its_registry_kind,
    }

    // -------------------------------------------------------------------------------------------- 4. the price gap
    /// Source A moves `bps` above source B (B stays at the asset's price), as its feeder would push it.
    fn gap(w: &W, k: Kind, bps: i128) {
        let env = &w.s.env;
        env.mock_all_auths();
        let now = env.ledger().timestamp();
        w.s.oracle.update_price(&Symbol::new(env, k.feeds()[0]), &(k.price() * (10_000 + bps) / 10_000), &200_000, &now);
    }

    fn a_300_bps_limit_prices_a_2_5_percent_gap_and_stops_at_3_5(k: Kind) {
        let w = world(&[k], DEVIATION_300);
        let price_now = |w: &W| w.s.oracle.asset_price(&w.addr(k));
        assert!(price_now(&w).is_some());

        gap(&w, k, 250);
        assert!(price_now(&w).is_some(), "{k:?}: 2.5 % apart still prices the asset");
        buy(&w, k, 1_000).unwrap(); // and a rebalance into it goes through
        let (cash, units) = (w.cash(), w.held(k));
        assert!(units > 0);

        gap(&w, k, 350);
        assert!(price_now(&w).is_none(), "{k:?}: 3.5 % apart leaves it unpriced");
        let p = proposal(&w, &[(k, 1_000)], 0);
        assert!(send(&w, &p).is_err(), "{k:?}: no price, no rebalance into it");
        assert_eq!((w.cash(), w.held(k)), (cash, units), "nothing moved");
        assert_eq!(w.s.usdc.balance(&w.s.vault_id), cash);
    }

    /// The same 2.5 % gap under today's 2 % limit: why the owner moved it to 3 %.
    fn a_200_bps_limit_would_have_stopped_the_2_5_percent_gap(k: Kind) {
        let w = world(&[k], 200);
        gap(&w, k, 250);
        assert!(w.s.oracle.asset_price(&w.addr(k)).is_none(), "{k:?}");
        assert!(send(&w, &proposal(&w, &[(k, 1_000)], 0)).is_err());
        assert_eq!((w.cash(), w.held(k)), (10_000 * ONE, 0));
    }

    #[test] fn gold_price_gap() { a_300_bps_limit_prices_a_2_5_percent_gap_and_stops_at_3_5(Kind::Gold) }
    #[test] fn bitcoin_price_gap() { a_300_bps_limit_prices_a_2_5_percent_gap_and_stops_at_3_5(Kind::Bitcoin) }
    #[test] fn gold_would_have_paused_at_200() { a_200_bps_limit_would_have_stopped_the_2_5_percent_gap(Kind::Gold) }
    #[test] fn bitcoin_would_have_paused_at_200() { a_200_bps_limit_would_have_stopped_the_2_5_percent_gap(Kind::Bitcoin) }

    // -------------------------------------------------------------------------------------------- 5. several markets in one transaction
    fn three_markets() -> (W, VP) {
        let w = world(&[Kind::Gold, Kind::Bitcoin, Kind::Cetes], DEVIATION_300);
        let p = proposal(&w, &[(Kind::Gold, 1_000), (Kind::Bitcoin, 1_000), (Kind::Cetes, 1_000)], 0);
        (w, p)
    }

    fn assert_bought_all_three(w: &W) {
        for k in [Kind::Gold, Kind::Bitcoin, Kind::Cetes] {
            assert!(w.held(k) > 0, "{k:?}");
            assert_eq!(w.token(k).balance(&w.s.vault_id), w.held(k), "{k:?}: the books match the tokens");
        }
        assert_eq!(w.cash(), 7_000 * ONE);
        assert_eq!(w.s.usdc.balance(&w.s.vault_id), 7_000 * ONE);
        let total = w.s.vault.total_assets();
        assert!(total < 10_000 * ONE && total > 10_000 * ONE - 15 * ONE, "three trades cost about 0.3 % each: {total}");
    }

    /// One proposal, three real markets (gold, bitcoin, CETES): its real cost must fit a mainnet transaction.
    /// (Under the test environment's DEFAULT budget even ONE swap dies in the SDK's auth snapshot for `env.auths()`,
    /// host auth.rs `get_authenticated_authorizations`, as w1 notes; measured here: a single gold trade fails the same
    /// way. So the cap is lifted for the harness and the mainnet limits are asserted explicitly.)
    #[test]
    fn the_three_market_rebalance_fits_a_mainnet_transaction() {
        let (w, p) = three_markets();
        send(&w, &p).unwrap();
        let used = w.s.env.cost_estimate().resources();
        std::eprintln!("step20 multi-market rebalance (measured, unlimited harness): {} instructions, {} bytes", used.instructions, used.mem_bytes);
        assert!(used.instructions < 100_000_000, "needs {} instructions (mainnet tx limit 100M)", used.instructions);
        assert!(used.mem_bytes < 40 * 1024 * 1024, "needs {} bytes (mainnet tx limit 40 MB)", used.mem_bytes);
        assert!(w.s.env.auths().iter().all(|(a, _)| *a == w.keeper), "only the keeper signs");
        assert_bought_all_three(&w);
    }
}

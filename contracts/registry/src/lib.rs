#![no_std]

use soroban_sdk::{
    contract, contracterror, contractevent, contractimpl, contracttype, panic_with_error, Address,
    Env, String, Symbol, Vec,
};

/// An asset was added to (or updated in) the closed universe.
/// Topics: [ASSET_ADDED, asset_id]. Data: contract address.
#[contractevent(topics = ["ASSET_ADDED"], data_format = "single-value")]
pub struct AssetAdded {
    #[topic]
    pub asset_id: Symbol,
    pub contract_address: Address,
}

/// Who can freeze an asset was recorded (step 20).
/// Topics: [ISSUER_POWERS_SET, asset_id]. Data: the record.
#[contractevent(topics = ["ISSUER_POWERS_SET"], data_format = "single-value")]
pub struct IssuerPowersSet {
    #[topic]
    pub asset_id: Symbol,
    pub powers: IssuerPowers,
}

/// An asset was deactivated.
/// Topics: [ASSET_DEACTIVATED, asset_id]. Data: contract address.
#[contractevent(topics = ["ASSET_DEACTIVATED"], data_format = "single-value")]
pub struct AssetDeactivated {
    #[topic]
    pub asset_id: Symbol,
    pub contract_address: Address,
}

#[contracterror]
#[derive(Copy, Clone, Debug, Eq, PartialEq, PartialOrd, Ord)]
#[repr(u32)]
pub enum RegistryError {
    AlreadyInitialized = 1,
    NotInitialized = 2,
    AssetNotFound = 3,
    AddressAlreadyRegistered = 4,
    InvalidLiquidityTier = 5,
    EmptyOracleSources = 6,
    /// Every asset must name its issuer (used for issuer concentration caps).
    EmptyIssuer = 7,
    /// Step 20: a record of issuer powers must say where it was checked.
    EmptySource = 8,
    /// Step 20: the source is a short reference (at most MAX_SOURCE_LEN bytes), not a document.
    SourceTooLong = 9,
}

/// Step 20: the longest source reference stored with an issuer-powers record.
pub const MAX_SOURCE_LEN: u32 = 200;

#[contracttype]
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
#[repr(u32)]
pub enum SleeveType {
    Cash = 0,
    UsdGovFund = 1,
    EurSovereign = 2,
    YieldUsd = 3,
    Lending = 4,
    Equity = 5,
    Xlm = 6,
    // Step 20 (second stack). Appended only: 0-6 never change, because every
    // contract and service reads the kind as this number.
    Gold = 7,
    Bitcoin = 8,
    /// Government bonds of a country other than the US or the euro area, in its own currency (CETES, TESOURO).
    ForeignSovereign = 9,
    /// Top-rated corporate loans or credit funds. Registered now so a later asset doesn't need a new registry.
    CorporateCredit = 10,
}

/// Step 20: what an asset's issuer can do to people who hold it, as the registry admin checked it.
/// Kept apart from `AssetEntry`, whose exact fields other contracts decode.
#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct IssuerPowers {
    /// Stop one holder from moving the token (freeze, block, blacklist).
    pub can_freeze: bool,
    /// Take tokens from a holder (clawback, forced transfer, burn from a holder).
    pub can_claw_back: bool,
    /// Stop every transfer at once.
    pub can_pause: bool,
    /// Replace the token contract's code.
    pub can_upgrade: bool,
    /// Where this was checked: a page or the token's code, with the date.
    pub source: String,
    /// Ledger time when it was recorded (set by the registry).
    pub checked_at: u64,
}

#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct AssetEntry {
    pub contract_address: Address,
    pub asset_id: Symbol,
    /// Legal issuer, e.g. CIRCLE for both USDC and EURC (audit P2).
    pub issuer: Symbol,
    pub sleeve_type: SleeveType,
    pub liquidity_tier: u32, // 0=instant, 1=24h, 2=1week, 3=illiquid
    pub permissionless: bool,
    pub oracle_sources: Vec<Symbol>,
    pub eligible_jurisdictions: Vec<Symbol>, // empty = all
    pub blocked_jurisdictions: Vec<Symbol>,
    pub investor_classes_required: Vec<Symbol>, // empty = all
    pub is_active: bool,
    pub added_at: u64,
}

#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub enum DataKey {
    Admin,
    Asset(Symbol),
    AssetByAddress(Address),
    AssetList,
    /// Step 20: who can freeze what, per asset id.
    IssuerPowers(Symbol),
}

pub trait AssetRegistryTrait {
    /// Add an approved asset to the closed universe (admin only)
    fn add_asset(env: Env, entry: AssetEntry);

    /// Deactivate an asset, disabling fresh allocations (admin only)
    fn deactivate_asset(env: Env, asset_id: Symbol);

    /// Query an asset entry by its symbolic identifier
    fn get_asset(env: Env, asset_id: Symbol) -> Option<AssetEntry>;

    /// Query an asset entry by its Soroban contract address
    fn get_asset_by_address(env: Env, contract_address: Address) -> Option<AssetEntry>;

    /// Check if a contract address is currently an active registered asset
    fn is_registered(env: Env, contract_address: Address) -> bool;

    /// Return all registered asset entries
    fn list_assets(env: Env) -> Vec<AssetEntry>;

    /// Return the current registry admin address
    fn get_admin(env: Env) -> Address;
}

/// A1 (storage rent): every call in a transaction renews the instance for
/// 30 days (reads in simulations persist nothing; the keeper's extend job
/// covers idle periods).
fn bump(env: &Env) {
    env.storage().instance().extend_ttl(29 * 17_280, 30 * 17_280);
}

#[contract]
pub struct AssetRegistry;

#[contractimpl]
impl AssetRegistry {
    /// Runs atomically as part of deployment, so no one can claim an
    /// uninitialized registry (audit M3). There is no `initialize` entrypoint.
    pub fn __constructor(env: Env, admin: Address) {
        bump(&env);
        env.storage().instance().set(&DataKey::Admin, &admin);
    }
}

#[contractimpl]
impl AssetRegistryTrait for AssetRegistry {

    fn add_asset(env: Env, entry: AssetEntry) {
        bump(&env);
        let admin: Address = match env.storage().instance().get(&DataKey::Admin) {
            Some(admin) => admin,
            None => panic_with_error!(&env, RegistryError::NotInitialized),
        };
        admin.require_auth();

        // Input validation
        if entry.liquidity_tier > 3 {
            panic_with_error!(&env, RegistryError::InvalidLiquidityTier);
        }
        if entry.oracle_sources.is_empty() {
            panic_with_error!(&env, RegistryError::EmptyOracleSources);
        }
        if entry.issuer == Symbol::new(&env, "") {
            panic_with_error!(&env, RegistryError::EmptyIssuer);
        }

        // Validate contract address uniqueness:
        // A contract address cannot be registered to a different asset ID.
        if let Some(existing_symbol) = env
            .storage()
            .instance()
            .get::<_, Symbol>(&DataKey::AssetByAddress(entry.contract_address.clone()))
        {
            if existing_symbol != entry.asset_id {
                panic_with_error!(&env, RegistryError::AddressAlreadyRegistered);
            }
        }

        let mut asset_list: Vec<Symbol> = env
            .storage()
            .instance()
            .get(&DataKey::AssetList)
            .unwrap_or_else(|| Vec::new(&env));

        // If replacing an existing entry with a different address, clean old address mapping
        if let Some(old_entry) = env
            .storage()
            .instance()
            .get::<_, AssetEntry>(&DataKey::Asset(entry.asset_id.clone()))
        {
            if old_entry.contract_address != entry.contract_address {
                env.storage()
                    .instance()
                    .remove(&DataKey::AssetByAddress(old_entry.contract_address));
            }
        } else {
            // New asset ID: append to asset list
            asset_list.push_back(entry.asset_id.clone());
            env.storage().instance().set(&DataKey::AssetList, &asset_list);
        }

        env.storage()
            .instance()
            .set(&DataKey::Asset(entry.asset_id.clone()), &entry);
        env.storage().instance().set(
            &DataKey::AssetByAddress(entry.contract_address.clone()),
            &entry.asset_id,
        );

        AssetAdded {
            asset_id: entry.asset_id.clone(),
            contract_address: entry.contract_address.clone(),
        }
        .publish(&env);
    }

    fn deactivate_asset(env: Env, asset_id: Symbol) {
        bump(&env);
        let admin: Address = match env.storage().instance().get(&DataKey::Admin) {
            Some(admin) => admin,
            None => panic_with_error!(&env, RegistryError::NotInitialized),
        };
        admin.require_auth();

        let mut entry: AssetEntry = match env
            .storage()
            .instance()
            .get(&DataKey::Asset(asset_id.clone()))
        {
            Some(entry) => entry,
            None => panic_with_error!(&env, RegistryError::AssetNotFound),
        };

        entry.is_active = false;
        env.storage()
            .instance()
            .set(&DataKey::Asset(asset_id.clone()), &entry);

        AssetDeactivated {
            asset_id: asset_id.clone(),
            contract_address: entry.contract_address.clone(),
        }
        .publish(&env);
    }

    fn get_asset(env: Env, asset_id: Symbol) -> Option<AssetEntry> {
        bump(&env);
        env.storage().instance().get(&DataKey::Asset(asset_id))
    }

    fn get_asset_by_address(env: Env, contract_address: Address) -> Option<AssetEntry> {
        bump(&env);
        let asset_id: Symbol = env
            .storage()
            .instance()
            .get(&DataKey::AssetByAddress(contract_address))?;
        env.storage().instance().get(&DataKey::Asset(asset_id))
    }

    fn is_registered(env: Env, contract_address: Address) -> bool {
        bump(&env);
        match Self::get_asset_by_address(env, contract_address) {
            Some(entry) => entry.is_active,
            None => false,
        }
    }

    fn list_assets(env: Env) -> Vec<AssetEntry> {
        bump(&env);
        let symbols: Vec<Symbol> = env
            .storage()
            .instance()
            .get(&DataKey::AssetList)
            .unwrap_or_else(|| Vec::new(&env));

        let mut result = Vec::new(&env);
        for sym in symbols.iter() {
            if let Some(entry) = env.storage().instance().get(&DataKey::Asset(sym)) {
                result.push_back(entry);
            }
        }
        result
    }

    fn get_admin(env: Env) -> Address {
        bump(&env);
        match env.storage().instance().get(&DataKey::Admin) {
            Some(admin) => admin,
            None => panic_with_error!(&env, RegistryError::NotInitialized),
        }
    }
}

/// Step 20: who can freeze what. A separate store, so `AssetEntry` keeps the exact fields other contracts decode.
#[contractimpl]
impl AssetRegistry {
    /// Record what the issuer of a registered asset can do to holders (admin only). Replaces any earlier record.
    pub fn set_issuer_powers(
        env: Env,
        asset_id: Symbol,
        can_freeze: bool,
        can_claw_back: bool,
        can_pause: bool,
        can_upgrade: bool,
        source: String,
    ) {
        bump(&env);
        let admin: Address = match env.storage().instance().get(&DataKey::Admin) {
            Some(admin) => admin,
            None => panic_with_error!(&env, RegistryError::NotInitialized),
        };
        admin.require_auth();
        if !env.storage().instance().has(&DataKey::Asset(asset_id.clone())) {
            panic_with_error!(&env, RegistryError::AssetNotFound);
        }
        if source.is_empty() {
            panic_with_error!(&env, RegistryError::EmptySource);
        }
        if source.len() > MAX_SOURCE_LEN {
            panic_with_error!(&env, RegistryError::SourceTooLong);
        }
        let powers = IssuerPowers {
            can_freeze,
            can_claw_back,
            can_pause,
            can_upgrade,
            source,
            checked_at: env.ledger().timestamp(),
        };
        env.storage().instance().set(&DataKey::IssuerPowers(asset_id.clone()), &powers);
        IssuerPowersSet { asset_id, powers }.publish(&env);
    }

    /// What the issuer of an asset can do to holders, or None if nobody has recorded it yet ("not checked",
    /// which is not the same as "no powers").
    pub fn get_issuer_powers(env: Env, asset_id: Symbol) -> Option<IssuerPowers> {
        bump(&env);
        env.storage().instance().get(&DataKey::IssuerPowers(asset_id))
    }
}

#[cfg(test)]
mod test;

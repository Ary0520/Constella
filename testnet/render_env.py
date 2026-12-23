"""Render the services' settings for testnet from testnet/state/config.json
and ~/.config/constella/testnet/keys.json into
~/.config/constella/testnet/services.env (chmod 600, outside the repo). The
same variables are pushed to Railway. Usage: render_env.py [CORS_ORIGIN]"""
import json
import os
import sys
from pathlib import Path

from stellar_sdk import Keypair

ROOT = Path(__file__).resolve().parent.parent
c = json.loads((ROOT / "testnet/state/config.json").read_text())
k = json.loads(Path(os.path.expanduser("~/.config/constella/testnet/keys.json")).read_text())
pub = lambda n: Keypair.from_secret(k[n]).public_key
ct = c["contracts"]
USTRY_SAC = "CCUGMX7HX6CH6T4XNPALQ7HCVU37RLUNHAYNSAIALTPFHFQVIRIHALBC"
KNOWN_STUCK_EURO_BASKET = "CBVTIMFS6676XTM35LBJ4VF2L5HOEHRS7MNMDT7OIS6PA4OFITQWT62H"
vaults = [v for v in (ct.get("vault_blend"), ct.get("vault_treasury"), ct.get("vault_eurc")) if v] or [ct["vault"]]
# Step 20 (21 Dec 2026): stack 2, once testnet/stack2_deploy.py has run. Its shared basket joins the list when created.
S2 = "s2_vault_factory" in ct
if ct.get("s2_vault_world"):
    vaults.append(ct["s2_vault_world"])
S2_ASSETS = {"TGOLD": (c.get("s2_assets", {}).get("TGOLD") or {}).get("sac"), "TBTC": (c.get("s2_assets", {}).get("TBTC") or {}).get("sac"),
             "CETES": "CC72F57YTPX76HAA64JQOEGHQAPSADQWSY5DWVBR66JINPFDLNCQYHIC", "TESOURO": "CCKA3OUWLZPX3YT335UNHIFMKSYA37M66VKGD5XZOX4BA4IKTYP4WBEE"}
S2_POOLS = {code: p["pair"] for code, p in c.get("s2_pools", {}).items()}
# The market helper's minimum stock of each new asset (about $18 each), for the watchdog.
S2_HELPER_MIN = {"TGOLD": "0.005", "TBTC": "0.0004", "CETES": "300", "TESOURO": "80"}


def s2_feeders():
    """The relayed stack-2 sources (testnet/stack2_deploy.py SOURCES): one loop each, its key in its own variable."""
    sys.path.insert(0, str(ROOT / "testnet"))
    from stack2_deploy import SOURCES  # noqa: E402
    out, secrets = [], {}
    for src in SOURCES:
        if src.how != "relay":
            continue
        var = f"S2_{src.feeder_key.upper()}_SECRET"
        out.append({"tag": f"feeder-{src.source_id.lower().replace('_', '-')}", "interval": 1800, "source": src.source_id,
                    "secret": var, "env": src.relay_env})
        secrets[var] = k[src.feeder_key]
    return out, secrets
# Default = the hosted browser apps. (3 Dec 2026: re-rendering without an argument reset CORS to
# localhost and cut the live app off from the services for ~25 minutes.) Pass a list to override.
origin = sys.argv[1] if len(sys.argv) > 1 else "https://constella-app-rho.vercel.app,https://constella-sandbox.vercel.app"
env = {
    "CONSTELLA_RPC_URL": c["network"]["rpc_url"], "CONSTELLA_NETWORK_PASSPHRASE": c["network"]["passphrase"],
    "CONSTELLA_NETWORK": "testnet",
    # relayer (+ testnet faucet)
    "RELAYER_SECRETS": f'{k["relayer1"]},{k["relayer2"]}', "SPONSOR_CONTRACT_ID": ct["fee_sponsor"],
    "SPONSOR_ALLOWED": ";".join(f"{v}:deposit,redeem,withdraw,redeem_frozen,redeem_in_kind,collect_in_kind" for v in vaults) + f';{ct["device_registry"]}:add_device'
                       + f';{ct["vault_factory"]}:create_vault_with_policy' + f';{ct["recovery_registry"]}:set_guardians'
                       + (f';{ct["borrow_pool"]}:submit' if "borrow_pool" in ct else ""),  # step 18: lock, borrow, repay, unlock
    # Step 3: users' own vaults (proven on chain by the trusted factory).
    "SPONSOR_VAULT_FUNCTIONS": "deposit,redeem,withdraw,redeem_frozen,redeem_in_kind,collect_in_kind",
    # Step 8: recovery calls on users' own accounts (proven by the account factory).
    "SPONSOR_ACCOUNT_FUNCTIONS": "propose_recovery,cancel_recovery",
    "RECOVERY_REGISTRY_ID": ct["recovery_registry"], "RECOVERY_STATE_FILE": "/data/recovery.json",
    # add_device pays its storage (~2.37 XLM); the vault setup deploys a contract
    # (measured 0.11-5.96 XLM on testnet 24 Nov 2026, the higher with restores).
    # create_vault_with_policy: 12 XLM (measured 8.67 XLM on 12 Dec 2026 after the shared entries were renewed; the
    # vault deploy writes and prepays its own storage). One-time per basket.
    # 22 Dec 2026: raised by hand on Railway for testnet's rent spike and set back to these values the same night (OPEN-ISSUES).
    # The watchdog's "relayer-cap:revert" check alarms if deposit/redeem stay above 0.30 XLM once the network's rent is normal.
    "RELAYER_FN_MAX_FEE": "deposit:3000000,redeem:3000000,add_device:30000000,create_vault_with_policy:120000000,set_guardians:30000000,finish:120000000,mint_and_forward:30000000,submit:15000000",
    # Step 11: complete Circle CCTP transfers into Stellar (forwarder whitelisted by deploy.py).
    "BRIDGE_ENABLED": "1", "BRIDGE_STATE_FILE": "/data/bridge.json",
    "ACCOUNT_FACTORY_ID": ct["account_factory"],
    "RELAYER_HOST": "127.0.0.1", "RELAYER_PORT": "8787", "RELAYER_TRUST_PROXY": "1", "RELAYER_CORS_ORIGIN": origin,
    "ASSETS_OFF": "EURC",  # step 19: the testnet euro market is drained; nothing new is built with euros until it works
    "ACCOUNTS_PER_IP_PER_DAY": "20", "FAUCET_PER_IP_PER_DAY": "20",  # testers often share one wifi
    "ACCOUNTS_PER_DAY": "200",
    "FAUCET_SECRET": k["faucet"],  # its own key: the market maker's stays off the public service (security review, 19 Dec 2026)
    "FAUCET_ASSET": c["assets"]["USDC"], "FAUCET_AMOUNT": "1000000000",
    # keeper
    "KEEPER_SECRET": k["keeper"], "KEEPER_VAULTS": ",".join(vaults), "KEEPER_FACTORIES": ",".join([ct["vault_factory"]] + [v for k, v in sorted(ct.items()) if k.startswith("vault_factory_v")] + ([ct["s2_vault_factory"]] if S2 else [])),
    "KEEPER_INTERVAL_SECONDS": "120",
    "KEEPER_STATE_FILE": "/data/keeper_state.json",
    # Shared passkey entries no vault references (they fell to 3.7 days on 4 Dec 2026): renewed with the baskets.
    "KEEPER_SHARED_CONTRACTS": ",".join(ct[x] for x in ("verifier", "account_factory", "recovery_registry", "device_registry", "fee_sponsor",
                                                       "collateral_oracle", "vault_factory", "vault_factory_v1", "vault_factory_v2", "vault_factory_v3", "borrow_pool") if x in ct),
    # The current passkey-account code, and the first version (Nov 2026): accounts made with it still run it and have no
    # upgrade path, so letting it expire locks their owners out (live 19 Dec 2026).
    "KEEPER_SHARED_WASM": ",".join([c["wasm_hashes"]["smart_account"], "d9686947e3296382199f0259608cf090b601e61f22b4e61aa95833ac2753c9ec"]),
    # ECB feeder (2nd independent EURC source)
    "CONSTELLA_ORACLE_ID": ct["oracle"], "FEEDER_SOURCE_ID": "EURC_ECB", "FEEDER_SECRET": k["feeder1"], "FEEDER_INTERVAL": "21600",
    # Step 17: launch list (export needs this token; the list lives on the /data volume)
    **({"WAITLIST_ADMIN_TOKEN": k["waitlist_admin_token"], "WAITLIST_FILE": "/data/waitlist.jsonl"} if "waitlist_admin_token" in k else {}),
    # Step 16: USTRY's two price sources, each with its own key (testnet/ustry_setup.py creates them)
    **({"USTRY_FEEDER_SECRET": k["feeder_ustry_ef"], "USTRY_SOURCE_ID": "ETHERFUSE_USTRY",
        "USTRY_RS_FEEDER_SECRET": k["feeder_ustry_rs"], "USTRY_RS_SOURCE_ID": "REDSTONE_USTRY",
        "USTRY_FEEDER_INTERVAL": "1800"} if "feeder_ustry_ef" in k else {}),
    # Step 19: stands in for other traders on our own test market; its own key, only a little test money. Testnet only.
    "TEST_MARKET_SECRET": k["test_market"], "TEST_MARKET_PAIR": c["ustry"]["soroswap_pair"], "TEST_MARKET_ASSET": USTRY_SAC,
    "TEST_MARKET_ORACLE": ct["oracle"],
    # step 20: every market the helper looks after (asset:pair; the oracle defaults to TEST_MARKET_ORACLE)
    "TEST_MARKET_MARKETS": ";".join([f'{USTRY_SAC}:{c["ustry"]["soroswap_pair"]}'] + [f"{S2_ASSETS[code]}:{pair}" for code, pair in S2_POOLS.items()]), "TEST_MARKET_ROUTER": "CCJUD55AG6W5HAI5LRVNKAE5WDP5XGZBUDS5WNTIVDU7O264UZZE7BRD",
    "KEEPER_ACCOUNT_FACTORY": ct["account_factory"], "KEEPER_USDC": c["assets"]["USDC"],  # renew every passkey account
    # 22 Dec 2026 (rent safety): what a $1 deposit into each dollar basket reads is found by simulating one from the faucet (it
    # holds test USDC; nothing is signed), and kept alive. Rent budget: on 22 Dec testnet's rent was ~340x normal while its storage
    # was over target (keeping the basket code alive alone cost ~2,900 XLM a day) until SDF raised the target to 9 GB; the budget
    # stays at 4,000 for the next spike. The mainnet default is 500.
    "KEEPER_PROBE_ACCOUNT": pub("faucet"),
    "KEEPER_PROBE_VAULTS": ",".join(v for v in (ct["vault"], ct["vault_treasury"], ct.get("s2_vault_world")) if v),
    "KEEPER_RENT_BUDGET_XLM_PER_DAY": "4000", "KEEPER_RENT_RESERVE_XLM": "500",
    # watchdog (log-only until the alert email is set up - see reminder)
    "WATCHDOG_NETWORK": "testnet", "WATCHDOG_SOURCE": pub("admin"), "WATCHDOG_VAULTS": ",".join(vaults),
    # Every basket the factories created; alarm at 15 days (keeper renews at 20).
    "WATCHDOG_FACTORIES": ",".join([v for k, v in sorted(ct.items()) if k == "vault_factory" or k.startswith("vault_factory_v")] + ([ct["s2_vault_factory"]] if S2 else [])),
    "WATCHDOG_TTL_MIN_DAYS": "30",  # alarm before the contracts' 29-day self-extension charges users
    "WATCHDOG_ACCOUNTS": ",".join(f"{n}:{pub(n)}:50" for n in ("relayer1", "relayer2", "keeper", "feeder1", "faucet")),
    "RELAYER_HEALTH_URL": "http://127.0.0.1:8787/health", "WATCHDOG_INTERVAL_SECONDS": "300",
    "WATCHDOG_URLS": "website=https://constella-app-rho.vercel.app/,app=https://constella-app-rho.vercel.app/app",
    # Step 19: our Treasury market, and the two euro baskets that wait for a working euro market (OPEN-ISSUES).
    "WATCHDOG_POOLS": ",".join([f'USTRY:{c["ustry"]["soroswap_pair"]}:{USTRY_SAC}'] + [f"{code}:{pair}:{S2_ASSETS[code]}" for code, pair in S2_POOLS.items()]), "WATCHDOG_USDC": c["assets"]["USDC"], "WATCHDOG_ORACLE": ct["oracle"],
    # 21 Dec 2026: a $1 first-time deposit into each shared basket, priced every round against the relayer's deposit cap.
    "WATCHDOG_DEPOSIT_FEES": f'Cash Reserve:{ct["vault"]},Euro basket:{ct["vault_eurc"]},Treasury Reserve:{ct["vault_treasury"]}'
                             + (f',World Reserve:{ct["s2_vault_world"]}' if ct.get("s2_vault_world") else ""),
    "WATCHDOG_DEPOSIT_FROM": pub("faucet"),
    "WATCHDOG_TOKENS": ",".join([f'faucet:{pub("faucet")}:{c["assets"]["USDC"]}:500,market helper USDC:{pub("test_market")}:{c["assets"]["USDC"]}:40,market helper Treasuries:{pub("test_market")}:{USTRY_SAC}:40']
                                + [f'market helper {code}:{pub("test_market")}:{S2_ASSETS[code]}:{S2_HELPER_MIN[code]}' for code in S2_POOLS]),
    "WATCHDOG_KNOWN_OFF_TARGET": ",".join([ct["vault_eurc"], KNOWN_STUCK_EURO_BASKET]),
    "WATCHDOG_STATE_FILE": "/data/watchdog_state.json", "WATCHDOG_STATUS_FILE": "/data/watchdog_status.json",
    # 22 Dec 2026 (rent safety): each network's storage against its target; code (current and waiting), shared contracts and the
    # dollar and world baskets' token contracts under 10 days of rent.
    "WATCHDOG_STATE_RPCS": "mainnet=https://mainnet.sorobanrpc.com",
    "WATCHDOG_RENT_FACTORIES": ",".join([ct["vault_factory"], ct["account_factory"]] + ([ct["s2_vault_factory"]] if S2 else [])),
    "WATCHDOG_RENT_TOKENS_OF": ",".join(v for v in (ct["vault"], ct["vault_treasury"], ct.get("s2_vault_world")) if v),
    # thesis API
    "REGISTRY_ID": ct["registry"], "ORACLE_ID": ct["oracle"], "READ_SOURCE": pub("admin"),
    "API_HOST": "127.0.0.1", "API_PORT": "8790", "API_CORS_ORIGIN": origin,
}
if S2:
    feeders, secrets = s2_feeders()
    env["EXTRA_FEEDERS"] = json.dumps(feeders, separators=(",", ":"))
    env.update(secrets)
    # Step 20 P2-C: a second thesis API on stack 2's registry, served at /api2. Stella's paid model stays in ONE engine:
    # LLM_STACK (default 1) is set on Railway, never here, so pushing this file never moves or doubles the model's spend.
    env["S2_REGISTRY_ID"] = ct["s2_registry"]
    # Step 20 P2-E: people may create their own stack-2 baskets. A six-holding basket cost 1.26 XLM to create (simulated
    # 21 Dec, signed for 60 ledgers as the app signs), under create_vault_with_policy's 12 XLM cap; the fee sponsor trusts
    # factory 2 and has it whitelisted (C6).
    env["SPONSOR_ALLOWED"] += f';{ct["s2_vault_factory"]}:create_vault_with_policy'
env["WATCHDOG_RENT_CONTRACTS"] = env["KEEPER_SHARED_CONTRACTS"]  # what every passkey transaction touches
out = Path(os.path.expanduser("~/.config/constella/testnet/services.env"))
out.write_text("".join(f"{a}={b}\n" for a, b in env.items()))
out.chmod(0o600)
print(f"wrote {out} ({len(env)} variables, CORS origin {origin})")

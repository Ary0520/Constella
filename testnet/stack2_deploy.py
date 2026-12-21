#!/usr/bin/env python3
"""Step 20, piece D1: deploy a SECOND contract stack on Stellar TESTNET, next to the live one. Resumable, one step at a time.

    python testnet/stack2_deploy.py                  PLAN: print every action and what it needs; send nothing (the default)
    python testnet/stack2_deploy.py --verify         PLAN plus read-only checks of every outside id (RPC simulations, Horizon reads)
    python testnet/stack2_deploy.py --send STEP      do the not-yet-done actions of ONE step (one step per run)

Steps, in order: code, keys, test_assets, registry, oracle, policy, factory, cetes_fix, markets.

What it reuses (the owner's decision of 21 Dec: stack 2 KEEPS today's price checker): the NAV oracle in
state contracts.oracle, the passkey account contracts, the keeper key, the Soroswap router, Circle's testnet USDC and
Etherfuse's sandbox USTRY, CETES and TESOURO. What it creates: registry 2, policy 2, factory 2 (bound to the EXISTING
oracle), the basket code (uploaded once), our own labelled test stand-ins TGOLD and TBTC with their markets, feeder keys,
and the oracle sleeves and sources for the new assets on the existing oracle.

Safety:
  * refuses any network but testnet (passphrase, RPC host, and the network recorded in the state file);
  * the plan never writes a file and never sends anything; sending needs --send with a step name;
  * every action is recorded under s2_* keys in the state file (addresses and flags only, no secrets) the moment it is done,
    so a stopped run resumes where it stopped; an action that is already on chain is recognised and marked done, never repeated
    (a repeated oracle source registration would queue a 48 hour change);
  * secrets live only in ~/.config/constella/testnet/keys.json (mode 600). Nothing here prints one; every line printed from a
    subprocess or an error goes through scrub().
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from decimal import ROUND_DOWN, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "localnet"))
from deploy import A, I128, ONE, STR, SYM, U32, Net, struct  # noqa: E402
from stellar_sdk import Asset, Keypair, Network, scval  # noqa: E402

TESTNET = Network.TESTNET_NETWORK_PASSPHRASE
DEFAULT_RPC = "https://soroban-testnet.stellar.org"
FRIENDBOT = "https://friendbot.stellar.org"
HORIZON = "https://horizon-testnet.stellar.org"
STATE_FILE = ROOT / "testnet/state/config.json"
KEYS_FILE = Path(os.path.expanduser("~/.config/constella/testnet/keys.json"))
WASM_DIR = ROOT / "contracts/target/wasm32v1-none/release"

# ---- outside ids (read live on 21 Dec 2026; --verify re-reads them) ---------------------------------------------------------
USDC_SAC = "CBIELTK6YBZJU5UP2WWQEUCYKLPU6AUNZ2BQ4WWFEIE3USCIHMXQDAMA"          # Circle testnet USDC
USDC_ISSUER = "GBBD47IF6LWK7P7MDEVSCWR7DPUWV3NY3DTQEVFL4NAT4AQH3ZLLFLA5"
ETHERFUSE_ISSUER = "GC3CW7EDYRTWQ635VDIGY6S4ZUF5L6TQ7AA4MWS7LEQDBLUSZXV7UPS4"  # sand.etherfuse.com
CETES_SAC = "CC72F57YTPX76HAA64JQOEGHQAPSADQWSY5DWVBR66JINPFDLNCQYHIC"
TESOURO_SAC = "CCKA3OUWLZPX3YT335UNHIFMKSYA37M66VKGD5XZOX4BA4IKTYP4WBEE"
USTRY_SAC = "CCUGMX7HX6CH6T4XNPALQ7HCVU37RLUNHAYNSAIALTPFHFQVIRIHALBC"
ROUTER = "CCJUD55AG6W5HAI5LRVNKAE5WDP5XGZBUDS5WNTIVDU7O264UZZE7BRD"            # Soroswap testnet router
SOROSWAP_FACTORY = "CDP3HMUH6SMS3S7NPGNDJLULCOXXEPSHY4JKUKMBNQMATHDHWXRRJTBY"
REDSTONE_TESTNET = "CBIHT4HVRIT5OMVLSXZ44J2ZAXYBDDGOSCN3LTN2DOC6SWHDS5IP6BK3"  # adapter; feeds BTC, CETES, USDC exist (21 Dec)
REFLECTOR_CEX = "CCYOZJCOPG34LLQQ7N24YXBM7LL62R7ONMZ3G6WZAAYPB5OYKOMJRN63"     # BTC and USDC keys exist
REFLECTOR_FX = "CCSSOHTBL3LEWUCBBEB5NJFC2OKFRC74OWEIJIZLRJBGAAU4VMU5NV4W"      # XAU, MXN, BRL keys; NO USDC key (see GOLD below)

STEPS = ["code", "keys", "test_assets", "registry", "oracle", "policy", "factory", "cetes_fix", "markets"]
REQUIRES = {
    "code": [], "keys": [], "test_assets": ["keys"], "registry": ["code", "test_assets"],
    "oracle": ["keys", "test_assets"], "policy": ["code"], "factory": ["code", "registry", "policy"],
    "cetes_fix": ["keys"], "markets": ["test_assets", "cetes_fix"],   # an action with no oracle price yet is skipped, not fatal
}
WASMS = {"registry": "constella_registry.wasm", "policy": "constella_policy.wasm",
         "vault_strategy": "constella_vault_strategy.wasm", "vault_factory": "constella_vault_factory.wasm"}
# The basket code is a version of the contract named in contracts/vault-strategy; the registry must carry step 20's issuer powers.
WASM_MUST_EXPORT = {"registry": [b"set_issuer_powers"]}


class Refuse(SystemExit):
    """A safety refusal: nothing was sent."""
    def __init__(self, msg: str):
        super().__init__(f"REFUSED: {msg}")


class Skip(Exception):
    """One action cannot run yet for a reason that does not block the others (no price yet, a feeder kind not built)."""


# ---- the data: assets, sources, powers ------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Powers:
    can_freeze: bool
    can_claw_back: bool
    can_pause: bool
    can_upgrade: bool
    source: str   # at most 200 bytes (registry MAX_SOURCE_LEN)


@dataclass(frozen=True)
class AssetSpec:
    code: str
    kind: int                  # registry SleeveType number: 0 cash, 1 US gov fund, 7 gold, 8 bitcoin, 9 foreign sovereign
    issuer_symbol: str
    tier: int                  # 0 instant, 1 within 24 h, 2 a week, 3 illiquid
    sac: str | None            # None: ours, deployed in step test_assets
    blocked: tuple = ()
    sleeve: str | None = None  # oracle sleeve; None: priced elsewhere (USDC is the oracle's base) or already configured (USTRY: TBILL)
    gap_bps: int | None = None
    powers: Powers | None = None   # None: derived from OUR issuer's flags, read from Horizon at send time


@dataclass(frozen=True)
class SourceSpec:
    source_id: str
    asset: str
    how: str                   # "redstone" (read directly), "reflector" (read directly) or "relay" (pushed by a feeder key we run)
    staleness: int
    feeder_key: str | None = None
    redstone_feed: str | None = None
    reflector_asset: str | None = None
    relay_env: dict = field(default_factory=dict)   # FEEDER_KIND, REDSTONE_FEED ... for services/feeder
    blocked_by: str | None = None                   # why the first price cannot be pushed yet


EF_POWERS = Powers(True, True, False, False,
                   "Horizon testnet GC3CW7 flags: auth_revocable + clawback_enabled, read 21 Dec 2026; a Stellar asset contract cannot be upgraded")
USDC_POWERS = Powers(True, False, False, False,
                     "Horizon testnet GBBD47 flags: auth_revocable, no clawback, read 21 Dec 2026; a Stellar asset contract cannot be upgraded")

ASSETS = {a.code: a for a in [
    AssetSpec("USDC", 0, "CIRCLE", 0, USDC_SAC, powers=USDC_POWERS),
    AssetSpec("USTRY", 1, "ETHERFUSE", 1, USTRY_SAC, blocked=("US",), powers=EF_POWERS),   # its sleeve TBILL and sources already exist
    AssetSpec("CETES", 9, "ETHERFUSE", 1, CETES_SAC, ("US",), "CETES", 100, EF_POWERS),
    AssetSpec("TESOURO", 9, "ETHERFUSE", 1, TESOURO_SAC, ("US",), "TESOURO", 100, EF_POWERS),
    # Separate issuer names (21 Dec, Claude): they stand in for different real issuers (Matrixdock gold, Solv bitcoin), so the 30%
    # per-issuer cap must treat them as two issuers, as it would on mainnet. Both are issued by our test_assets_issuer key.
    AssetSpec("TGOLD", 7, "CONSTELLA_TEST_GOLD", 1, None, (), "TGOLD", 300),
    AssetSpec("TBTC", 8, "CONSTELLA_TEST_BTC", 1, None, (), "TBTC", 300),
]}
NEW_PRICED = ["TGOLD", "TBTC", "CETES", "TESOURO"]          # one oracle sleeve each, in this order
REGISTRY_ORDER = ["USDC", "USTRY", "CETES", "TESOURO", "TGOLD", "TBTC"]
USDC_BASE_SOURCES = ["USDC_BASE"]                           # the name stack 1's registry gives USDC (the oracle's base needs no source)
USTRY_SOURCES = ["ETHERFUSE_USTRY", "REDSTONE_USTRY"]       # already on the oracle, with their feeders

# The feeder key names are FINAL once an asset has two valid prices: changing a source's feeder later waits 48 hours.
SOURCES = [
    # Bitcoin: both read directly from testnet. No feeder key.
    SourceSpec("TBTC_REDSTONE", "TBTC", "redstone", 3 * 3600, redstone_feed="BTC"),
    SourceSpec("TBTC_REFLECTOR", "TBTC", "reflector", 3600, reflector_asset="BTC"),
    # Gold. The plan said "Reflector XAU read directly". It cannot be: the oracle cross-rates a Reflector feed through the FEED'S OWN
    # USDC key (or needs the feed's base to be our USDC), and Reflector testnet FX has neither (base is USD, no USDC key; read 21 Dec).
    # So both gold sources are relayed. The RedStone mainnet XAUm relay exists in services/feeder; a Reflector FX relay does not yet.
    SourceSpec("TGOLD_REDSTONE", "TGOLD", "relay", 26 * 3600, "feeder_tgold_rs",
               relay_env={"FEEDER_KIND": "redstone_mainnet", "REDSTONE_FEED": "XAUm_FUNDAMENTAL/USD", "FEEDER_PROFILE": "GOLD"}),
    # Reflector FX freezes at weekends (research 21 Dec), so 74 hours: Friday's price stays valid until Monday. The relay
    # (services/feeder kind reflector_fx) was written 21 Dec and read 3,656.12 live; RedStone XAUm read 3,667.57 (0.31% apart).
    SourceSpec("TGOLD_REFLECTOR", "TGOLD", "relay", 74 * 3600, "feeder_tgold_rf",
               relay_env={"FEEDER_KIND": "reflector_fx", "REFLECTOR_ASSET": "XAU", "FEEDER_PROFILE": "GOLD"}),
    # CETES: RedStone testnet directly, plus Etherfuse's production dollar value relayed. (Both are production values; never pair
    # a sandbox value with RedStone: the 3.6% gap would pause the asset.)
    SourceSpec("CETES_REDSTONE", "CETES", "redstone", 26 * 3600, redstone_feed="CETES"),
    SourceSpec("CETES_ETHERFUSE", "CETES", "relay", 3 * 3600, "feeder_cetes_ef",
               relay_env={"FEEDER_KIND": "etherfuse_cost", "ETHERFUSE_SYMBOL": "CETES"}),
    # TESOURO: testnet RedStone has no feed, so RedStone's mainnet value is relayed, plus Etherfuse's value relayed.
    SourceSpec("TESOURO_REDSTONE", "TESOURO", "relay", 26 * 3600, "feeder_tesouro_rs",
               relay_env={"FEEDER_KIND": "redstone_mainnet", "REDSTONE_FEED": "TESOURO"}),
    SourceSpec("TESOURO_ETHERFUSE", "TESOURO", "relay", 3 * 3600, "feeder_tesouro_ef",
               relay_env={"FEEDER_KIND": "etherfuse_cost", "ETHERFUSE_SYMBOL": "TESOURO"}),
]
SUPPORTED_FEEDER_KINDS = {"ecb_eurc", "etherfuse", "etherfuse_cost", "redstone_mainnet", "reflector_fx"}   # services/feeder, 21 Dec
FEEDER_KEYS = ["test_assets_issuer"] + [s.feeder_key for s in SOURCES if s.feeder_key]

# Markets: our test stand-ins are minted; the bonds are bought on the order book (or come out of the CETES fix swap).
POOLS = ["TGOLD", "TBTC", "TESOURO", "CETES"]
# 21 Dec: $150 a side absorbs about $1 per trade within 100 bps; $1,250 lets the keeper fill in its $2+ steps. Test USDC is
# bought with friendbot XLM first (testnet/buy_test_usdc.py).
DEFAULT_POOL_USD = Decimal("1250")
REF_PRICE = {"TGOLD": Decimal("3650"), "TBTC": Decimal("45700"), "CETES": Decimal("0.0596"), "TESOURO": Decimal("0.2276")}  # 21 Dec, estimates only
ORDER_BOOK_ASK = {"CETES": Decimal("0.0599977"), "TESOURO": Decimal("0.1969551")}   # one offer each, read 21 Dec; --verify re-reads
BUY_CAP_ABOVE_ORACLE = Decimal("1.02")     # never pay more than 2% over the oracle value on the order book
SOROSWAP_FEE = Decimal("0.003")
FAIR_TOLERANCE = Decimal("0.01")           # an existing pair within 1% of the oracle price counts as fair
HEADROOM = Decimal("1.02")                 # the lp account must hold the total plus 2%


# ---- pure helpers ---------------------------------------------------------------------------------------------------------
SECRET_RE = re.compile(r"\bS[A-Z2-7]{55}\b")


def stellar_secret(v) -> bool:
    """True only for a valid Stellar secret seed. keys.json also holds other tokens (21 Dec 2026: parsing one as a seed put its
    value in an error message), so nothing else is parsed, and a value is never part of an error."""
    from stellar_sdk import StrKey
    return isinstance(v, str) and v.startswith("S") and StrKey.is_valid_ed25519_secret_seed(v)


def scrub(text: object) -> str:
    """Remove anything shaped like a Stellar secret key from text before it is printed."""
    return SECRET_RE.sub("[secret removed]", str(text))


def require_testnet(passphrase: str, rpc_url: str, state: dict | None = None, network: str = "testnet") -> None:
    if network != "testnet":
        raise Refuse(f"network {network!r}: this script deploys to testnet only")
    if passphrase != TESTNET:
        raise Refuse(f"passphrase {passphrase!r} is not Stellar testnet's")
    host = urllib.parse.urlparse(rpc_url).hostname or ""
    if "testnet" not in host:
        raise Refuse(f"RPC host {host!r} is not a testnet host")
    rec = ((state or {}).get("network") or {}).get("passphrase")
    if rec is not None and rec != TESTNET:
        raise Refuse(f"the state file records network {rec!r}, not testnet")


def units(x: Decimal) -> int:
    return int((Decimal(x) * ONE).to_integral_value(rounding=ROUND_DOWN))


def fmt(x: Decimal, places: int = 2) -> str:
    return f"{Decimal(x):,.{places}f}"


def powers_from_flags(flags: dict, source: str) -> Powers:
    """What OUR issuer can do, derived from its Horizon flags: auth_revocable lets it freeze a holder, clawback lets it take
    tokens back. A Stellar asset contract has no pause and cannot be upgraded."""
    return Powers(bool(flags.get("auth_revocable")), bool(flags.get("auth_clawback_enabled")), False, False, source)


def own_powers_source(issuer_pub: str, flags: dict, day: str) -> str:
    on = sorted(k for k, v in flags.items() if v) or ["none"]
    s = f"Horizon testnet {issuer_pub[:6]} flags set: {', '.join(on)}, read {day}. Issuer key can still mint more."
    return s[:200]


@dataclass(frozen=True)
class Fix:
    usdc_in: Decimal      # gross USDC swapped into the pair
    cetes_out: Decimal
    value_out: Decimal    # cetes_out at the fair price
    net_value: Decimal    # value_out - usdc_in: positive = the pair's earlier liquidity providers lose it to us


def cetes_fix(usdc_res: Decimal, cetes_res: Decimal, fair: Decimal, fee: Decimal = SOROSWAP_FEE) -> Fix | None:
    """Swap USDC into the pair until its price equals `fair` (USDC per CETES). None if it is already within tolerance."""
    if usdc_res <= 0 or cetes_res <= 0 or fair <= 0:
        raise ValueError("reserves and price must be positive")
    if abs(usdc_res / cetes_res / fair - 1) <= FAIR_TOLERANCE:
        return None
    if usdc_res / cetes_res > fair:
        raise Refuse("the pair prices CETES ABOVE the oracle; this script only fixes the cheap side (swap CETES in by hand)")
    k = usdc_res * cetes_res

    def after(a: Decimal) -> tuple[Decimal, Decimal]:
        out = cetes_res * a * (1 - fee) / (usdc_res + a * (1 - fee))
        return usdc_res + a, cetes_res - out

    lo, hi = Decimal(0), usdc_res * 1000
    for _ in range(200):
        mid = (lo + hi) / 2
        y, x = after(mid)
        lo, hi = (mid, hi) if y / x < fair else (lo, mid)
    a = hi.quantize(Decimal("0.0000001"), rounding=ROUND_DOWN) + Decimal("0.0000001")
    y, x = after(a)
    out = (cetes_res - x).quantize(Decimal("0.0000001"), rounding=ROUND_DOWN)
    assert k <= y * x * Decimal("1.0000001")
    return Fix(a, out, out * fair, out * fair - a)


@dataclass(frozen=True)
class Pool:
    code: str
    usdc_side: Decimal
    token_amount: Decimal
    from_mint: Decimal = Decimal(0)
    from_fix: Decimal = Decimal(0)
    from_book: Decimal = Decimal(0)
    book_cost_expected: Decimal = Decimal(0)
    book_cost_worst: Decimal = Decimal(0)


def size_pools(sizes: dict, prices: dict, fix: Fix | None) -> list[Pool]:
    """Every pool at the oracle price. Test stand-ins are minted (free). The bonds come from the CETES fix swap first, then the
    order book (bought at the book's ask, never above BUY_CAP_ABOVE_ORACLE times the oracle value)."""
    pools = []
    for code in POOLS:
        usdc = Decimal(sizes[code])
        if usdc <= 0:
            continue
        px = Decimal(prices[code])
        tokens = (usdc / px).quantize(Decimal("0.0000001"), rounding=ROUND_DOWN)
        if code in ("TGOLD", "TBTC"):
            pools.append(Pool(code, usdc, tokens, from_mint=tokens))
            continue
        got = min(tokens, fix.cetes_out) if (code == "CETES" and fix) else Decimal(0)
        book = tokens - got
        ask = ORDER_BOOK_ASK[code]
        pools.append(Pool(code, usdc, tokens, from_fix=got, from_book=book, book_cost_expected=book * ask,
                          book_cost_worst=book * max(ask, px * BUY_CAP_ABOVE_ORACLE)))
    return pools


def usdc_total(pools: list[Pool], fix: Fix | None) -> tuple[Decimal, Decimal]:
    """(expected, worst case) USDC the liquidity account must hold: pool sides + order-book buys + the CETES fix swap."""
    base = sum((p.usdc_side for p in pools), Decimal(0)) + (fix.usdc_in if fix else Decimal(0))
    return (base + sum((p.book_cost_expected for p in pools), Decimal(0)),
            base + sum((p.book_cost_worst for p in pools), Decimal(0)))


def trade_capacity(depth_usd: Decimal, slippage_bps: int, fee: Decimal = SOROSWAP_FEE) -> Decimal:
    """About the largest swap, in USD, whose execution stays within the basket's slippage limit of the oracle value, in a
    constant-product pool with `depth_usd` on each side: price impact is roughly trade/depth, plus the pool fee."""
    room = Decimal(slippage_bps) / 10_000 - fee
    return depth_usd * room if room > 0 else Decimal(0)


# ---- the plan -------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Action:
    id: str
    step: str
    text: str
    op: str
    params: dict = field(default_factory=dict)
    done: bool = False
    note: str = ""


@dataclass
class Cfg:
    pool_usd: dict = field(default_factory=lambda: {c: DEFAULT_POOL_USD for c in POOLS})
    fix_max_usdc: Decimal = Decimal("150")
    prices: dict = field(default_factory=lambda: dict(REF_PRICE))
    cetes_reserves: tuple | None = (Decimal("64.37"), Decimal("5276.75"))   # (USDC, CETES) of the old pair, 21 Dec; a live read replaces it


def is_done(state: dict, action_id: str) -> bool:
    return bool(state.get("s2_done", {}).get(action_id))


def get_fix(cfg: Cfg) -> Fix | None:
    if cfg.cetes_reserves is None or cfg.pool_usd.get("CETES", 0) <= 0:
        return None
    return cetes_fix(cfg.cetes_reserves[0], cfg.cetes_reserves[1], cfg.prices["CETES"])


def build_plan(state: dict, cfg: Cfg | None = None, key_names: set | None = None) -> list[Action]:
    """Every action, in order, each marked done from the state file. Pure: reads nothing else."""
    cfg = cfg or Cfg()
    done = lambda i: is_done(state, i)  # noqa: E731
    P: list[Action] = []

    def add(step, id_, text, op, note="", **params):
        P.append(Action(id_, step, text, op, params, done(id_), note))

    # 1 code
    for n, f in WASMS.items():
        add("code", f"code:upload:{n}", f"upload {f} (sha256 is recorded in s2_wasm_hashes)", "upload", name=n, file=f)
    # 2 keys
    for k in FEEDER_KEYS:
        why = "issues TGOLD and TBTC (nothing else; no flags set)" if k == "test_assets_issuer" else \
            "pushes " + ", ".join(s.source_id for s in SOURCES if s.feeder_key == k)
        add("keys", f"keys:create:{k}", f"create key {k} in keys.json (mode 600) and fund its account with friendbot: {why}", "key", name=k)
    # 3 test assets
    for c in ("TGOLD", "TBTC"):
        add("test_assets", f"assets:label:{c}", f"{c}: write a data entry on the issuer account saying this is a Constella test stand-in", "label", code=c)
        add("test_assets", f"assets:sac:{c}", f"{c}: deploy its Stellar asset contract (address is computed from the issuer, so it is known in advance)", "sac", code=c)
        add("test_assets", f"assets:trust:{c}", f"{c}: the liquidity account (key lp) trusts it", "trust", code=c)
    for c in ("CETES", "TESOURO"):   # without a trustline the lp account cannot receive them: the swap and the buy both fail
        add("test_assets", f"assets:trust:{c}", f"{c}: the liquidity account (key lp) trusts Etherfuse's sandbox {c}", "trust", code=c)
    # 4 registry
    add("registry", "registry:deploy", "deploy registry 2 (admin)", "deploy_registry")
    for c in REGISTRY_ORDER:
        a = ASSETS[c]
        srcs = USDC_BASE_SOURCES if c == "USDC" else USTRY_SOURCES if c == "USTRY" else [s.source_id for s in SOURCES if s.asset == c]
        add("registry", f"registry:add:{c}", f"add {c}: kind {a.kind}, issuer {a.issuer_symbol}, tier {a.tier}, sources {', '.join(srcs)}", "add_asset", code=c, sources=srcs)
    for c in REGISTRY_ORDER:
        a = ASSETS[c]
        if a.powers:
            p = a.powers
            txt = f"{c}: issuer powers freeze={p.can_freeze} claw_back={p.can_claw_back} pause={p.can_pause} upgrade={p.can_upgrade} ({p.source[:60]}...)"
        else:
            txt = f"{c}: issuer powers DERIVED from our issuer's flags, read from Horizon at send time (we set none: expect all false)"
        add("registry", f"registry:powers:{c}", txt, "powers", code=c)
    # 5 oracle: sleeves, then EVERY source of EVERY asset, then first prices (never the other way round)
    for c in NEW_PRICED:
        a = ASSETS[c]
        add("oracle", f"oracle:sleeve:{a.sleeve}", f"sleeve {a.sleeve} for {c}: gap limit {a.gap_bps} bps, 2 valid sources (existing oracle)", "sleeve", code=c)
    for s in SOURCES:
        how = {"redstone": f"read directly from RedStone testnet feed {s.redstone_feed}",
               "reflector": f"read directly from Reflector testnet CEX {s.reflector_asset} (cross-rated through its USDC key)",
               "relay": f"pushed by key {s.feeder_key} ({s.relay_env.get('FEEDER_KIND')}), registered at price 0"}[s.how]
        add("oracle", f"oracle:source:{s.source_id}", f"register {s.source_id} for {s.asset}: {how}; stale after {s.staleness // 3600} h", "source", source=s.source_id)
    for s in SOURCES:
        if s.how == "relay":
            add("oracle", f"oracle:price:{s.source_id}", f"first price of {s.source_id} (services/feeder, {s.relay_env.get('FEEDER_KIND')})", "first_price", s.blocked_by and f"BLOCKED: {s.blocked_by}" or "", source=s.source_id)
    # 6 policy, 7 factory
    add("policy", "policy:deploy", "deploy policy 2 (admin, the EXISTING oracle)", "deploy_policy")
    add("factory", "factory:deploy", "deploy factory 2: admin, new basket code, registry 2, the EXISTING oracle, policy 2, and treasury, cap, fee, keeper, router copied from today's factory (read live)", "deploy_factory")
    # 8 cetes fix and markets
    fix = get_fix(cfg)
    if cfg.pool_usd.get("CETES", 0) <= 0:
        pass
    elif fix:
        add("cetes_fix", "cetes_fix:swap", f"swap ~{fmt(fix.usdc_in)} USDC into the old CETES/USDC pair, taking out ~{fmt(fix.cetes_out, 0)} CETES, until the pair is at the oracle price", "cetes_fix")
    else:
        add("cetes_fix", "cetes_fix:swap", "the old CETES/USDC pair is already within 1% of the oracle: nothing to do", "cetes_fix")
    pools = size_pools(cfg.pool_usd, cfg.prices, fix)
    for p in pools:
        if p.code in ("TGOLD", "TBTC"):
            add("markets", f"market:{p.code}:mint", f"{p.code}: mint ~{p.token_amount} from test_assets_issuer to lp", "mint", code=p.code)
        else:
            if p.from_book > 0:
                add("markets", f"market:{p.code}:buy", f"{p.code}: buy ~{fmt(p.from_book, 1)} on the testnet order book (max {BUY_CAP_ABOVE_ORACLE}x the oracle value)", "buy", code=p.code)
        add("markets", f"market:{p.code}:liquidity", f"Soroswap {p.code}/USDC: add ~{fmt(p.usdc_side)} USDC + ~{p.token_amount} {p.code} at the ORACLE price", "liquidity", code=p.code)
    return P


def step_complete(plan: list[Action], step: str) -> bool:
    return all(a.done for a in plan if a.step == step)


def next_step(plan: list[Action]) -> str | None:
    return next((s for s in STEPS if any(a.step == s for a in plan) and not step_complete(plan, s)), None)


def render_plan(state: dict, cfg: Cfg, key_names: set | None = None, wasm_dir: Path = WASM_DIR) -> str:
    plan = build_plan(state, cfg)
    c = state.get("contracts", {})
    fix = get_fix(cfg)
    pools = size_pools(cfg.pool_usd, cfg.prices, fix)
    exp, worst = usdc_total(pools, fix)
    L = ["STACK 2 PLAN (Stellar testnet). Nothing is sent. Sending: --send STEP, one step per run.", ""]
    L.append("Reused from stack 1 (not touched): oracle " + str(c.get("oracle", "?")))
    L.append(f"  router {ROUTER}  keeper {state.get('accounts', {}).get('keeper', '?')}  USDC {USDC_SAC}")
    L.append("")
    L.append(f"USDC the liquidity account (key lp) must hold: about {fmt(exp)} expected, {fmt(worst)} worst case (+2% headroom checked before any spend)")
    for p in pools:
        extra = (f"; {fmt(p.from_fix, 0)} from the CETES fix, {fmt(p.from_book, 0)} bought on the book (~{fmt(p.book_cost_expected)}, at most {fmt(p.book_cost_worst)})"
                 if p.code in ("CETES", "TESOURO") else "; minted, free")
        L.append(f"  {p.code}/USDC pool: {fmt(p.usdc_side)} USDC + {p.token_amount} {p.code} at {cfg.prices[p.code]}{extra}")
    if fix:
        L.append(f"  CETES fix: swap in {fmt(fix.usdc_in)} USDC, take out {fmt(fix.cetes_out, 0)} CETES worth {fmt(fix.value_out)} at the oracle value;"
                 f" the old pair's earlier liquidity providers lose {fmt(fix.net_value)} to us (the pair now holds {fmt(cfg.cetes_reserves[0])} USDC and"
                 f" {fmt(cfg.cetes_reserves[1], 0)} CETES, a price of {cfg.cetes_reserves[0] / cfg.cetes_reserves[1]:.4f} against about {cfg.prices['CETES']}).")
    L.append("  Depth warning: a pool this deep serves a swap of about "
             f"${fmt(trade_capacity(min(p.usdc_side for p in pools), 100), 2)} inside a 100 bps slippage limit "
             f"(${fmt(trade_capacity(min(p.usdc_side for p in pools), 50), 2)} inside 50 bps). Baskets cannot trade in it. See the report.")
    L.append("")
    for s in STEPS:
        acts = [a for a in plan if a.step == s]
        if not acts:
            continue
        need = ", ".join(REQUIRES[s]) or "nothing"
        L.append(f"STEP {STEPS.index(s) + 1}: {s}   (needs first: {need}; {'DONE' if step_complete(plan, s) else 'to do'})")
        for a in acts:
            L.append(f"  [{'x' if a.done else ' '}] {a.id}: {a.text}" + (f"   <- {a.note}" if a.note and not a.done else ""))
    L.append("")
    L.append("Feeder loops services must run for stack 2 (D2; names are final once priced, a change waits 48 hours):")
    for s in SOURCES:
        if s.how == "relay":
            L.append(f"  {s.source_id}: key {s.feeder_key}, " + ", ".join(f"{k}={v}" for k, v in s.relay_env.items()))
    miss = [n for n, f in WASMS.items() if not (wasm_dir / f).exists()]
    if miss:
        L.append("")
        L.append(f"BLOCKED: missing wasm in {wasm_dir}: {', '.join(miss)} (build from feat/step20-stack2, then rerun)")
    nxt = next_step(plan)
    L.append("")
    L.append(f"Next step: {nxt}" if nxt else "Every step is done.")
    return "\n".join(L)


# ---- state, keys, files ---------------------------------------------------------------------------------------------------
def load_json(p: Path) -> dict:
    return json.loads(p.read_text())


def atomic_write(p: Path, text: str, mode: int | None = None) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode if mode is not None else 0o644)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    if mode is not None:
        os.chmod(tmp, mode)
    os.replace(tmp, p)


def key_names(path: Path = KEYS_FILE) -> set:
    try:
        return set(load_json(path))   # names only; the secrets are dropped at once
    except FileNotFoundError:
        return set()


def wasm_info(wasm_dir: Path) -> dict:
    out = {}
    for n, f in WASMS.items():
        p = wasm_dir / f
        if not p.exists():
            raise Refuse(f"wasm missing: {p} (build from feat/step20-stack2 first)")
        b = p.read_bytes()
        for needle in WASM_MUST_EXPORT.get(n, []):
            if needle not in b:
                raise Refuse(f"{p.name} does not contain {needle.decode()}: it is not the step 20 build")
        out[n] = {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)}
    return out


# ---- execution ------------------------------------------------------------------------------------------------------------
class Ctx:
    """Everything an executor touches, so tests can swap it: chain (Net), horizon reads, key loading, the feeder runner."""
    def __init__(self, state, save, net, keys, horizon, run_feeder, cfg, log=print, wasm_dir=WASM_DIR, now=time.time, keys_path=KEYS_FILE, sleep=time.sleep):
        self.state, self.save, self.net, self.keys, self.horizon = state, save, net, keys, horizon
        self.run_feeder, self.cfg, self.log, self.wasm_dir, self.now, self.keys_path, self.sleep = run_feeder, cfg, log, wasm_dir, now, keys_path, sleep

    @property
    def c(self) -> dict:
        return self.state.setdefault("contracts", {})

    def kp(self, name: str) -> Keypair:
        if name not in self.keys:
            raise Refuse(f"key {name} is not in keys.json: run --send keys first")
        return self.keys[name]

    def mark(self, action_id: str, **extra) -> None:
        self.state.setdefault("s2_done", {})[action_id] = True
        for k, v in extra.items():
            self.state[k] = v
        self.save()

    def asset_addr(self, code: str) -> str:
        a = ASSETS[code]
        if a.sac:
            return a.sac
        got = self.state.get("s2_assets", {}).get(code, {}).get("sac")
        if not got:
            raise Refuse(f"{code} has no contract yet: run --send test_assets first")
        return got

    def addr(self, v) -> str:
        return getattr(v, "address", str(v))

    def src(self) -> str:
        return self.kp("admin").public_key

    def oracle(self) -> str:
        return self.c["oracle"]

    def oracle_price(self, code: str) -> Decimal:
        p = self.net.view(self.oracle(), "asset_price", [A(self.asset_addr(code))], self.src())
        if not p:
            raise Skip(f"the oracle has no valid price for {code} yet")
        return Decimal(int(p["price"])) / ONE

    def balance(self, pub: str, code: str) -> Decimal:
        """By code AND issuer: lp holds two assets named USDC (Circle's and Blend's test one, 21 Dec 2026), and reading the first
        made a funded account look empty."""
        issuer = self.issuer_of(code)
        for b in self.horizon(f"/accounts/{pub}")["balances"]:
            if (b.get("asset_code") or "XLM") == code and b.get("asset_issuer") == issuer:
                return Decimal(b["balance"])
        return Decimal(0)

    def issuer_of(self, code: str):
        if code == "XLM":
            return None
        if code in ("TGOLD", "TBTC"):
            return self.kp("test_assets_issuer").public_key
        return {"USDC": USDC_ISSUER}.get(code, ETHERFUSE_ISSUER)


def classic_asset(ctx: Ctx, code: str) -> Asset:
    return Asset(code, ctx.kp("test_assets_issuer").public_key)


def op_upload(ctx: Ctx, a: Action) -> None:
    info = wasm_info(ctx.wasm_dir)[a.params["name"]]
    got = ctx.net.upload(ctx.kp("admin"), ctx.wasm_dir / a.params["file"])
    if bytes(got).hex() != info["sha256"]:
        raise RuntimeError(f"uploaded hash {bytes(got).hex()} differs from the file's sha256 {info['sha256']}")
    h = ctx.state.setdefault("s2_wasm_hashes", {})
    h[a.params["name"]] = info["sha256"]
    ctx.mark(a.id)
    ctx.log("uploaded", a.params["name"], info["sha256"][:16])


def op_key(ctx: Ctx, a: Action) -> None:
    name = a.params["name"]
    raw = load_json(ctx.keys_path) if ctx.keys_path.exists() else {}
    if name not in raw:
        raw[name] = Keypair.random().secret
        atomic_write(ctx.keys_path, json.dumps(raw, indent=1), 0o600)
    kp = Keypair.from_secret(raw[name])
    ctx.keys[name] = kp
    try:
        ctx.net.server.load_account(kp.public_key)
    except Exception:
        ctx.net.fund(kp)
    ctx.state.setdefault("s2_keys", {})[name] = kp.public_key   # public key only
    ctx.mark(a.id)
    ctx.log("key", name, kp.public_key)


def op_label(ctx: Ctx, a: Action) -> None:
    iss = ctx.kp("test_assets_issuer")
    # One key per asset (21 Dec 2026: a single shared key let test bitcoin's label replace test gold's).
    ctx.net.classic(iss, lambda b: b.append_manage_data_op(f"constella_test_standin_{a.params['code']}",
                                                           f"{a.params['code']}: test stand-in, not real"[:64]))
    ctx.mark(a.id)


def sac_id(asset: Asset) -> str:
    return asset.contract_id(TESTNET)


def op_sac(ctx: Ctx, a: Action) -> None:
    code = a.params["code"]
    asset = classic_asset(ctx, code)
    want = sac_id(asset)
    try:
        ctx.net.view(want, "name", [], ctx.src())
        exists = True
    except Exception:
        exists = False
    if not exists:
        got = ctx.addr(ctx.net.soroban(ctx.kp("admin"), lambda b: b.append_create_stellar_asset_contract_from_asset_op(asset)))
        if got != want:
            raise RuntimeError(f"{code}: deployed {got}, expected {want}")
    flags = ctx.horizon(f"/accounts/{ctx.kp('test_assets_issuer').public_key}")["flags"]
    ctx.state.setdefault("s2_assets", {})[code] = {"sac": want, "issuer": asset.issuer, "issuer_flags_at_deploy": flags}
    ctx.mark(a.id)
    ctx.log(code, "contract", want)


def op_trust(ctx: Ctx, a: Action) -> None:
    code = a.params["code"]
    asset = Asset(code, ETHERFUSE_ISSUER) if ASSETS[code].sac else classic_asset(ctx, code)
    ctx.net.classic(ctx.kp("lp"), lambda b: b.append_change_trust_op(asset))
    ctx.mark(a.id)


def op_deploy_registry(ctx: Ctx, a: Action) -> None:
    if "s2_registry" in ctx.c:
        return ctx.mark(a.id)
    admin = ctx.kp("admin")
    ctx.c["s2_registry"] = ctx.net.deploy(admin, bytes.fromhex(ctx.state["s2_wasm_hashes"]["registry"]), [A(admin.public_key)])
    ctx.mark(a.id)
    ctx.log("registry 2", ctx.c["s2_registry"])


def op_add_asset(ctx: Ctx, a: Action) -> None:
    code, spec = a.params["code"], ASSETS[a.params["code"]]
    ctx.net.invoke(ctx.kp("admin"), ctx.c["s2_registry"], "add_asset", [struct({
        "contract_address": A(ctx.asset_addr(code)), "asset_id": SYM(code), "issuer": SYM(spec.issuer_symbol), "sleeve_type": U32(spec.kind),
        "liquidity_tier": U32(spec.tier), "permissionless": scval.to_bool(True),
        "oracle_sources": scval.to_vec([SYM(s) for s in a.params["sources"]]),
        "eligible_jurisdictions": scval.to_vec([]), "blocked_jurisdictions": scval.to_vec([SYM(j) for j in spec.blocked]),
        "investor_classes_required": scval.to_vec([]), "is_active": scval.to_bool(True), "added_at": scval.to_uint64(0)})])
    ctx.mark(a.id)


def op_powers(ctx: Ctx, a: Action) -> None:
    code, spec = a.params["code"], ASSETS[a.params["code"]]
    p = spec.powers
    if p is None:   # ours: read the flags now, never assume
        iss = ctx.state["s2_assets"][code]["issuer"]
        flags = ctx.horizon(f"/accounts/{iss}")["flags"]
        p = powers_from_flags(flags, own_powers_source(iss, flags, time.strftime("%d %b %Y", time.gmtime(ctx.now()))))
    assert 0 < len(p.source.encode()) <= 200, "issuer powers source must be 1-200 bytes"
    ctx.net.invoke(ctx.kp("admin"), ctx.c["s2_registry"], "set_issuer_powers",
                   [SYM(code), scval.to_bool(p.can_freeze), scval.to_bool(p.can_claw_back), scval.to_bool(p.can_pause), scval.to_bool(p.can_upgrade), STR(p.source)])
    ctx.mark(a.id)


def op_sleeve(ctx: Ctx, a: Action) -> None:
    spec = ASSETS[a.params["code"]]
    ctx.net.invoke(ctx.kp("admin"), ctx.oracle(), "configure_sleeve", [SYM(spec.sleeve), U32(spec.gap_bps), U32(2)])
    ctx.mark(a.id)


def chain_has_source(ctx: Ctx, source_id: str) -> bool:
    """On chain already (applied or queued)? A second registration of an existing source id queues a 48 hour change."""
    if ctx.net.view(ctx.oracle(), "get_source", [SYM(source_id)], ctx.src()):
        return True
    return bool(ctx.net.view(ctx.oracle(), "get_pending_source", [SYM(source_id)], ctx.src()))


def op_source(ctx: Ctx, a: Action) -> None:
    s = next(x for x in SOURCES if x.source_id == a.params["source"])
    if chain_has_source(ctx, s.source_id):
        ctx.log(s.source_id, "is already on the oracle: marked done, not registered again")
        return ctx.mark(a.id)
    feeder = ctx.kp(s.feeder_key).public_key if s.feeder_key else ctx.kp("admin").public_key
    src = struct({"source_id": SYM(s.source_id), "asset": A(ctx.asset_addr(s.asset)), "sleeve": SYM(ASSETS[s.asset].sleeve), "price": I128(0),
                  "timestamp": scval.to_uint64(0), "staleness_limit_seconds": scval.to_uint64(s.staleness), "min_liquidity_depth_usd": I128(0),
                  "current_liquidity_depth_usd": I128(0), "is_active": scval.to_bool(True), "feeder": A(feeder)})
    admin, oracle = ctx.kp("admin"), ctx.oracle()
    if s.how == "redstone":
        ctx.net.invoke(admin, oracle, "register_redstone_source", [src, struct({"adapter": A(REDSTONE_TESTNET), "feed_id": STR(s.redstone_feed), "usdc_feed_id": STR("USDC")})])
    elif s.how == "reflector":
        other = lambda sym: scval.to_vec([SYM("Other"), SYM(sym)])  # noqa: E731
        ctx.net.invoke(admin, oracle, "register_reflector_source", [src, struct({
            "contract": A(REFLECTOR_CEX), "asset": other(s.reflector_asset), "quote": scval.to_vec([SYM("ViaUsdc"), other("USDC")]), "rounds": U32(3)})])
    else:
        ctx.net.invoke(admin, oracle, "register_source", [src])
    ctx.mark(a.id)
    ctx.log("registered", s.source_id)


def op_first_price(ctx: Ctx, a: Action) -> None:
    s = next(x for x in SOURCES if x.source_id == a.params["source"])
    if s.blocked_by or s.relay_env.get("FEEDER_KIND") not in SUPPORTED_FEEDER_KINDS:
        raise Skip(f"{s.source_id}: {s.blocked_by or 'feeder kind ' + str(s.relay_env.get('FEEDER_KIND')) + ' is not built'}")
    # The rule that protects the oracle: every source of this asset must already be registered.
    for o in SOURCES:
        if o.asset == s.asset and not is_done(ctx.state, f"oracle:source:{o.source_id}"):
            raise Refuse(f"{o.source_id} is not registered yet: register every source of {s.asset} before its first price (a late source waits 48 hours)")
    env = {"CONSTELLA_NETWORK": "testnet", "CONSTELLA_ORACLE_ID": ctx.oracle(), "FEEDER_SOURCE_ID": s.source_id, **s.relay_env}
    code, out = ctx.run_feeder(env, s.feeder_key)
    ctx.log(s.source_id, "->", scrub(out)[-200:])
    if code != 0:
        raise RuntimeError(f"{s.source_id}: the feeder exited {code} ({scrub(out)[-200:]})")
    ctx.mark(a.id)


def run_feeder_subprocess(keys_path: Path):
    def run(env: dict, key_name: str) -> tuple[int, str]:
        exe = str(Path(sys.executable).parent / "constella-feeder")
        if not os.path.exists(exe):
            exe = shutil.which("constella-feeder") or exe
        secret = load_json(keys_path)[key_name]
        p = subprocess.run([exe], env={**os.environ, **env, "FEEDER_SECRET": secret}, capture_output=True, text=True)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    return run


def op_deploy_policy(ctx: Ctx, a: Action) -> None:
    if "s2_policy" in ctx.c:
        return ctx.mark(a.id)
    admin = ctx.kp("admin")
    ctx.c["s2_policy"] = ctx.net.deploy(admin, bytes.fromhex(ctx.state["s2_wasm_hashes"]["policy"]), [A(admin.public_key), A(ctx.oracle())])
    ctx.mark(a.id)
    ctx.log("policy 2", ctx.c["s2_policy"])


def op_deploy_factory(ctx: Ctx, a: Action) -> None:
    if "s2_vault_factory" in ctx.c:
        return ctx.mark(a.id)
    admin = ctx.kp("admin")
    old = ctx.net.view(ctx.c["vault_factory"], "get_settings", [], ctx.src())
    if ctx.addr(old["oracle"]) != ctx.oracle():
        raise Refuse("today's factory is bound to a different oracle than contracts.oracle: check the state file")
    router = old.get("router")
    args = [A(admin.public_key), scval.to_bytes(bytes.fromhex(ctx.state["s2_wasm_hashes"]["vault_strategy"])), A(ctx.c["s2_registry"]), A(ctx.oracle()),
            A(ctx.c["s2_policy"]), A(ctx.addr(old["treasury"])), I128(int(old["max_tvl_cap"])), U32(int(old["default_fee_bps"])),
            A(ctx.addr(old["keeper"])), A(ctx.addr(router)) if router else scval.to_void()]
    ctx.c["s2_vault_factory"] = ctx.net.deploy(admin, bytes.fromhex(ctx.state["s2_wasm_hashes"]["vault_factory"]), args)
    ctx.state["s2_factory_settings_copied"] = {"fee_bps": int(old["default_fee_bps"]), "max_tvl_cap": int(old["max_tvl_cap"])}
    ctx.mark(a.id)
    ctx.log("factory 2", ctx.c["s2_vault_factory"])


def pair_reserves(ctx: Ctx) -> tuple[str, Decimal, Decimal]:
    """(pair, USDC reserve, CETES reserve) of the existing Soroswap CETES/USDC pair, read live."""
    pair = ctx.addr(ctx.net.view(SOROSWAP_FACTORY, "get_pair", [A(USDC_SAC), A(CETES_SAC)], ctx.src()))
    r = ctx.net.view(pair, "get_reserves", [], ctx.src())
    t0 = ctx.addr(ctx.net.view(pair, "token_0", [], ctx.src()))
    r0, r1 = Decimal(int(r[0])) / ONE, Decimal(int(r[1])) / ONE
    return (pair, r0, r1) if t0 == USDC_SAC else (pair, r1, r0)


def need_usdc(ctx: Ctx, amount: Decimal) -> None:
    have = ctx.balance(ctx.kp("lp").public_key, "USDC")
    if have < amount * HEADROOM:
        raise Refuse(f"the lp account holds {fmt(have)} USDC; this needs {fmt(amount)} plus 2% headroom")


def swap_args(usdc_in: int, min_out: int, to: str, deadline: int) -> list:
    return [I128(usdc_in), I128(min_out), scval.to_vec([A(USDC_SAC), A(CETES_SAC)]), A(to), scval.to_uint64(deadline)]


def op_cetes_fix(ctx: Ctx, a: Action) -> None:
    lp = ctx.kp("lp")
    price = ctx.oracle_price("CETES")
    pair, usdc_res, cetes_res = pair_reserves(ctx)
    fix = cetes_fix(usdc_res, cetes_res, price)
    if fix is None:
        ctx.log("the old CETES pair is already at the oracle price")
        return ctx.mark(a.id)
    if fix.usdc_in > ctx.cfg.fix_max_usdc:
        raise Refuse(f"the fix needs {fmt(fix.usdc_in)} USDC, above --fix-max-usdc {ctx.cfg.fix_max_usdc}")
    need_usdc(ctx, fix.usdc_in)
    ctx.log(f"swapping {fmt(fix.usdc_in)} USDC for about {fmt(fix.cetes_out, 0)} CETES in {pair}")
    ctx.net.invoke(lp, ROUTER, "swap_exact_tokens_for_tokens",
                   swap_args(units(fix.usdc_in), units(fix.cetes_out * Decimal("0.99")), lp.public_key, int(ctx.now()) + 600))
    ctx.mark(a.id, s2_cetes_fix={"pair": pair, "usdc_in": str(fix.usdc_in), "cetes_out": str(fix.cetes_out)})


def market_plan(ctx: Ctx) -> tuple[dict, list[Pool]]:
    prices = {c: ctx.oracle_price(c) for c in POOLS if ctx.cfg.pool_usd.get(c, 0) > 0 and not is_done(ctx.state, f"market:{c}:liquidity")}
    lp_cetes = ctx.balance(ctx.kp("lp").public_key, "CETES")
    pools = []
    for p in size_pools(ctx.cfg.pool_usd, {**REF_PRICE, **prices}, None):
        if is_done(ctx.state, f"market:{p.code}:liquidity"):
            continue   # already seeded: what it spent is gone from the balance
        if p.code in ("CETES", "TESOURO"):
            have = ctx.balance(ctx.kp("lp").public_key, p.code)
            book = max(Decimal(0), p.token_amount - have)
            ask = ORDER_BOOK_ASK[p.code]
            p = Pool(p.code, p.usdc_side, p.token_amount, 0, have, book, book * ask, book * max(ask, prices[p.code] * BUY_CAP_ABOVE_ORACLE))
        pools.append(p)
    return prices, pools


def op_mint(ctx: Ctx, a: Action) -> None:
    code = a.params["code"]
    px = ctx.oracle_price(code)
    amount = (Decimal(ctx.cfg.pool_usd[code]) / px).quantize(Decimal("0.0000001"), rounding=ROUND_DOWN)
    iss, lp = ctx.kp("test_assets_issuer"), ctx.kp("lp")
    ctx.net.classic(iss, lambda b: b.append_payment_op(lp.public_key, classic_asset(ctx, code), str(amount)))
    ctx.mark(a.id)
    ctx.log(f"minted {amount} {code} to lp")


def op_buy(ctx: Ctx, a: Action) -> None:
    code = a.params["code"]
    prices, pools = market_plan(ctx)
    pool = next(p for p in pools if p.code == code)
    if pool.from_book <= 0:
        return ctx.mark(a.id)
    exp, worst = usdc_total(pools, None)
    need_usdc(ctx, worst)
    lp, cap = ctx.kp("lp"), prices[code] * BUY_CAP_ABOVE_ORACLE
    want = Asset(code, ETHERFUSE_ISSUER)
    ctx.net.classic(lp, lambda b: b.append_manage_buy_offer_op(selling=Asset("USDC", USDC_ISSUER), buying=want,
                                                               amount=str(pool.from_book.quantize(Decimal("0.0000001"), rounding=ROUND_DOWN)),
                                                               price=str(cap.quantize(Decimal("0.0000001")))))
    ctx.sleep(6)
    got = ctx.balance(lp.public_key, code)
    if got < pool.token_amount * Decimal("0.999"):
        raise RuntimeError(f"bought only {got} {code} (need {pool.token_amount}); an offer may still be open on the lp account: cancel it, then rerun")
    ctx.mark(a.id)
    ctx.log(f"lp now holds {got} {code}")


def op_liquidity(ctx: Ctx, a: Action) -> None:
    code = a.params["code"]
    lp = ctx.kp("lp")
    px = ctx.oracle_price(code)
    usdc = Decimal(ctx.cfg.pool_usd[code])
    tok = (usdc / px).quantize(Decimal("0.0000001"), rounding=ROUND_DOWN)
    addr = ctx.asset_addr(code)
    try:
        pair = ctx.addr(ctx.net.view(SOROSWAP_FACTORY, "get_pair", [A(USDC_SAC), A(addr)], ctx.src()))
    except Exception:
        pair = None
    if pair:   # an existing pair must already be at the oracle price: the router adds at the pair's ratio, not ours
        _, u, t = pair_reserves(ctx) if code == "CETES" else (pair, *pair_balances(ctx, pair, addr))
        if t > 0 and abs(u / t / px - 1) > FAIR_TOLERANCE:
            raise Refuse(f"the {code}/USDC pair is at {u / t:.6g} but the oracle says {px}: bring it to the oracle price first (cetes_fix)")
    held = ctx.balance(lp.public_key, code)
    if held < tok:
        # 21 Dec 2026: the book buy filled 0.0000003 short of a figure recomputed from a newer price. Within 0.1%, use what is
        # held and scale the USDC side to it at the same oracle price; a real shortfall still refuses.
        if held < tok * Decimal("0.999"):
            raise Refuse(f"the lp account holds less than {tok} {code}")
        tok, usdc = held, (held * px).quantize(Decimal("0.0000001"), rounding=ROUND_DOWN)
    need_usdc(ctx, usdc)
    ctx.net.invoke(lp, ROUTER, "add_liquidity", [A(USDC_SAC), A(addr), I128(units(usdc)), I128(units(tok)), I128(units(usdc) * 99 // 100),
                                                 I128(units(tok) * 99 // 100), A(lp.public_key), scval.to_uint64(int(ctx.now()) + 600)])
    pair = ctx.addr(ctx.net.view(SOROSWAP_FACTORY, "get_pair", [A(USDC_SAC), A(addr)], ctx.src()))
    ctx.state.setdefault("s2_pools", {})[code] = {"pair": pair, "usdc": str(usdc), "token": str(tok), "oracle_price": str(px)}
    ctx.mark(a.id)
    ctx.log(f"{code}/USDC pair {pair}")


def pair_balances(ctx: Ctx, pair: str, token: str) -> tuple[Decimal, Decimal]:
    r = ctx.net.view(pair, "get_reserves", [], ctx.src())
    t0 = ctx.addr(ctx.net.view(pair, "token_0", [], ctx.src()))
    r0, r1 = Decimal(int(r[0])) / ONE, Decimal(int(r[1])) / ONE
    return (r0, r1) if t0 == USDC_SAC else (r1, r0)


EXECUTORS = {"upload": op_upload, "key": op_key, "label": op_label, "sac": op_sac, "trust": op_trust, "deploy_registry": op_deploy_registry,
             "add_asset": op_add_asset, "powers": op_powers, "sleeve": op_sleeve, "source": op_source, "first_price": op_first_price,
             "deploy_policy": op_deploy_policy, "deploy_factory": op_deploy_factory, "cetes_fix": op_cetes_fix, "mint": op_mint, "buy": op_buy,
             "liquidity": op_liquidity}


def run_step(ctx: Ctx, step: str) -> int:
    """Do the not-yet-done actions of ONE step, in order. Stops at the first failure; what is done stays recorded."""
    if step not in STEPS:
        raise Refuse(f"unknown step {step!r}; steps are {', '.join(STEPS)}")
    plan = build_plan(ctx.state, ctx.cfg)
    for need in REQUIRES[step]:
        if not step_complete(plan, need):
            raise Refuse(f"step {step} needs step {need} finished first (python testnet/stack2_deploy.py shows what is left)")
    if step == "code":
        wasm_info(ctx.wasm_dir)   # refuse before uploading anything if any wasm is missing
        ctx.state["s2_code_commit"] = git_head()
        ctx.state["s2_wasm_files"] = wasm_info(ctx.wasm_dir)
    todo = [a for a in plan if a.step == step and not a.done]
    skipped = 0
    for a in todo:
        ctx.log(f"-> {a.id}")
        try:
            EXECUTORS[a.op](ctx, a)
        except Skip as e:
            skipped += 1
            ctx.log(f"   skipped, not an error: {e}")
    ctx.log(f"step {step}: {len(todo) - skipped} done, {skipped} skipped; run the same command again when the cause is gone" if skipped
            else f"step {step}: {len(todo)} action(s) done")
    return skipped


def git_head() -> str:
    try:
        sha = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--", "contracts"], capture_output=True, text=True).stdout.strip()
        return sha + (" (contracts dirty)" if dirty else "")
    except Exception:
        return "unknown"


def horizon_get(path: str) -> dict:
    req = urllib.request.Request(HORIZON + path, headers={"User-Agent": "constella-stack2"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


# ---- read-only verification -----------------------------------------------------------------------------------------------
def verify(state: dict, net: Net, src: str, horizon=horizon_get, wasm_dir: Path = WASM_DIR) -> list[tuple[bool, str]]:
    out: list[tuple[bool, str]] = []

    def check(label, fn):
        try:
            ok, detail = fn()
        except Exception as e:  # noqa: BLE001
            ok, detail = False, scrub(str(e))[:160]
        out.append((ok, f"{label}: {detail}"))

    for n, f in WASMS.items():
        check(f"wasm {f}", lambda f=f, n=n: ((wasm_dir / f).exists() and all(x in (wasm_dir / f).read_bytes() for x in WASM_MUST_EXPORT.get(n, [])), str(wasm_dir / f)))
    for feed in ("BTC", "CETES", "USDC"):
        check(f"RedStone testnet feed {feed}", lambda feed=feed: (bool(net.view(REDSTONE_TESTNET, "read_price_data_for_feed", [STR(feed)], src)), "readable"))
    for sym in ("BTC", "USDC"):
        check(f"Reflector CEX key {sym}", lambda sym=sym: (["Other", sym] in [list(map(str, x)) for x in net.view(REFLECTOR_CEX, "assets", [], src)], "in assets()"))
    fx = [list(map(str, x)) for x in net.view(REFLECTOR_FX, "assets", [], src)]
    out.append((["Other", "XAU"] in fx, f"Reflector FX has XAU: {['Other', 'XAU'] in fx}"))
    out.append((["Other", "USDC"] not in fx, "Reflector FX has NO USDC key, so the oracle cannot read it directly (expected, see TGOLD_REFLECTOR)"))
    for code in ("CETES", "TESOURO", "USTRY"):
        check(f"{code} contract", lambda code=code: (True, str(net.view(ASSETS[code].sac, "name", [], src))))
    for who, pub, powers in (("USDC issuer", USDC_ISSUER, USDC_POWERS), ("Etherfuse issuer", ETHERFUSE_ISSUER, EF_POWERS)):
        def flags_match(pub=pub, powers=powers):
            f = horizon(f"/accounts/{pub}")["flags"]
            got = powers_from_flags(f, "")
            return (got.can_freeze, got.can_claw_back) == (powers.can_freeze, powers.can_claw_back), f"flags {f}"
        check(f"{who} powers table", flags_match)
    c = state.get("contracts", {})
    check("oracle", lambda: (True, f"decimals/resolution {net.view(c['oracle'], 'decimals', [], src)}/{net.view(c['oracle'], 'resolution', [], src)}"))
    check("today's factory settings", lambda: (True, "readable, fee " + str(net.view(c["vault_factory"], "get_settings", [], src)["default_fee_bps"])))
    for s in sorted({x.sleeve for x in ASSETS.values() if x.sleeve}):
        check(f"sleeve {s} is free", lambda s=s: (net.view(c["oracle"], "get_sleeve_config", [SYM(s)], src) is None or is_done(state, f"oracle:sleeve:{s}"), "not configured yet"))
    for s in SOURCES:
        check(f"source id {s.source_id} is free", lambda s=s: (net.view(c["oracle"], "get_source", [SYM(s.source_id)], src) is None or is_done(state, f"oracle:source:{s.source_id}"), "not on the oracle yet"))
    return out


# ---- command line ---------------------------------------------------------------------------------------------------------
def parse(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Stack 2 deploy on Stellar testnet. Default: print the plan and send nothing.")
    ap.add_argument("--send", metavar="STEP", help=f"do one step ({', '.join(STEPS)})")
    ap.add_argument("--verify", action="store_true", help="also run read-only checks of every outside id")
    ap.add_argument("--network", default="testnet", help="only testnet is accepted")
    ap.add_argument("--state", default=str(STATE_FILE))
    ap.add_argument("--keys", default=str(KEYS_FILE))
    ap.add_argument("--wasm-dir", default=os.environ.get("WASM_DIR", str(WASM_DIR)))
    for c in POOLS:
        ap.add_argument(f"--pool-{c.lower()}", type=Decimal, default=DEFAULT_POOL_USD, metavar="USD", help=f"{c}/USDC pool, USD per side (default 1250; 0 skips it)")
    ap.add_argument("--fix-max-usdc", type=Decimal, default=Decimal("150"), help="refuse a CETES fix that needs more USDC than this")
    return ap.parse_args(argv)


def cfg_from(args) -> Cfg:
    cfg = Cfg(pool_usd={c: getattr(args, f"pool_{c.lower()}") for c in POOLS}, fix_max_usdc=args.fix_max_usdc)
    if any(v < 0 for v in cfg.pool_usd.values()):
        raise Refuse("a pool size cannot be negative")
    return cfg


def main(argv=None) -> int:
    args = parse(argv)
    rpc = os.environ.get("RPC_URL", DEFAULT_RPC)
    sf = Path(args.state)
    state = load_json(sf) if sf.exists() else {}
    require_testnet(TESTNET, rpc, state, args.network)
    cfg = cfg_from(args)
    wasm_dir = Path(args.wasm_dir)
    if not args.send:
        print(render_plan(state, cfg, key_names(Path(args.keys)), wasm_dir))
        if args.verify:
            net = Net(rpc, FRIENDBOT, TESTNET, allowed=(TESTNET,))
            print("\nREAD-ONLY CHECKS")
            res = verify(state, net, state["accounts"]["admin"], wasm_dir=wasm_dir)
            for ok, line in res:
                print(("  ok   " if ok else "  FAIL ") + line)
            return 0 if all(ok for ok, _ in res) else 1
        return 0
    if args.send not in STEPS:
        raise Refuse(f"unknown step {args.send!r}")
    if not sf.exists():
        raise Refuse(f"state file {sf} not found")
    if not state.get("contracts", {}).get("oracle"):
        raise Refuse("no contracts.oracle in the state file: stack 2 reuses it")
    kpath = Path(args.keys)
    raw = load_json(kpath) if kpath.exists() else {}
    keys = {k: Keypair.from_secret(v) for k, v in raw.items() if stellar_secret(v)}  # other entries (API tokens) are not ours to parse
    del raw
    net = Net(rpc, FRIENDBOT, TESTNET, allowed=(TESTNET,))
    ctx = Ctx(state, lambda: atomic_write(sf, json.dumps(state, indent=2)), net, keys, horizon_get, run_feeder_subprocess(kpath), cfg,
              log=lambda *a: print(*[scrub(x) for x in a], flush=True), wasm_dir=wasm_dir, keys_path=kpath)
    try:
        return 1 if run_step(ctx, args.send) else 0
    except Refuse:
        raise
    except Exception as e:  # noqa: BLE001
        print("STOPPED:", scrub(f"{type(e).__name__}: {e}"), file=sys.stderr)
        print("What was done is recorded; fix the cause and run the same command again.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

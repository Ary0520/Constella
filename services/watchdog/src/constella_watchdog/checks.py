"""Health checks against the chain (simulation / ledger reads only; the
watchdog never signs or sends a transaction)."""
from __future__ import annotations

import json
import time
import urllib.request
from typing import Any, Dict, List, Optional

from stellar_sdk import Address, Keypair, SorobanServer, TransactionBuilder, scval, xdr

from constella_watchdog.alerts import Finding

DAY_LEDGERS = 17_280
STROOPS = 10_000_000


class Reader:
    def __init__(self, rpc_url: str, passphrase: str, source: str):
        self.server = SorobanServer(rpc_url)
        self.rpc_url = rpc_url
        self.passphrase = passphrase
        self.source = source

    def state_size(self, rpc_url: Optional[str] = None):
        """(live contract storage, its target) in bytes, on this network or the one at `rpc_url`."""
        return state_size(self.server if rpc_url in (None, self.rpc_url) else SorobanServer(rpc_url))

    def code_hash_days_left(self, wasm_hash: bytes) -> Optional[float]:
        resp = self.server.get_ledger_entries([xdr.LedgerKey(type=xdr.LedgerEntryType.CONTRACT_CODE,
                                                             contract_code=xdr.LedgerKeyContractCode(hash=xdr.Hash(wasm_hash)))])
        if not resp.entries:
            return None
        return (resp.entries[0].live_until_ledger - resp.latest_ledger) / DAY_LEDGERS

    def read(self, contract: str, fn: str, *args: xdr.SCVal) -> Any:
        tx = (TransactionBuilder(self.server.load_account(self.source), self.passphrase, base_fee=100)
              .append_invoke_contract_function_op(contract, fn, list(args)).set_timeout(30).build())
        sim = self.server.simulate_transaction(tx)
        if sim.error:
            raise RuntimeError(f"{fn}: {sim.error[:200]}")
        return scval.to_native(xdr.SCVal.from_xdr(sim.results[0].xdr))

    def deposit_fee(self, vault: str, depositor: str, amount: int = STROOPS) -> int:
        """Stroops a $1 deposit by a first-time depositor would cost right now (a simulation; nothing is sent).

        The depositor sends it. 21 Dec 2026: sent by another account, the depositor's signature had an open expiry and the
        network priced its nonce as if it lived a month (+0.095 XLM: 0.189 XLM for the World Reserve where a real deposit,
        signed for 60 ledgers as the app does, cost 0.095)."""
        newcomer = Keypair.random().public_key
        tx = (TransactionBuilder(self.server.load_account(depositor), self.passphrase, base_fee=100)
              .append_invoke_contract_function_op(vault, "deposit", [scval.to_int128(amount), scval.to_address(newcomer),
                                                                     scval.to_address(depositor), scval.to_address(depositor)])
              .set_timeout(30).build())
        sim = self.server.simulate_transaction(tx)
        if sim.error:
            raise RuntimeError(f"deposit: {sim.error[:200]}")
        return int(sim.min_resource_fee) + 100

    def xlm_balance(self, account: str) -> Optional[float]:
        key = xdr.LedgerKey(type=xdr.LedgerEntryType.ACCOUNT,
                            account=xdr.LedgerKeyAccount(account_id=Keypair.from_public_key(account).xdr_account_id()))
        entries = self.server.get_ledger_entries([key]).entries or []
        if not entries:
            return None
        return xdr.LedgerEntryData.from_xdr(entries[0].xdr).account.balance.int64 / STROOPS

    def instance_days_left(self, contract: str) -> Optional[float]:
        key = xdr.LedgerKey(type=xdr.LedgerEntryType.CONTRACT_DATA, contract_data=xdr.LedgerKeyContractData(
            contract=Address(contract).to_xdr_sc_address(),
            key=xdr.SCVal(xdr.SCValType.SCV_LEDGER_KEY_CONTRACT_INSTANCE),
            durability=xdr.ContractDataDurability.PERSISTENT))
        resp = self.server.get_ledger_entries([key])
        if not resp.entries:
            return None
        return (resp.entries[0].live_until_ledger - resp.latest_ledger) / DAY_LEDGERS

    def code_days_left(self, contract: str) -> Optional[float]:
        """Days until the contract's WASM code entry expires (shared by every
        contract deployed from the same code)."""
        key = xdr.LedgerKey(type=xdr.LedgerEntryType.CONTRACT_DATA, contract_data=xdr.LedgerKeyContractData(
            contract=Address(contract).to_xdr_sc_address(),
            key=xdr.SCVal(xdr.SCValType.SCV_LEDGER_KEY_CONTRACT_INSTANCE),
            durability=xdr.ContractDataDurability.PERSISTENT))
        inst = self.server.get_ledger_entries([key]).entries
        if not inst:
            return None
        h = xdr.LedgerEntryData.from_xdr(inst[0].xdr).contract_data.val.instance.executable.wasm_hash
        resp = self.server.get_ledger_entries([xdr.LedgerKey(type=xdr.LedgerEntryType.CONTRACT_CODE,
                                                             contract_code=xdr.LedgerKeyContractCode(hash=h))])
        if not resp.entries:
            return None
        return (resp.entries[0].live_until_ledger - resp.latest_ledger) / DAY_LEDGERS


def addr(a: Any) -> str:
    return getattr(a, "address", str(a))


# 22 Dec 2026: testnet's live contract storage passed its 7 GB target and rent rose about 340 times; nothing warned.
STATE_WARN = 0.9
# The keeper keeps code, waiting code and the token contracts a basket holds above 12 days; under 10 means renewal is failing
# and users are days from paying (the basket's code and the token contracts top themselves up under 6 days, on the user).
RENT_FLOOR_DAYS = 10.0


def state_size_from_entries(cost_xdr: str, window_xdr: str):
    """(live contract storage, target) in bytes, from the CONTRACT_LEDGER_COST_V0 and LIVE_SOROBAN_STATE_SIZE_WINDOW settings."""
    cost = xdr.LedgerEntryData.from_xdr(cost_xdr).config_setting.contract_ledger_cost
    window = xdr.LedgerEntryData.from_xdr(window_xdr).config_setting.live_soroban_state_size_window
    return int(window[-1].uint64), int(cost.soroban_state_target_size_bytes.int64)


def state_size(server):
    ids = (xdr.ConfigSettingID.CONFIG_SETTING_CONTRACT_LEDGER_COST_V0, xdr.ConfigSettingID.CONFIG_SETTING_LIVE_SOROBAN_STATE_SIZE_WINDOW)
    keys = [xdr.LedgerKey(type=xdr.LedgerEntryType.CONFIG_SETTING, config_setting=xdr.LedgerKeyConfigSetting(config_setting_id=i)) for i in ids]
    entries = server.get_ledger_entries(keys).entries
    return state_size_from_entries(entries[0].xdr, entries[1].xdr)


def check_state_size(label: str, live: int, target: int, warn: float = STATE_WARN) -> Finding:
    pct = live * 100 / target
    return Finding(f"state:{label}", live <= target * warn,
                   f"{label} contract storage {live / 1e9:.2f} GB, {pct:.0f}% of its {target / 1e9:.0f} GB target",
                   "Past the target, rent rises steeply for everyone on the network (testnet, 22 Dec 2026: about 340 times). Check "
                   "that the keeper is funded and its rent budget covers the code it keeps alive; expect sponsored deposits to cost "
                   "more than the relayer pays.")


def check_rent_floor(label: str, days: Optional[float], floor: float = RENT_FLOOR_DAYS) -> Finding:
    return Finding(f"rent-floor:{label}", days is not None and days >= floor,
                   f"{label}: {days:.1f} days of rent left" if days is not None else f"{label}: ARCHIVED or missing",
                   f"Under {floor:g} days the keeper's renewal is failing (it keeps these above 12). Read its 'rent-unaffordable' and "
                   "'rent-budget-used' lines; on testnet, `python testnet/vault_wasm.py prepay` pays code ahead by hand.")


def check_cap_revert(network: str, live: int, target: int, caps: Dict[str, int], normal: int) -> Finding:
    """The relayer's deposit/redeem caps were raised for testnet's rent spike (owner, 22 Dec 2026 ~23:00 IST): once the network's
    storage is back under its target, they go back."""
    raised = {fn: c for fn, c in caps.items() if c > normal}
    if not raised:
        return Finding("relayer-cap:revert", True, f"relayer deposit/redeem caps at their normal {normal / STROOPS:.2f} XLM or less")
    which = ", ".join(f"{fn} {c / STROOPS:g} XLM" for fn, c in sorted(raised.items()))
    if live < target:
        return Finding("relayer-cap:revert", False,
                       f"{network} rent is normal again: put the relayer deposit/redeem caps back to {normal / STROOPS:.2f} XLM",
                       f"Raised now: {which}. Storage {live / 1e9:.2f} GB of its {target / 1e9:.0f} GB target. Set RELAYER_FN_MAX_FEE "
                       "on Railway back to testnet/render_env.py's values, then check the app still reaches /api and /relayer.")
    return Finding("relayer-cap:revert", True, f"relayer caps raised for the rent spike ({which}); they go back once {network} storage is under its target")


def check_balance(r: Reader, label: str, account: str, min_xlm: float) -> Finding:
    bal = r.xlm_balance(account)
    key = f"balance:{label}"
    if bal is None:
        return Finding(key, False, f"{label} account {account[:8]}... does not exist")
    return Finding(key, bal >= min_xlm, f"{label} balance {bal:.2f} XLM (minimum {min_xlm:g})",
                   f"account {account}; below the minimum, sponsored / keeper transactions will stop.")


def check_token(r: Reader, label: str, account: str, asset: str, minimum: float) -> Finding:
    """Test money our services hand out or trade with: too little and new people are stuck at the first step."""
    held = int(r.read(asset, "balance", scval.to_address(account))) / 10 ** 7
    return Finding(f"token:{label}", held >= minimum, f"{label} holds {held:,.0f} (minimum {minimum:g})", f"Top up {account}.")


KEEPER_SMALLEST_TRADE = 2 * 10 ** 7


def check_mix(r: Reader, vault: str, sleeves: List[tuple], state: Dict, now: float, max_hours: float) -> Finding:
    """Is the basket getting to the mix people were promised? `sleeves`: (name, contract, target bps, allowed drift bps, held, price).
    Filling in steps is fine: the clock starts again each time the worst holding gets a full point closer."""
    worth = {}
    for name, c, _, _, held, price in sleeves:
        try:
            dec = int(r.read(c, "decimals")) if held else 7
        except Exception:  # a lending pool is not a token: booked in the vault's own currency
            dec = 7
        worth[name] = held * (price or 0) // 10 ** dec
    total, key, off = sum(worth.values()), f"mix:{vault}", state.setdefault("off_target", {})
    gaps = {n: abs(worth[n] * 10_000 // total - t) if total else 0 for n, _, t, _, _, _ in sleeves}
    # The keeper never trades less than $2: a smaller gap can't be closed and isn't worth an alarm.
    if all(gaps[n] <= band for n, _, _, band, _, _ in sleeves) or max(gaps.values()) * total < KEEPER_SMALLEST_TRADE * 10_000:
        off.pop(vault, None)
        return Finding(key, True, f"vault {vault[:8]}... is at its target mix")
    worst = max(gaps.values())
    since, best = off.get(vault, (now, worst))
    if worst <= best - 100:
        since, best = now, worst
    off[vault] = [since, best]
    hours = (now - since) / 3600
    mix = ", ".join(f"{n} {worth[n] * 100 / total:.0f}% (target {t / 100:g}%)" for n, _, t, _, _, _ in sleeves)
    return Finding(key, hours <= max_hours, f"vault {vault[:8]}... off its target mix, no progress for {hours:.0f} h: {mix}",
                   "The keeper can't trade: look at its log for the reason (usually a thin or drained market). Money is safe and can be withdrawn.")


def check_deposit_fee(r, label: str, vault: str, depositor: str, cap_stroops: int, warn: float = 0.5) -> Finding:
    """21 Dec 2026: rent on shared storage pushed a deposit's fee over what the relayer pays, and a person was refused before
    anything warned. Alarm at half the cap, while there is time to renew what has decayed."""
    fee = r.deposit_fee(vault, depositor)
    ok = fee <= cap_stroops * warn
    return Finding(f"fee:{label}", ok,
                   f"$1 into {label} costs {fee / STROOPS:.3f} XLM in network fees (we pay up to {cap_stroops / STROOPS:.2f})",
                   "" if ok else "Storage rent has built up on something every deposit touches. Find the entry the deposit "
                   "extends (its transaction's TTL changes) and have the keeper renew it; never raise the cap to hide it.")


def check_pool(r: Reader, label: str, pair: str, asset: str, usdc: str, oracle: str, max_bps: int) -> Finding:
    """One of our markets against the oracle: too far apart and no basket can buy there."""
    a, b = (int(x) for x in list(r.read(pair, "get_reserves"))[:2])
    cash, other = (a, b) if addr(r.read(pair, "token_0")) == usdc else (b, a)
    fair = r.read(oracle, "asset_price", scval.to_address(asset))
    if not cash or not other or not fair:
        return Finding(f"pool:{label}", False, f"{label} market is empty or has no fair price")
    price = cash * 10 ** 7 // other
    gap = abs(price - int(fair["price"])) * 10_000 // int(fair["price"])
    return Finding(f"pool:{label}", gap <= max_bps, f"{label} market is {gap / 100:.1f}% from fair value ({price / 1e7:.4f} against {int(fair['price']) / 1e7:.4f})",
                   "Baskets can't buy there until it is back within 0.5%.")


def check_vault(r: Reader, vault: str, state: Dict, now: float, claim_max_hours: float, ttl_min_days: float, off_target_hours: float = 1.0) -> List[Finding]:
    out: List[Finding] = []
    short = vault[:8] + "..."
    paused = bool(r.read(vault, "is_paused"))
    out.append(Finding(f"paused:{vault}", not paused, f"vault {short} is {'PAUSED' if paused else 'running'}",
                       "Deposits and rebalances are stopped until the pause authority unpauses."))
    cfg = r.read(vault, "get_config")
    oracle = addr(cfg["oracle_contract"])
    claims_seen = state.setdefault("claims_since", {})
    mix = []
    for s in r.read(vault, "get_sleeves"):
        raw = s["asset_id"]
        a, aid = addr(s["contract_address"]), raw.decode() if isinstance(raw, bytes) else str(raw)
        price = {"price": STROOPS}
        if int(s["current_balance"]) > 0 and int(s["sleeve_type"]) != 0:
            price = r.read(oracle, "asset_price", scval.to_address(a))
            out.append(Finding(f"price:{vault}:{aid}", price is not None,
                               f"{aid} in vault {short}: {'priced' if price else 'NO VALID PRICE'}",
                               "Deposits and normal redemptions halt while a funded sleeve is unpriced (frozen-sleeve "
                               "redemptions remain available). Check the oracle sources / circuit breaker."))
        mix.append((aid, a, int(s.get("target_weight_bps", 0)), int(s.get("band_bps", 0)) or 10_000, int(s["current_balance"]), int(price["price"]) if price else None))
        total = int(r.read(vault, "get_claim_total", scval.to_address(a)))
        ck = f"{vault}:{aid}"
        if total > 0:
            claims_seen.setdefault(ck, now)
        else:
            claims_seen.pop(ck, None)
        age_h = (now - claims_seen[ck]) / 3600 if total > 0 else 0
        out.append(Finding(f"claims:{ck}", age_h <= claim_max_hours,
                           f"{aid} claims in vault {short} open for {age_h:.0f} h" if total > 0 else f"no open {aid} claims",
                           f"{total} units owed to holders; the keeper settles them once {aid} is priced and cash is available."))
    if all(m[5] is not None for m in mix):  # an unpriced holding has its own alarm, and its share can't be worked out
        out.append(check_mix(r, vault, mix, state, now, off_target_hours))
    for label, c in [("vault", vault), ("policy", addr(cfg["policy_contract"])), ("oracle", oracle),
                     ("registry", addr(cfg["registry_contract"]))]:
        days = r.instance_days_left(c)
        out.append(Finding(f"rent:{c}", days is not None and days >= ttl_min_days,
                           f"{label} storage live for {days:.1f} more days" if days is not None else f"{label} storage ARCHIVED or missing",
                           "The keeper renews contract storage; if this drops, the keeper is not running."))
    code = r.code_days_left(vault)
    out.append(Finding(f"rent-code:{vault}", code is not None and code >= ttl_min_days,
                       f"vault code live for {code:.1f} more days" if code is not None else "vault code ARCHIVED or missing",
                       "The keeper renews the shared vault code; if this drops, renewal is failing."))
    return out


def check_relayer(url: str) -> Finding:
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            ok = json.loads(resp.read()).get("ok") is True
    except Exception as e:
        return Finding("relayer:health", False, f"relayer health check failed ({type(e).__name__})", url)
    return Finding("relayer:health", ok, "relayer is " + ("healthy" if ok else "unhealthy"), url)


def check_url(label: str, url: str, must_contain: str = "Constella") -> Finding:
    """The page a person opens: it must answer 200 and be our page, not a host's error page."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "constella-watchdog"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            ok = resp.status == 200 and must_contain in resp.read(200_000).decode("utf-8", "replace")
            why = "loads" if ok else "answers, but not with our page"
    except Exception as e:
        ok, why = False, f"does not load ({getattr(e, 'code', type(e).__name__)})"
    return Finding(f"url:{label}", ok, f"{label} {why}", url, confirm=3)

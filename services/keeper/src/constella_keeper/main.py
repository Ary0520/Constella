"""
Keeper loop. Per vault, per tick:
  1. skip unless this key is the vault's keeper and the vault is not paused;
  2. plan (pure) from live state; nothing to do while every sleeve is in band;
  3. pre-validate with the policy contract (read) - its verdict is logged;
  4. submit `rebalance`: simulated first (the vault re-checks its actual
     holdings), nothing is sent if the simulation fails;
  5. settle queued frozen-sleeve claims (`settle_claim` is permissionless
     and pays only the holder); a claim that cannot settle yet is retried.
Config (env): CONSTELLA_RPC_URL, CONSTELLA_NETWORK_PASSPHRASE, KEEPER_SECRET,
KEEPER_VAULTS (comma-separated), KEEPER_FACTORIES (comma-separated vault
factories whose index - vault_count / vault_at - lists users' own vaults;
step 3), KEEPER_INTERVAL_SECONDS (300), KEEPER_ONCE,
KEEPER_DRY_RUN, KEEPER_STATE_FILE, KEEPER_DEADLINE_SECONDS (300),
KEEPER_TTL_MIN_DAYS (35), KEEPER_TTL_EXTEND_DAYS (60) - above the contracts' own 29-day self-extension, KEEPER_SHARED_CONTRACTS and
KEEPER_SHARED_WASM (shared passkey entries renewed with the baskets), KEEPER_RENT_BUDGET_XLM_PER_DAY (500) and
KEEPER_RENT_RESERVE_XLM (50): what renewals may spend in a day, and the balance they never touch, KEEPER_PROBE_ACCOUNT (an
account holding a little USDC: a $1 deposit into each of KEEPER_PROBE_VAULTS, default the static vaults, is simulated to find the
shared entries it reads).

Storage rent (A1): contracts renew what a transaction touches; the keeper
renews whatever is idle - the vault / policy / oracle / registry instances
and their WASM code, the vault's policy records and open claims - when
fewer than KEEPER_TTL_MIN_DAYS remain. (User share balances are renewed by
use; an idle one that archives is restored automatically by the next
transaction that needs it, at a fee.)
"""
from __future__ import annotations

import json
import os
import sys
import time
from typing import Any, Callable, Dict, List, Optional

from stellar_sdk import Address, StrKey, scval, xdr

from constella_keeper.chain import (MAX_FOOTPRINT_FEE, Chain, ChainError, TooCostly, code_key, data_key, enum_key, instance_key, proposal_scval,
                                    scalar_addr)
from constella_keeper.planner import PlanError, plan, plan_raise_cash

EXCEEDS_REDEMPTION_CAPACITY = "Error(Contract, #8)"


def log(**kw) -> None:
    print(json.dumps(kw, default=str), flush=True)


def load_state(path: str) -> Dict:
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(path: str, state: Dict) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f)
    os.replace(tmp, path)


# The keeper's own limits (security review, 20 Dec 2026). A basket on a thin market is filled in many small trades, so a bug or a
# strange market must not be able to wear it down. Moving three quarters of a basket at the worst allowed price costs 0.375%; the
# vault itself stops at 0.5% a day.
MAX_TRADES_PER_HOUR = 6
MAX_LOSS_BPS_PER_DAY = 40


def held_back(book: List, now: float, total: int, cost: int) -> Optional[str]:
    """Why this basket must wait, or None. `book` is [[when, cost], ...] of its recent trades; a gain never makes room for a loss."""
    if sum(now - t < 3600 for t, _ in book) >= MAX_TRADES_PER_HOUR:
        return f"already {MAX_TRADES_PER_HOUR} trades in an hour; it goes on later"
    if sum(max(c, 0) for t, c in book if now - t < 86400) + max(cost, 0) > total * MAX_LOSS_BPS_PER_DAY // 10_000:
        return f"trading would cost more than {MAX_LOSS_BPS_PER_DAY / 100:g}% of the basket today"
    return None


def rebalance_vault(chain: Chain, vault: str, dry_run: bool, deadline_s: int, state: Optional[Dict] = None, now: Optional[float] = None) -> Dict:
    st = chain.vault_state(vault)
    if st["keeper"] != chain.keeper:
        return {"action": "skip", "reason": "this key is not the vault's keeper"}
    if st["paused"]:
        return {"action": "skip", "reason": "vault paused"}
    if st["policy_hash"] is None:
        return {"action": "skip", "reason": "no policy bound"}
    router = st["router"]

    def quote(a_in, a_out, amt):
        if not router:
            raise PlanError("no Soroswap router set on the vault")
        return chain.soroswap_quote(router, a_in, a_out, amt)

    try:
        p = plan(st["sleeves"], st["scale"], st["band_bps"], st["max_slippage_bps"], quote, cap_bps=st["cap_bps"],
                 bands=st["bands"], steps=st["steps"])
    except PlanError as e:
        return {"action": "refused", "reason": str(e), **({"short": [list(x) for x in e.short]} if e.short else {})}
    if p is None:
        return {"action": "none", "reason": "all sleeves within their bands"}
    deadline = chain.ledger_time() + deadline_s
    prop = proposal_scval(vault, st["policy_hash"], p, deadline, chain.keeper)
    verdict = chain.validate(st["policy"], vault, prop)
    if not verdict["is_valid"]:
        return {"action": "refused", "reason": f"policy rejected: code {verdict['code']} {verdict['message']}"}
    part = {"partial": p.trimmed, "short": [list(x) for x in p.short]} if p.trimmed else {}
    now, books = time.time() if now is None else now, (state if state is not None else {}).setdefault("trades", {})
    book = [e for e in books.get(vault, []) if now - e[0] < 86400]
    if why := held_back(book, now, p.total, p.cost):
        return {"action": "held-back", "reason": why}
    if dry_run:
        return {"action": "dry-run", "drift_bps": p.drift_bps, "operations": len(p.operations), **part}
    books[vault] = book + [[now, 0]]  # every attempt counts towards the hour; only a trade that happened costs the basket
    try:
        res = chain.submit(vault, "rebalance", prop)
    except ChainError as e:
        return {"action": "failed", "reason": str(e)}
    books[vault] = book + [[now, p.cost]]
    return {"action": "rebalanced", "drift_bps": p.drift_bps, "operations": len(p.operations), **res,
            "weights_after": p.weights_after, **part}


def settle_claims(chain: Chain, vault: str, state: Dict, dry_run: bool) -> list:
    vs = state.setdefault(vault, {"cursor": None, "claims": []})
    # First run: from the oldest ledger the RPC still retains (a fixed offset
    # fell outside the retention range on the first local-network run). After
    # that, the saved cursor. Claims older than the RPC's retention must be
    # added to the state file by the operator (the keeper must run at least
    # once per retention window).
    start = None if vs["cursor"] else chain.oldest_ledger()
    pairs, cursor = chain.claim_events(vault, start, vs["cursor"])
    known = {tuple(c) for c in vs["claims"]}
    for p in pairs:
        if p not in known:
            vs["claims"].append(list(p))
            known.add(p)
    if cursor:
        vs["cursor"] = cursor
    out, still = [], []
    for holder, asset in vs["claims"]:
        owed = int(chain.read(vault, "get_claim", scval.to_address(holder), scval.to_address(asset)))
        if owed <= 0:
            continue
        if dry_run:
            still.append([holder, asset]); out.append({"claim": holder, "asset": asset, "action": "dry-run"}); continue
        try:
            try:
                res = chain.submit(vault, "settle_claim", scval.to_address(holder), scval.to_address(asset))
            except ChainError as e:
                if EXCEEDS_REDEMPTION_CAPACITY not in str(e):
                    raise
                # A5: not enough cash - raise exactly what is missing through a
                # policy-validated rebalance, then settle.
                raised = raise_cash_for_claim(chain, vault, asset, owed)
                out.append({"claim": holder, "asset": asset, "action": "raised-cash", **raised})
                res = chain.submit(vault, "settle_claim", scval.to_address(holder), scval.to_address(asset))
            out.append({"claim": holder, "asset": asset, "action": "settled", **res})
        except (ChainError, PlanError) as e:  # still unpriced or no cash can be raised yet: retry next tick
            still.append([holder, asset])
            out.append({"claim": holder, "asset": asset, "action": "pending", "reason": str(e)[:200]})
    vs["claims"] = still
    return out


DAY_LEDGERS = 17_280
# Every Constella contract tops up its own storage when fewer than 29 days remain, and that rent lands on the
# user whose transaction triggers it (live 12 Dec 2026: 18.15 XLM to create a basket). The keeper renews first.
TTL_MIN_DAYS = 35
TTL_EXTEND_DAYS = 60
# Blend v2 tops a lending position up to 120 days whenever it is read with under 100 days left, and that rent lands on
# the reader: live 21 Dec 2026 a $1 deposit paid 0.174 XLM for it, because a deposit reads the basket's position to value
# the basket. The keeper keeps every Blend entry a basket reads above Blend's threshold.
BLEND_MIN_DAYS = 110
BLEND_EXTEND_DAYS = 130
LENDING = 4  # the vault's SleeveType::Lending: its address is the Blend pool


def holdings(chain: Chain, vault: str):
    """[(address, kind)] of a vault's holdings, or [] if they can't be read (the rest is still renewed)."""
    try:
        return [(str(getattr(s["contract_address"], "address", s["contract_address"])), int(s["sleeve_type"]))
                for s in chain.read(vault, "get_sleeves")]
    except Exception as e:
        log(action="rent-holdings-error", vault=vault, reason=f"{type(e).__name__}: {str(e)[:120]}")
        return []


def blend_keys(chain: Chain, vault: str):
    """The Blend entries a deposit or withdrawal reads for this vault: the pool, the vault's position, and the reserve of
    the vault's currency."""
    pools = [a for a, kind in holdings(chain, vault) if kind == LENDING]
    if not pools:
        return []
    cfg = chain.read(vault, "get_config")
    cash = scalar_addr(str(getattr(cfg["numeraire"], "address", cfg["numeraire"])))
    v = scalar_addr(vault)
    return [k for pool in pools for k in (instance_key(pool), data_key(pool, enum_key("Positions", v)),
                                          data_key(pool, enum_key("ResConfig", cash)), data_key(pool, enum_key("ResData", cash)))]


def rent_keys(chain: Chain, vault: str, state: Dict):
    cfg = chain.read(vault, "get_config")
    contracts = [vault] + [str(getattr(cfg[k], "address", cfg[k])) for k in ("policy_contract", "oracle_contract", "registry_contract")]
    policy = contracts[1]
    keys = [instance_key(c) for c in contracts]
    v = scalar_addr(vault)
    keys += [data_key(policy, enum_key(k, v)) for k in ("PolicyConfig", "SleeveTargets", "PendingUpdate", "NoticePeriod")]
    # 21 Dec 2026: entries every deposit and withdrawal writes, shared by all holders. Left alone they decayed to 13 days
    # and the next depositor paid to top them up (a $5 deposit cost 0.32 XLM, over the relayer's cap, and was refused).
    keys += [data_key(vault, enum_key("TotalSupply")), data_key(vault, enum_key("NavHistory"))]
    # the vault's own balance in each token it holds (a lending holding is a Blend position: blend_keys)
    keys += [data_key(t, enum_key("Balance", v)) for t, kind in holdings(chain, vault) if kind != LENDING]
    for holder, asset in state.get(vault, {}).get("claims", []):
        keys.append(data_key(vault, enum_key("Claim", scalar_addr(holder), scalar_addr(asset))))
    for holder, asset in state.get(vault, {}).get("owed", []):
        keys.append(data_key(vault, enum_key("OwedInKind", scalar_addr(holder), scalar_addr(asset))))
    return keys


def note_owed_in_kind(chain: Chain, vault: str, state: Dict) -> None:
    """Remember what the vault keeps for people who left in kind (step 19), so its storage is renewed until they collect it."""
    vs = state.setdefault(vault, {"cursor": None, "claims": []})
    pairs, cursor = chain.in_kind_events(vault, None if vs.get("in_kind_cursor") else chain.oldest_ledger(), vs.get("in_kind_cursor"))
    known = {tuple(p) for p in vs.get("owed", [])} | set(pairs)
    vs["owed"] = [list(p) for p in sorted(known)
                  if int(chain.read(vault, "get_owed_in_kind", scval.to_address(p[0]), scval.to_address(p[1]))) > 0] if known else []
    if cursor:
        vs["in_kind_cursor"] = cursor


def shared_from_env(env) -> tuple:
    """KEEPER_SHARED_CONTRACTS (contract ids) and KEEPER_SHARED_WASM (hex wasm hashes): ledger entries every
    passkey transaction touches but no vault references (WebAuthn verifier, smart-account code, ...)."""
    contracts = [c.strip() for c in env.get("KEEPER_SHARED_CONTRACTS", "").split(",") if c.strip()]
    wasm = [bytes.fromhex(h.strip()) for h in env.get("KEEPER_SHARED_WASM", "").split(",") if h.strip()]
    return contracts, wasm


# One transaction per this many entries: a footprint has a size limit, and one bad entry must not stop the rest.
RENEW_BATCH = 20
# 21 Dec 2026: the 89.7 KB basket code from 6.9 to 60 days cost 427 XLM on testnet; with two more code entries in the same
# transaction it priced above the largest fee a transaction can carry and every renewal failed. Code goes one per transaction,
# and an extension that would cost more than this is cut down to what fits (the rest comes next round).
MAX_RENEW_FEE_XLM = MAX_FOOTPRINT_FEE / 10_000_000


# 22 Dec 2026: testnet's rent rose ~340x and not even the keeper's minimum renewal of the basket code (to 35 days) fit in one
# transaction, so it gave up and the code decayed under the basket's own 6-day top-up. A step short of the minimum is still a
# step away from that threshold: an hour is the smallest worth a transaction.
MIN_STEP_LEDGERS = 720


def _extend_as_far_as_fits(ext, key, lo: int, hi: int, floor: int = 0) -> int:
    """The furthest target in [lo, hi] ledgers one transaction can pay for, by halving. If not even `lo` fits, the furthest
    step above `floor` (the ledgers the entry has left) that fits, at least an hour; 0 if nothing fits. `ext(keys, to)` pays."""
    def fits(to: int) -> bool:
        try:
            ext([key], to)
            return True
        except TooCostly:
            return False
    if fits(hi):
        return hi
    if fits(lo):
        best = lo
    elif floor > 0 and lo - floor > MIN_STEP_LEDGERS and fits(floor + MIN_STEP_LEDGERS):
        best, hi = floor + MIN_STEP_LEDGERS, lo
    else:
        return 0
    for _ in range(10):
        mid = (best + hi) // 2
        if mid <= best:
            break
        if fits(mid):
            best = mid
        else:
            hi = mid
    return best


# 22 Dec 2026: nothing bounded what the keeper spends on rent. A day's budget (KEEPER_RENT_BUDGET_XLM_PER_DAY) and a reserve
# it never spends into (KEEPER_RENT_RESERVE_XLM), so a rent spike cannot drain the account it trades and settles claims with.
# On mainnet a day's renewals cost a few XLM; testnet sets its own budget while its rent is high.
RENT_BUDGET_XLM_PER_DAY = 500
RENT_RESERVE_XLM = 50
# Less room than this and today's budget counts as used (a budget spent in halving steps never reaches exactly zero).
MIN_RENT_FEE = 10_000_000


class OutOfBudget(TooCostly):
    """Today's rent budget, or the keeper's balance above its reserve, is used up; nothing was sent."""


class RentBudget:
    def __init__(self, book: List, now: float, per_day_xlm: float, balance_xlm: Optional[float], reserve_xlm: float):
        book[:] = [e for e in book if now - e[0] < 86400]  # [[time, xlm], ...] kept in the keeper's state
        self.book, self.now, self.per_day, self.balance, self.reserve = book, now, per_day_xlm, balance_xlm, reserve_xlm

    def spent(self) -> float:
        return sum(x for _, x in self.book)

    def max_fee(self) -> int:
        """Stroops the next renewal may cost: one transaction's own limit, today's budget, and the balance above the reserve."""
        room = self.per_day - self.spent()
        if self.balance is not None:
            room = min(room, self.balance - self.reserve)
        fee = min(MAX_FOOTPRINT_FEE, int(room * 10_000_000))
        return fee if fee >= MIN_RENT_FEE else 0

    def spend(self, stroops: int) -> None:
        self.book.append([self.now, stroops / 10_000_000])
        if self.balance is not None:
            self.balance -= stroops / 10_000_000


def budget_from_env(env, state: Dict, now: float, balance_xlm: Optional[float]) -> RentBudget:
    return RentBudget(state.setdefault("rent_spend", []), now, float(env.get("KEEPER_RENT_BUDGET_XLM_PER_DAY", RENT_BUDGET_XLM_PER_DAY)),
                      balance_xlm, float(env.get("KEEPER_RENT_RESERVE_XLM", RENT_RESERVE_XLM)))


def describe(k: str) -> str:
    """A ledger key in a log line: 'code 26fbd1e4' or 'CDE52J3M instance'."""
    key = xdr.LedgerKey.from_xdr(k)
    if key.type == xdr.LedgerEntryType.CONTRACT_CODE:
        return "code " + key.contract_code.hash.hash.hex()[:8]
    if key.type != xdr.LedgerEntryType.CONTRACT_DATA:
        return key.type.name
    try:
        cid = Address.from_xdr_sc_address(key.contract_data.contract).address
    except Exception:
        cid = "?"
    inner = key.contract_data.key
    what = "instance" if inner.type == xdr.SCValType.SCV_LEDGER_KEY_CONTRACT_INSTANCE else str(scval.to_native(inner))[:40]
    return f"{cid[:8]} {what}"


def renew_keys(chain: Chain, found: Dict[str, Any], latest: int, min_days: int, extend_days: int, budget: Optional[RentBudget] = None,
               tiers: Optional[Dict[str, tuple]] = None) -> Dict:
    """Restore what has expired, then extend everything below its minimum, most urgent first, in batches that fail on their
    own. `tiers` gives some keys their own (min_days, extend_days); `budget` bounds what is spent."""
    tier = lambda k: (tiers or {}).get(k, (min_days, extend_days))
    dead = [k for k, (until, _) in found.items() if (until or 0) < latest]
    low = [k for k, (until, _) in found.items() if latest <= (until or 0) < latest + tier(k)[0] * DAY_LEDGERS]
    out = {"due": len(dead) + len(low), "restored": 0, "failed": 0}
    parse = lambda ks: [xdr.LedgerKey.from_xdr(k) for k in ks]

    def paid(send, keys, *args):
        """One footprint transaction, within one transaction's limit and, if set, today's budget and the reserve; booked."""
        if budget is None:
            return send(keys, *args)
        fee = budget.max_fee()
        if fee <= 0:
            raise OutOfBudget("today's rent budget is used")
        res = send(keys, *args, max_fee=fee)
        budget.spend(int(res.get("fee", fee)))
        return res

    for k in dead:  # one by one: restoring is rare and can be expensive
        try:
            paid(chain.restore, parse([k]))
            out["restored"] += 1
            low.append(k)
        except TooCostly as e:  # review, 22 Dec 2026: restores obey the same limits as renewals
            out["deferred"] = out.get("deferred", 0) + 1
            log(action="rent-restore-deferred", entry=describe(k), reason=str(e)[:200])
        except Exception as e:
            out["failed"] += 1
            log(action="restore-error", reason=f"{type(e).__name__}: {str(e)[:200]}")
    left = {k: max(0, (found[k][0] or 0) - latest) for k in low}
    is_code = lambda k: xdr.LedgerKey.from_xdr(k).type == xdr.LedgerEntryType.CONTRACT_CODE
    batches = [[k] for k in low if is_code(k)]
    for t in dict.fromkeys(tier(k) for k in low if not is_code(k)):
        rest = sorted((k for k in low if not is_code(k) and tier(k) == t), key=lambda k: left[k])
        batches += [rest[i:i + RENEW_BATCH] for i in range(0, len(rest), RENEW_BATCH)]
    batches.sort(key=lambda b: min(left[k] for k in b))  # what runs out first is renewed first

    ext = lambda keys, to: paid(chain.extend, keys, to)

    for i, batch in enumerate(batches):
        if budget is not None and budget.max_fee() <= 0:
            out["deferred"] = out.get("deferred", 0) + sum(len(b) for b in batches[i:])
            log(action="rent-budget-used", spent_today_xlm=round(budget.spent(), 2), per_day_xlm=budget.per_day,
                deferred=out["deferred"], first=describe(batch[0]))
            break
        lo, hi = (d * DAY_LEDGERS for d in tier(batch[0]))
        try:
            out.update(ext(parse(batch), hi))
        except TooCostly:
            for k in batch:   # one at a time, each as far as one transaction allows
                try:
                    got = _extend_as_far_as_fits(ext, xdr.LedgerKey.from_xdr(k), lo, hi, left[k])
                except Exception as e:  # review, 22 Dec 2026: one rejected send must not stop the rest of the pass
                    out["failed"] += 1
                    log(action="extend-error", entry=describe(k), reason=f"{type(e).__name__}: {str(e)[:200]}")
                    continue
                if got == 0 and budget is not None and budget.max_fee() <= 0:
                    out["deferred"] = out.get("deferred", 0) + 1
                elif got == 0:
                    out["failed"] += 1
                    log(action="rent-unaffordable", entry=describe(k), days_left=round(left[k] / DAY_LEDGERS, 2),
                        reason=f"not even an hour more fits in one transaction "
                               f"({(budget.max_fee() if budget else MAX_FOOTPRINT_FEE) / 10_000_000:.0f} XLM at most)")
                elif got < lo:
                    out["stepped"] = out.get("stepped", 0) + 1
                    log(action="rent-stepped", entry=describe(k), days_left=round(got / DAY_LEDGERS, 2), wanted=lo // DAY_LEDGERS)
                elif got < hi:
                    out["shortened"] = out.get("shortened", 0) + 1
        except Exception as e:
            out["failed"] += len(batch)
            log(action="extend-error", reason=f"{type(e).__name__}: {str(e)[:200]}")
    return out


def renew_accounts(chain: Chain, account_factory: str, vault_factories, vaults, usdc: str, state: Dict, min_days: int, extend_days: int,
                   dry_run: bool, budget: Optional[RentBudget] = None) -> Dict:
    """Every passkey account we created: its contract and its USDC balance (live 19 Dec 2026: an idle account expired after
    30 days, and restoring it cost more than the relayer may pay, so its owner was locked out)."""
    st = state.setdefault("accounts", {"cursor": None, "known": [], "owners_checked": []})
    seen = set(st["known"])
    new, cursor = chain.account_events(account_factory, None if st["cursor"] else chain.oldest_ledger(), st["cursor"])
    st["cursor"] = cursor or st["cursor"]
    # Accounts older than the events the network keeps: find them through the baskets they own.
    for v in [v for v in vaults if v not in st["owners_checked"]]:
        for f in vault_factories:
            try:
                owner = chain.read(f, "vault_creator", scval.to_address(v))
            except Exception:
                continue
            if owner is not None:
                new.append(getattr(owner, "address", str(owner)))
                break
        st["owners_checked"].append(v)
    for a in new:
        if a.startswith("C") and a not in seen:
            seen.add(a)
            st["known"].append(a)
    keys = [k for a in st["known"] for k in (instance_key(a), data_key(usdc, enum_key("Balance", scalar_addr(a))))]
    found, latest = chain.live_until(keys) if keys else {}, chain.latest_ledger()
    out = {"action": "account-rent", "accounts": len(st["known"])}
    if dry_run:
        return out
    return {**out, **renew_keys(chain, found, latest, min_days, extend_days, budget=budget)}


# 22 Dec 2026: shared things other contracts top up on the user's account. The test-token contracts (built in, no code of their
# own) top their instance up to 7 days when used with under 6; a deposit also reads price entries of other contracts (RedStone's
# CETES at 2.1 days). Kept above 12 days: past the 6-day rules, and the watchdog's 10-day alarm then means renewal is failing.
TOUCHED_MIN_DAYS = 12
TOUCHED_EXTEND_DAYS = 30
# What a deposit reads, found by simulating one (KEEPER_PROBE_ACCOUNT holds a little of the basket's currency; nothing is sent).
PROBE_EVERY_S = 6 * 3600
PROBE_AMOUNT = 10_000_000
WAITING_CODE_EVERY_S = 3600


def shared_in_footprint(keys, probe: str) -> List[xdr.LedgerKey]:
    """The entries of a deposit's footprint that every holder shares: persistent contract data and code, minus anything of the
    probe's own (its balance, its signature nonce) and classic entries (accounts, trust lines: no rent)."""
    mine = StrKey.decode_ed25519_public_key(probe)
    out = []
    for k in keys:
        if k.type == xdr.LedgerEntryType.CONTRACT_CODE:
            out.append(k)
        elif (k.type == xdr.LedgerEntryType.CONTRACT_DATA and k.contract_data.durability == xdr.ContractDataDurability.PERSISTENT
              and mine not in k.contract_data.key.to_xdr_bytes()):
            out.append(k)
    return out


def probe_keys(chain: Chain, probe: Optional[str], vaults, state: Dict, now: float) -> List[str]:
    """Every shared entry a $1 deposit into each of `vaults` reads, re-simulated every PROBE_EVERY_S; a failed simulation keeps
    the last answer."""
    if not probe:
        return []
    cache = state.setdefault("probe", {})
    out: List[str] = []
    for v in vaults:
        c = cache.get(v)
        if c is None or now - c.get("at", 0) >= PROBE_EVERY_S:
            try:
                keys = [k.to_xdr() for k in shared_in_footprint(chain.deposit_footprint(v, probe), probe)]
                c = cache[v] = {"at": now, "keys": keys}
            except Exception as e:
                log(action="rent-probe-error", vault=v, reason=f"{type(e).__name__}: {str(e)[:160]}")
        out += (c or {}).get("keys", [])
    return list(dict.fromkeys(out))


def waiting_code(chain: Chain, upgradable, factories, state: Dict, now: float) -> List[bytes]:
    """Code that is not in use yet but will be: a shared basket's pending upgrade, a factory's pending code and the code it
    deploys for new baskets or accounts (22 Dec 2026: the new basket code went live with 4.6 days of rent). Looked up hourly."""
    if not upgradable and not factories:
        return []
    c = state.get("waiting_code")
    if c and now - c.get("at", 0) < WAITING_CODE_EVERY_S:
        return [bytes.fromhex(h) for h in c["hashes"]]
    found: List[bytes] = []
    pick = lambda r, field: bytes(r[field]) if isinstance(r, dict) and r.get(field) is not None else None
    try:
        for v in upgradable:
            found.append(pick(chain.try_read(v, "get_pending_upgrade"), "wasm_hash"))
        for f in factories:
            found.append(pick(chain.try_read(f, "get_pending_vault_wasm"), "wasm_hash"))
            found.append(pick(chain.try_read(f, "get_pending_account_wasm"), "wasm_hash"))
            settings = chain.try_read(f, "get_settings")
            found += [pick(settings, "vault_wasm_hash"), pick(settings, "account_wasm_hash")]
    except Exception as e:  # the network, not the answer: keep the last list and look again next round
        log(action="waiting-code-error", reason=f"{type(e).__name__}: {str(e)[:160]}")
        return [bytes.fromhex(h) for h in (c or {}).get("hashes", [])]
    hashes = list(dict.fromkeys(h for h in found if h))
    state["waiting_code"] = {"at": now, "hashes": [h.hex() for h in hashes]}
    return hashes


def renew_storage(chain: Chain, vaults, state: Dict, min_days: int, extend_days: int, dry_run: bool,
                  shared_contracts=(), shared_wasm=(), upgradable=(), factories=(), probe: Optional[str] = None, probe_vaults=(),
                  budget: Optional[RentBudget] = None, now: Optional[float] = None) -> Dict:
    now = time.time() if now is None else now
    # Vaults share entries (tokens, registry, code): the RPC rejects a request
    # naming a key twice, so every key appears once (found live 1 Dec 2026).
    uniq: Dict[str, xdr.LedgerKey] = {}
    touched: Dict[str, xdr.LedgerKey] = {}
    for v in vaults:
        mine = scalar_addr(v).to_xdr()
        for k in rent_keys(chain, v, state):
            uniq.setdefault(k.to_xdr(), k)
            # the vault's balance in a token: that token contract's instance is touched by every deposit too
            inner = k.contract_data.key if k.type == xdr.LedgerEntryType.CONTRACT_DATA else None
            if inner is not None and inner.type == xdr.SCValType.SCV_VEC and inner.vec and len(inner.vec.sc_vec) == 2 \
                    and inner.vec.sc_vec[0] == scval.to_symbol("Balance") and inner.vec.sc_vec[1].to_xdr() == mine:
                t = instance_key(StrKey.encode_contract(k.contract_data.contract.contract_id.contract_id.hash))
                touched.setdefault(t.to_xdr(), t)
    # Shared passkey entries (found live 4 Dec 2026): renewed in the same pass.
    shared = {instance_key(c).to_xdr() for c in shared_contracts}
    for c in shared_contracts:
        uniq.setdefault(instance_key(c).to_xdr(), instance_key(c))
    keys = list(uniq.values())
    found = chain.live_until(keys)
    codes = set()
    for k, (_, x) in found.items():
        if xdr.LedgerKey.from_xdr(k).contract_data.key.type == xdr.SCValType.SCV_LEDGER_KEY_CONTRACT_INSTANCE:
            h = chain.wasm_hash(x)
            if h:  # a built-in token contract has no code of its own
                codes.add(h)
    codes |= set(shared_wasm)
    waiting = waiting_code(chain, upgradable, factories, state, now)
    codes |= set(waiting)
    shared |= {code_key(h).to_xdr() for h in shared_wasm}
    code_keys = list({ck.to_xdr(): ck for ck in (code_key(h) for h in codes)}.values())
    found.update(chain.live_until(code_keys))
    latest = chain.latest_ledger()
    due = [k for k, (until, _) in found.items() if (until or 0) - latest < min_days * DAY_LEDGERS]
    missing = len({k.to_xdr() for k in keys}) - len([k for k in found if k not in {c.to_xdr() for c in code_keys}])
    result = {"action": "rent", "checked": len(found), "due": len(due), "absent": missing,
              "shared": len([k for k in found if k in shared]), "waiting_code": len(waiting)}
    # Blend's own rule needs a longer horizon (see BLEND_MIN_DAYS).
    blend: Dict[str, xdr.LedgerKey] = {}
    for v in vaults:
        try:
            for k in blend_keys(chain, v):
                blend.setdefault(k.to_xdr(), k)
        except Exception as e:
            log(action="rent-blend-error", vault=v, reason=f"{type(e).__name__}: {str(e)[:120]}")
    bfound = chain.live_until(list(blend.values())) if blend else {}
    bdue = [k for k, (until, _) in bfound.items() if (until or 0) - latest < BLEND_MIN_DAYS * DAY_LEDGERS]
    result["blend_due"] = len(bdue)
    # What other contracts top up on the user's account: the tokens' instances and what a deposit reads (TOUCHED_MIN_DAYS).
    for x in probe_keys(chain, probe, probe_vaults, state, now):
        touched.setdefault(x, xdr.LedgerKey.from_xdr(x))
    for x in list(touched):
        if x in found or x in bfound:  # already kept on a longer rule
            del touched[x]
    tfound = chain.live_until(list(touched.values())) if touched else {}
    tdue = [k for k, (until, _) in tfound.items() if (until or 0) - latest < TOUCHED_MIN_DAYS * DAY_LEDGERS]
    result["touched_due"] = len(tdue)
    if (due or bdue or tdue) and not dry_run:
        tiers = {**{k: (BLEND_MIN_DAYS, BLEND_EXTEND_DAYS) for k in bdue}, **{k: (TOUCHED_MIN_DAYS, TOUCHED_EXTEND_DAYS) for k in tdue}}
        todo = {**{k: found[k] for k in due}, **{k: bfound[k] for k in bdue}, **{k: tfound[k] for k in tdue}}
        done = renew_keys(chain, todo, latest, min_days, extend_days, budget=budget, tiers=tiers)
        result.update({k: v for k, v in done.items() if k != "due"})
    return result


def raise_cash_for_claim(chain: Chain, vault: str, asset: str, owed: int) -> Dict:
    st = chain.vault_state(vault)
    by = {s.address: s for s in st["sleeves"]}
    claim_asset, hub = by.get(asset), next(s for s in st["sleeves"] if s.is_cash)
    if claim_asset is None or claim_asset.price is None:
        raise PlanError("claim asset not priced")
    # Settlement pays units x conservative price; 1 % headroom for price moves.
    owed_value = owed * claim_asset.price // 10 ** claim_asset.decimals
    need = owed_value * 101 // 100 - hub.held
    router = st["router"]
    p = plan_raise_cash(st["sleeves"], st["scale"], st["max_slippage_bps"],
                        lambda a, b, amt: chain.soroswap_quote(router, a, b, amt), need, prefer=asset)
    prop = proposal_scval(vault, st["policy_hash"], p, chain.ledger_time() + 300, chain.keeper)
    verdict = chain.validate(st["policy"], vault, prop)
    if not verdict["is_valid"]:
        raise PlanError(f"policy rejected raising cash: code {verdict['code']} {verdict['message']}")
    return {"raised_at_least": need, **chain.submit(vault, "rebalance", prop)}


def discover_vaults(read: Callable[..., Any], static: List[str], factories: List[str], state: Dict) -> List[str]:
    """Step 3: the static vaults, then every vault in each factory's
    append-only index. Seen vaults are remembered in `state`, so each tick
    reads only `vault_count` plus the new entries; a factory that cannot be
    read keeps its known vaults. (The keeper still acts only on vaults whose
    keeper it is - see rebalance_vault.)"""
    known = state.setdefault("factory_vaults", {})
    for f in factories:
        seen = known.setdefault(f, [])
        try:
            n = int(read(f, "vault_count"))
            for i in range(len(seen), n):
                v = read(f, "vault_at", scval.to_uint32(i))
                if v is None:
                    break
                seen.append(getattr(v, "address", str(v)))
        except Exception as e:
            log(action="discover-error", factory=f, reason=f"{type(e).__name__}: {str(e)[:200]}")
    out: List[str] = []
    for v in list(static) + [v for f in factories for v in known.get(f, [])]:
        if v not in out:
            out.append(v)
    return out


def tick(chain: Chain, vaults, state: Dict, dry_run: bool, deadline_s: int,
         ttl_min_days: int = TTL_MIN_DAYS, ttl_extend_days: int = TTL_EXTEND_DAYS, shared=((), ()), accounts=None, helper=None,
         rent: Optional[Dict] = None) -> None:
    """`rent` (optional): {"budget": RentBudget, "upgradable": shared baskets, "factories": factories whose next code is
    renewed, "probe": an account holding a little USDC, "probe_vaults": baskets whose deposit is simulated}."""
    rent = rent or {}
    short = []  # trades our test market could not take in full
    for v in vaults:
        try:
            out = rebalance_vault(chain, v, dry_run, deadline_s, state)
            short += out.get("short", [])
            log(vault=v, **out)
        except Exception as e:  # one vault's failure never stops the others
            log(vault=v, action="error", reason=f"{type(e).__name__}: {str(e)[:300]}")
        try:
            for c in settle_claims(chain, v, state, dry_run):
                log(vault=v, **c)
        except Exception as e:
            log(vault=v, action="claims-error", reason=f"{type(e).__name__}: {str(e)[:300]}")
        try:
            note_owed_in_kind(chain, v, state)
        except Exception as e:
            log(vault=v, action="owed-error", reason=f"{type(e).__name__}: {str(e)[:300]}")
    if helper and short:
        try:
            for done in helper(short, state, dry_run):
                log(action="test-market", **done)
        except Exception as e:
            log(action="test-market-error", reason=f"{type(e).__name__}: {str(e)[:300]}")
    try:
        log(**renew_storage(chain, vaults, state, ttl_min_days, ttl_extend_days, dry_run, *shared, upgradable=rent.get("upgradable", ()),
                            factories=rent.get("factories", ()), probe=rent.get("probe"), probe_vaults=rent.get("probe_vaults", ()),
                            budget=rent.get("budget")))
    except Exception as e:
        log(action="rent-error", reason=f"{type(e).__name__}: {str(e)[:300]}")
    if accounts:
        try:
            log(**renew_accounts(chain, accounts["factory"], accounts["vault_factories"], vaults, accounts["usdc"], state, ttl_min_days, ttl_extend_days, dry_run,
                                 budget=rent.get("budget")))
        except Exception as e:
            log(action="account-rent-error", reason=f"{type(e).__name__}: {str(e)[:300]}")


def cli() -> None:
    env = os.environ
    for k in ("CONSTELLA_RPC_URL", "CONSTELLA_NETWORK_PASSPHRASE", "KEEPER_SECRET"):
        if not env.get(k):
            sys.exit(f"missing {k}")
    if not env.get("KEEPER_VAULTS") and not env.get("KEEPER_FACTORIES"):
        sys.exit("missing KEEPER_VAULTS and KEEPER_FACTORIES")
    chain = Chain(env["CONSTELLA_RPC_URL"], env["CONSTELLA_NETWORK_PASSPHRASE"], env["KEEPER_SECRET"])
    vaults = [v.strip() for v in env.get("KEEPER_VAULTS", "").split(",") if v.strip()]
    factories = [f.strip() for f in env.get("KEEPER_FACTORIES", "").split(",") if f.strip()]
    state_file = env.get("KEEPER_STATE_FILE", "keeper_state.json")
    dry = env.get("KEEPER_DRY_RUN") == "1"
    deadline_s = int(env.get("KEEPER_DEADLINE_SECONDS", "300"))
    interval = int(env.get("KEEPER_INTERVAL_SECONDS", "300"))
    # A5: one keeper process per key on a host (two would race on the account
    # sequence). Across hosts: run exactly one keeper per key.
    import fcntl
    lock = open(env.get("KEEPER_LOCK_FILE", state_file + ".lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("another keeper process holds the lock")
    helper = None
    if env.get("TEST_MARKET_SECRET"):  # testnet only (it refuses any other network)
        from constella_keeper.test_market import TestMarket, markets_from_env
        helper = TestMarket(env["CONSTELLA_RPC_URL"], env["CONSTELLA_NETWORK_PASSPHRASE"], env["TEST_MARKET_SECRET"], markets_from_env(env),
                            env["KEEPER_USDC"], env["TEST_MARKET_ROUTER"])
    log(action="start", keeper=chain.keeper, vaults=vaults, factories=factories, dry_run=dry)
    while True:
        state = load_state(state_file)
        try:
            balance = chain.balance_xlm()
        except Exception as e:  # unreadable for a moment: today's budget still binds
            balance = None
            log(action="balance-error", reason=f"{type(e).__name__}: {str(e)[:120]}")
        rent = {"budget": budget_from_env(env, state, time.time(), balance), "upgradable": vaults,
                "factories": factories + ([env["KEEPER_ACCOUNT_FACTORY"]] if env.get("KEEPER_ACCOUNT_FACTORY") else []),
                "probe": env.get("KEEPER_PROBE_ACCOUNT") or None,
                "probe_vaults": [x.strip() for x in env.get("KEEPER_PROBE_VAULTS", "").split(",") if x.strip()] or vaults}
        tick(chain, discover_vaults(chain.read, vaults, factories, state), state, dry, deadline_s, int(env.get("KEEPER_TTL_MIN_DAYS", TTL_MIN_DAYS)),
             int(env.get("KEEPER_TTL_EXTEND_DAYS", TTL_EXTEND_DAYS)), shared_from_env(env),
             {"factory": env["KEEPER_ACCOUNT_FACTORY"], "vault_factories": factories, "usdc": env["KEEPER_USDC"]}
             if env.get("KEEPER_ACCOUNT_FACTORY") and env.get("KEEPER_USDC") else None, helper, rent)
        save_state(state_file, state)
        if env.get("KEEPER_ONCE") == "1":
            return
        time.sleep(interval)

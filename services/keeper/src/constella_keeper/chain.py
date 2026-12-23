"""Soroban reads (simulation only) and the keeper's submissions."""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Sequence

from stellar_sdk import Address, Keypair, SorobanDataBuilder, SorobanServer, TransactionBuilder, scval, xdr
from stellar_sdk.soroban_rpc import EventFilter, EventFilterType, GetTransactionStatus, SendTransactionStatus

from constella_keeper.planner import Plan, Sleeve

SOROSWAP = 1
CASH_STABLE = 0


class ChainError(RuntimeError):
    pass


class TooCostly(ChainError):
    """A footprint operation priced above what one transaction may spend; nothing was sent."""


# A transaction's fee is a u32 of stroops (at most about 429 XLM); keep a margin and a sane spending cap per renewal.
MAX_FOOTPRINT_FEE = 250 * 10_000_000


def struct(fields: Dict[str, xdr.SCVal]) -> xdr.SCVal:
    """A #[contracttype] struct: a map with symbol keys in sorted order."""
    return scval.to_map({scval.to_symbol(k): fields[k] for k in sorted(fields)})


def addr(a: Any) -> str:
    return getattr(a, "address", str(a))


def proposal_scval(vault: str, policy_hash: bytes, plan: Plan, deadline: int, keeper: str) -> xdr.SCVal:
    ops = [struct({
        "asset_in": scval.to_address(t.asset_in), "asset_out": scval.to_address(t.asset_out),
        "amount_in": scval.to_int128(t.amount_in), "min_amount_out": scval.to_int128(t.min_amount_out),
        "route": scval.to_uint32(t.route),
    }) for t in plan.operations]
    weights = [scval.to_vec([scval.to_symbol(a), scval.to_uint32(w)]) for a, w in plan.weights_after]
    return struct({
        "vault": scval.to_address(vault), "policy_hash": scval.to_bytes(policy_hash),
        "operations": scval.to_vec(ops), "weights_after": scval.to_vec(weights),
        "deadline": scval.to_uint64(deadline), "proposer": scval.to_address(keeper),
    })


class Chain:
    def __init__(self, rpc_url: str, passphrase: str, keeper_secret: str, timeout_s: int = 60):
        self.server = SorobanServer(rpc_url)
        self.passphrase = passphrase
        self.kp = Keypair.from_secret(keeper_secret)
        self.keeper = self.kp.public_key
        self.timeout_s = timeout_s

    # ---------------------------------------------------------------- reads
    def _tx(self, contract: str, fn: str, args: Sequence[xdr.SCVal]):
        acct = self.server.load_account(self.keeper)
        return (TransactionBuilder(acct, self.passphrase, base_fee=100)
                .append_invoke_contract_function_op(contract, fn, list(args)).set_timeout(60).build())

    def read(self, contract: str, fn: str, *args: xdr.SCVal) -> Any:
        sim = self.server.simulate_transaction(self._tx(contract, fn, args))
        if sim.error:
            raise ChainError(f"{fn}: {sim.error[:300]}")
        return scval.to_native(xdr.SCVal.from_xdr(sim.results[0].xdr))

    def try_read(self, contract: str, fn: str, *args: xdr.SCVal) -> Optional[Any]:
        try:
            return self.read(contract, fn, *args)
        except ChainError:
            return None

    def latest_ledger(self) -> int:
        return self.server.get_latest_ledger().sequence

    def oldest_ledger(self) -> int:
        """Oldest ledger the RPC still serves events for (its retention window)."""
        return int(self.server.get_health().oldest_ledger)

    def ledger_time(self) -> int:
        # Close time of the latest ledger, from the RPC (never the local clock).
        info = self.server.get_latest_ledger()
        meta = getattr(info, "close_time", None)
        return int(meta) if meta else int(time.time())

    def vault_state(self, vault: str) -> Dict[str, Any]:
        cfg = self.read(vault, "get_config")
        oracle, policy = addr(cfg["oracle_contract"]), addr(cfg["policy_contract"])
        scale = 10 ** int(self.read(vault, "decimals"))
        pcfg = self.read(policy, "get_policy_config", scalar_addr(vault))
        if pcfg is None:
            raise ChainError("no policy bound")
        sleeves: List[Sleeve] = []
        for s in self.read(vault, "get_sleeves"):
            a = addr(s["contract_address"])
            is_cash = int(s["sleeve_type"]) == CASH_STABLE
            blend = self.try_read(oracle, "blend_position", scalar_addr(a))
            booked = int(s["current_balance"])
            if blend:  # bTokens: the vault reads them from the pool; booked is the upper bound
                held = booked
                dec_token = addr(blend["underlying"])
            else:
                real = int(self.read(a, "balance", scalar_addr(vault)))
                held = min(booked, real)
                dec_token = a
            px = self.try_read(oracle, "asset_price", scalar_addr(a))
            sleeves.append(Sleeve(
                asset_id=str(s["asset_id"].decode() if isinstance(s["asset_id"], bytes) else s["asset_id"]),
                address=a, target_bps=int(s["target_weight_bps"]), band_bps=int(s["band_bps"]), held=held,
                price=int(px["price"]) if px else None, is_cash=is_cash, is_blend=bool(blend),
                decimals=int(self.read(dec_token, "decimals")),
            ))
        # The signed band of each holding: any rebalance must end inside them, so a smaller trade may not be allowed.
        bands = {t["asset_id"].decode() if isinstance(t["asset_id"], bytes) else str(t["asset_id"]): (int(t["min_band_bps"]), int(t["max_band_bps"]))
                 for t in self.read(policy, "get_sleeve_targets", scalar_addr(vault))}
        h = self.read(vault, "get_policy_hash")
        return {
            # Step 19: only the new vault code has `trade_loss`, and only it accepts a trade that ends closer to its limits.
            "steps": self.try_read(vault, "trade_loss") is not None,
            "bands": bands, "sleeves": sleeves, "scale": scale, "policy": policy, "oracle": oracle,
            "band_bps": int(pcfg["rebalance_band_bps"]), "max_slippage_bps": int(pcfg["max_slippage_bps"]),
            # The tighter of the two signed limits on one holding (one asset, one issuer).
            "cap_bps": min(int(pcfg["max_single_asset_bps"]), int(pcfg["max_issuer_bps"])),
            "policy_hash": bytes(h) if h is not None else None,
            "paused": bool(self.read(vault, "is_paused")),
            "keeper": addr(self.try_read(vault, "get_keeper") or ""),
            "router": addr(self.try_read(vault, "get_router", scval.to_uint32(SOROSWAP)) or ""),
        }

    def soroswap_quote(self, router: str, asset_in: str, asset_out: str, amount_in: int) -> int:
        out = self.read(router, "router_get_amounts_out", scval.to_int128(amount_in),
                        scval.to_vec([scval.to_address(asset_in), scval.to_address(asset_out)]))
        return int(out[-1])

    def validate(self, policy: str, vault: str, proposal: xdr.SCVal) -> Dict[str, Any]:
        return self.read(policy, "validate_rebalance", scalar_addr(vault), proposal)

    # ---------------------------------------------------------------- writes
    def submit(self, contract: str, fn: str, *args: xdr.SCVal) -> Dict[str, Any]:
        """Simulate (enforcing), sign as the keeper, send, wait. Nothing is
        sent if the simulation fails."""
        tx = self._tx(contract, fn, args)
        sim = self.server.simulate_transaction(tx)
        if sim.error:
            raise ChainError(f"{fn} simulation failed: {sim.error[:300]}")
        tx = self.server.prepare_transaction(tx, sim)
        tx.sign(self.kp)
        sent = self.server.send_transaction(tx)
        # An enum, not a string (a string comparison reported a PENDING send as
        # "not accepted" in the first local-network run).
        if sent.status not in (SendTransactionStatus.PENDING, SendTransactionStatus.DUPLICATE):
            raise ChainError(f"{fn} not accepted: {sent.status} {getattr(sent, 'error_result_xdr', '')}")
        deadline = time.time() + self.timeout_s
        while time.time() < deadline:
            r = self.server.get_transaction(sent.hash)
            if r.status == GetTransactionStatus.SUCCESS:
                return {"hash": sent.hash, "ledger": r.ledger}
            if r.status == GetTransactionStatus.FAILED:
                raise ChainError(f"{fn} failed on chain: {sent.hash}")
            time.sleep(1)
        raise ChainError(f"{fn} not confirmed within {self.timeout_s}s: {sent.hash}")

    # ---------------------------------------------------------------- rent
    def live_until(self, keys: List[xdr.LedgerKey]) -> Dict[str, Any]:
        """{key_xdr: (live_until_ledger, entry_xdr)} for entries that exist."""
        out: Dict[str, Any] = {}
        for i in range(0, len(keys), 50):
            resp = self.server.get_ledger_entries(keys[i:i + 50])
            for e in resp.entries or []:
                out[e.key] = (e.live_until_ledger, e.xdr)
        return out

    def wasm_hash(self, instance_entry_xdr: str) -> Optional[bytes]:
        """The code an instance runs; None for a built-in token contract (22 Dec 2026: token instances joined the renewal set)."""
        data = xdr.LedgerEntryData.from_xdr(instance_entry_xdr)
        ex = data.contract_data.val.instance.executable
        if ex.type != xdr.ContractExecutableType.CONTRACT_EXECUTABLE_WASM:
            return None
        return bytes(ex.wasm_hash.hash)

    def extend(self, keys: List[xdr.LedgerKey], extend_to: int, max_fee: int = MAX_FOOTPRINT_FEE) -> Dict[str, Any]:
        """ExtendFootprintTTL (permissionless; the keeper pays) for `keys`. Refuses (TooCostly) above `max_fee`, never above
        MAX_FOOTPRINT_FEE."""
        return self._footprint("extend", lambda b: b.append_extend_footprint_ttl_op(extend_to),
                               SorobanDataBuilder().set_read_only(keys).build(), min(max_fee, MAX_FOOTPRINT_FEE))

    def balance_xlm(self) -> float:
        """The keeper's own XLM, from the ledger (the RPC; no Horizon)."""
        key = xdr.LedgerKey(type=xdr.LedgerEntryType.ACCOUNT,
                            account=xdr.LedgerKeyAccount(account_id=Keypair.from_public_key(self.keeper).xdr_account_id()))
        e = self.server.get_ledger_entries([key]).entries
        if not e:
            raise ChainError("keeper account not found")
        return xdr.LedgerEntryData.from_xdr(e[0].xdr).account.balance.int64 / 10_000_000

    def deposit_footprint(self, vault: str, probe: str, amount: int = 10_000_000) -> List[xdr.LedgerKey]:
        """Every ledger entry a $1 deposit by `probe` would touch (a simulation; nothing is signed or sent)."""
        tx = self._tx(vault, "deposit", [scval.to_int128(amount), scval.to_address(probe), scval.to_address(probe), scval.to_address(probe)])
        sim = self.server.simulate_transaction(tx)
        if sim.error:
            raise ChainError(f"deposit simulation failed: {sim.error[:300]}")
        fp = xdr.SorobanTransactionData.from_xdr(sim.transaction_data).resources.footprint
        return list(fp.read_only) + list(fp.read_write)

    def restore(self, keys: List[xdr.LedgerKey], max_fee: int = MAX_FOOTPRINT_FEE) -> Dict[str, Any]:
        """RestoreFootprint: bring expired entries back (permissionless; the keeper pays). Refuses (TooCostly) above `max_fee`,
        never above MAX_FOOTPRINT_FEE (review, 22 Dec 2026: restores had no limit at all)."""
        return self._footprint("restore", lambda b: b.append_restore_footprint_op(), SorobanDataBuilder().set_read_write(keys).build(),
                               min(max_fee, MAX_FOOTPRINT_FEE))

    def _footprint(self, what: str, op, data, max_fee: Optional[int] = None) -> Dict[str, Any]:
        acct = self.server.load_account(self.keeper)
        tx = op(TransactionBuilder(acct, self.passphrase, base_fee=100)).set_soroban_data(data).set_timeout(60).build()
        sim = self.server.simulate_transaction(tx)
        if sim.error:
            raise ChainError(f"{what} simulation failed: {sim.error[:300]}")
        tx = self.server.prepare_transaction(tx, sim)
        # 21 Dec 2026: a renewal priced above the largest fee a transaction can carry crashed while signing. Price it first.
        if max_fee is not None and tx.transaction.fee > max_fee:
            raise TooCostly(f"{what} would cost {tx.transaction.fee / 1e7:.1f} XLM, over {max_fee / 1e7:.0f}")
        tx.sign(self.kp)
        sent = self.server.send_transaction(tx)
        if sent.status not in (SendTransactionStatus.PENDING, SendTransactionStatus.DUPLICATE):
            raise ChainError(f"{what} not accepted: {sent.status}")
        deadline = time.time() + self.timeout_s
        while time.time() < deadline:
            r = self.server.get_transaction(sent.hash)
            if r.status == GetTransactionStatus.SUCCESS:
                return {"hash": sent.hash, "ledger": r.ledger, "fee": tx.transaction.fee}
            if r.status == GetTransactionStatus.FAILED:
                raise ChainError(f"{what} failed on chain: {sent.hash}")
            time.sleep(1)
        raise ChainError(f"{what} not confirmed: {sent.hash}")

    # ---------------------------------------------------------------- claims
    def claim_events(self, vault: str, start_ledger: Optional[int], cursor: Optional[str]):
        """(holder, asset) pairs from CLAIM_RECORDED events, and the next cursor."""
        topic = scval.to_symbol("CLAIM_RECORDED").to_xdr()
        f = EventFilter(type=EventFilterType.CONTRACT, contractIds=[vault], topics=[[topic, "*", "*"]])
        kw = {"cursor": cursor} if cursor else {"start_ledger": start_ledger}
        resp = self.server.get_events(filters=[f], limit=200, **kw)
        pairs = []
        for e in resp.events:
            t = [scval.to_native(xdr.SCVal.from_xdr(x)) for x in e.topic]
            pairs.append((addr(t[1]), addr(t[2])))
        return pairs, getattr(resp, "cursor", None)


    def in_kind_events(self, vault: str, start_ledger: Optional[int], cursor: Optional[str]):
        """(receiver, asset) pairs of holdings kept for someone who left in kind (REDEEMED_IN_KIND: data = [owner, receiver, shares,
        paid, owed]), and the next cursor."""
        f = EventFilter(type=EventFilterType.CONTRACT, contractIds=[vault], topics=[[scval.to_symbol("REDEEMED_IN_KIND").to_xdr()]])
        kw = {"cursor": cursor} if cursor else {"start_ledger": start_ledger}
        resp = self.server.get_events(filters=[f], limit=200, **kw)
        pairs = []
        for e in resp.events:
            _, receiver, _, _, owed = scval.to_native(xdr.SCVal.from_xdr(e.value))
            pairs += [(addr(receiver), addr(asset)) for asset, _ in owed]
        return pairs, getattr(resp, "cursor", None)

    def account_events(self, factory: str, start_ledger: Optional[int], cursor: Optional[str]):
        """Passkey accounts the factory created (ACCOUNT_CREATED: data = [account, owner key, code]), and the next cursor."""
        f = EventFilter(type=EventFilterType.CONTRACT, contractIds=[factory], topics=[[scval.to_symbol("ACCOUNT_CREATED").to_xdr()]])
        kw = {"cursor": cursor} if cursor else {"start_ledger": start_ledger}
        resp = self.server.get_events(filters=[f], limit=200, **kw)
        return [addr(scval.to_native(xdr.SCVal.from_xdr(e.value))[0]) for e in resp.events], getattr(resp, "cursor", None)


# ------------------------------------------------------------ storage rent (A1)
def instance_key(contract: str) -> xdr.LedgerKey:
    return data_key(contract, xdr.SCVal(xdr.SCValType.SCV_LEDGER_KEY_CONTRACT_INSTANCE))


def data_key(contract: str, key: xdr.SCVal) -> xdr.LedgerKey:
    return xdr.LedgerKey(type=xdr.LedgerEntryType.CONTRACT_DATA, contract_data=xdr.LedgerKeyContractData(
        contract=Address(contract).to_xdr_sc_address(), key=key, durability=xdr.ContractDataDurability.PERSISTENT))


def code_key(wasm_hash: bytes) -> xdr.LedgerKey:
    return xdr.LedgerKey(type=xdr.LedgerEntryType.CONTRACT_CODE,
                         contract_code=xdr.LedgerKeyContractCode(hash=xdr.Hash(wasm_hash)))


def enum_key(variant: str, *fields: xdr.SCVal) -> xdr.SCVal:
    """A #[contracttype] tuple-variant key, e.g. DataKey::PolicyConfig(vault)."""
    return scval.to_vec([scval.to_symbol(variant), *fields])


def scalar_addr(a: str) -> xdr.SCVal:
    return scval.to_address(a)

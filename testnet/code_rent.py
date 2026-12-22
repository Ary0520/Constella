"""Rent on contract code before it goes live (22 Dec 2026).

The step-19 basket code was switched on for the shared Cash and Treasury Reserves with 4.6 days of rent left, while testnet's rent
was about 340 times its usual price. The basket tops its code up to 7 days whenever it is used with under 6, so every deposit and
withdrawal tried to pay that (about 2,900 XLM) and was refused. Two rules now:

  - code is switched on only with ACTIVATE_MIN_RENT_DAYS of rent paid (guarded_activation);
  - `prepay` pays it, in steps that each fit one transaction under the keeper's own limit (MAX_FOOTPRINT_FEE, never raised).

Used by testnet/vault_wasm.py and testnet/account_wasm.py.
"""
from __future__ import annotations

import sys
import urllib.request
from pathlib import Path
from typing import Callable, Dict, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "services/keeper/src"))  # the keeper's stepping rule and fee limit, from this same checkout
from constella_keeper.main import _extend_as_far_as_fits  # noqa: E402

from stellar_sdk import Keypair, Network, Server, TransactionBuilder, xdr  # noqa: E402

DAY_LEDGERS = 17_280
# A month: the keeper renews at 35 days, so code with 30 is in its hands well before any contract's own top-up (6 days for the
# basket's code, 29 for our other contracts).
ACTIVATE_MIN_RENT_DAYS = 30
PREPAY_DAYS = 35
MAX_PREPAY_ROUNDS = 400


def activation_refusal(days_left: Optional[float], min_days: float = ACTIVATE_MIN_RENT_DAYS) -> Optional[str]:
    """Why code with `days_left` of rent may not be switched on, or None."""
    if days_left is None:
        return "the new code is not on the network (never uploaded, or archived): upload or restore it first"
    if days_left < min_days:
        return f"the new code has {days_left:.1f} days of rent left, under {min_days:g}: pay it ahead first with `prepay`"
    return None


def guarded_activation(pending: Dict[str, bytes], days_left: Callable[[bytes], Optional[float]], run: Callable[[], None],
                       min_days: float = ACTIVATE_MIN_RENT_DAYS) -> Optional[str]:
    """Switch code on (`run`) only if every code in `pending` ({where: wasm hash}) has `min_days` of rent. Returns the refusal,
    or None once `run` has been called. Nothing is sent when it refuses."""
    for where, h in pending.items():
        why = activation_refusal(days_left(h), min_days)
        if why:
            return f"{where}: code {h.hex()[:8]}…: {why}"
    run()
    return None


def code_days_left(server, wasm_hash: bytes) -> Optional[float]:
    """Days of rent left on a code entry, from the RPC; None if it is not live."""
    key = xdr.LedgerKey(type=xdr.LedgerEntryType.CONTRACT_CODE, contract_code=xdr.LedgerKeyContractCode(hash=xdr.Hash(wasm_hash)))
    resp = server.get_ledger_entries([key])
    if not resp.entries:
        return None
    return (resp.entries[0].live_until_ledger - resp.latest_ledger) / DAY_LEDGERS


def prepay(ext: Callable, days_left: Callable[[], Optional[float]], key, target_days: float, log: Callable[[str], None] = lambda s: None) -> Dict:
    """Extend `key` until it has `target_days` of rent, each transaction as far as one can carry (`ext(keys, to)` refuses with
    TooCostly above the limit). Returns {"reached", "days", "spent_xlm", "why"}."""
    spent = 0.0

    def paying(keys, to):
        nonlocal spent
        res = ext(keys, to)
        spent += res.get("fee", 0) / 10_000_000
        return res

    for _ in range(MAX_PREPAY_ROUNDS):
        d = days_left()
        if d is None:
            return {"reached": False, "days": None, "spent_xlm": spent, "why": "the code is not live: restore it first"}
        if d >= target_days:
            return {"reached": True, "days": d, "spent_xlm": spent, "why": ""}
        target = int(target_days * DAY_LEDGERS) + 1
        got = _extend_as_far_as_fits(paying, key, target, target, int(d * DAY_LEDGERS))
        if got == 0:
            return {"reached": False, "days": d, "spent_xlm": spent, "why": "not even an hour more fits in one transaction"}
        log(f"  {got / DAY_LEDGERS:.2f} days, {spent:.0f} XLM so far")
    d = days_left()
    return {"reached": d is not None and d >= target_days, "days": d, "spent_xlm": spent, "why": "stopped after the round limit"}


def prepay_args(argv) -> tuple:
    """`prepay [DAYS] [--fund N]` in any order: (target days, friendbot accounts). Anything else is refused."""
    days, fund, rest = PREPAY_DAYS, 0, list(argv)
    seen_days = False
    while rest:
        a = rest.pop(0)
        if a == "--fund":
            if not rest or not rest[0].isdigit():
                raise SystemExit("--fund needs a whole number of friendbot accounts")
            fund = int(rest.pop(0))
        elif not seen_days and not a.startswith("-"):
            try:
                days = float(a)
            except ValueError:
                raise SystemExit(f"prepay: {a!r} is not a number of days")
            seen_days = True
        else:
            raise SystemExit(f"prepay: unexpected {a!r} (usage: prepay [DAYS] [--fund N])")
    if days <= 0:
        raise SystemExit("prepay: days must be above 0")
    return days, fund


def fund_from_friendbot(passphrase: str, payer: Keypair, n: int, horizon: str = "https://horizon-testnet.stellar.org") -> None:
    """Testnet only: create `n` friendbot accounts (10,000 test XLM each) and merge them into `payer`."""
    if passphrase != Network.TESTNET_NETWORK_PASSPHRASE:
        sys.exit("friendbot funding is for testnet only")
    hz = Server(horizon)
    for _ in range(n):
        t = Keypair.random()
        req = urllib.request.Request(f"https://friendbot.stellar.org/?addr={t.public_key}", headers={"User-Agent": "constella-testnet"})
        urllib.request.urlopen(req, timeout=60).read()
        tx = (TransactionBuilder(hz.load_account(t.public_key), passphrase, base_fee=200)
              .append_account_merge_op(payer.public_key).set_timeout(60).build())
        tx.sign(t)
        hz.submit_transaction(tx)

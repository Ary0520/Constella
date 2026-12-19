#!/usr/bin/env python3
"""Step 18 live proof on Stellar testnet: a loan against a shared basket, by a passkey account that holds no XLM.

Real P-256 WebAuthn signatures, checked on chain by the WebAuthn verifier; the hosted relayer pays every fee.
  1. a new passkey account, 100 test USDC, all of it into the shared Treasury Reserve
  2. ONE signature: lock the basket and borrow 40 USDC
  3. refused: borrowing past the limit; unlocking while the loan needs the basket; borrowing the basket's own shares
  4. pay some back
  5. ONE signature: pay the rest (asking slightly over, because interest grows) and unlock everything
  6. every share is back, nothing is owed

    python testnet/e2e_borrow.py
"""
from __future__ import annotations

import sys
import urllib.request
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e2e_recovery import Ctx, SoftwarePasskey, ld, post, say  # noqa: E402
from stellar_sdk import scval  # noqa: E402

ONE, RATE = 10 ** 7, 10 ** 12
LOCK, UNLOCK, BORROW, REPAY = 2, 3, 4, 5
EVERYTHING = 2 ** 63 - 1


def fee(tx: str) -> float:
    with urllib.request.urlopen(f"https://horizon-testnet.stellar.org/transactions/{tx}", timeout=30) as r:
        return int(json.loads(r.read())["fee_charged"]) / ONE


def main() -> None:
    c = Ctx()
    pool, basket, usdc = c.ct["borrow_pool"], c.ct["vault_treasury"], c.cfg["assets"]["USDC"]
    owner = SoftwarePasskey()
    me = c.new_account(owner)
    a = ld.A(me)
    xlm = 0
    say("account", me)
    post(c.rel + "/faucet", {"address": me})
    bal = lambda t: int(c.view(t, "balance", [a]))
    do = lambda fn, args, k: c.sponsored(owner, me, k, fn, args)

    def show(what: str, out: dict) -> None:
        say(f"{what}: https://stellar.expert/explorer/testnet/tx/{out['hash']}  (network fee {fee(out['hash']):.3f} XLM, paid by us)")

    def requests(*reqs):
        return [a, a, a, scval.to_vec([ld.struct({"address": ld.A(x), "amount": ld.I128(n), "request_type": ld.U32(t)}) for t, x, n in reqs])]

    def loan():
        p, r = c.view(pool, "get_positions", [a]), c.view(pool, "get_reserve", [ld.A(usdc)])
        i = int(r["config"]["index"])
        return -(-int(p["liabilities"].get(i, 0)) * int(r["data"]["d_rate"]) // RATE), sum(int(v) for v in p["collateral"].values())

    def refused(what: str, *reqs) -> None:
        try:
            do("submit", requests(*reqs), pool)
        except RuntimeError as e:
            return say(f"refused, as it should be: {what}  ({str(e).split('Error(')[-1].split(')')[0] if 'Error(' in str(e) else str(e)[-80:]})")
        raise SystemExit(f"NOT refused: {what}")

    while bal(usdc) < 100 * ONE:
        pass
    show("deposited $100 in the Treasury Reserve", do("deposit", [ld.I128(100 * ONE), a, a, a], basket))
    shares = bal(basket)
    assert shares > 0 and bal(usdc) == 0

    show("locked the basket and borrowed $40, one signature", do("submit", requests((LOCK, basket, shares), (BORROW, usdc, 40 * ONE)), pool))
    debt, locked = loan()
    assert bal(usdc) == 40 * ONE and bal(basket) == 0 and locked == shares and 40 * ONE <= debt <= 40 * ONE + 100, (debt, locked)

    refused("borrowing $50 more, past the limit", (BORROW, usdc, 50 * ONE))
    refused("unlocking the basket while the loan needs it", (UNLOCK, basket, EVERYTHING))
    refused("borrowing the basket shares people have locked", (BORROW, basket, ONE))

    show("paid back $15", do("submit", requests((REPAY, usdc, 15 * ONE)), pool))
    debt, _ = loan()
    say(f"still owed ${debt / ONE:.6f}; has ${bal(usdc) / ONE:.2f}")
    short = debt - bal(usdc)
    if short > 0:  # a few cents of interest: a real person adds USDC, we send a little
        net, lp = c.net, ld.Keypair.from_secret(json.loads((Path.home() / ".config/constella/testnet/keys.json").read_text())["lp"])
        net.invoke(lp, usdc, "transfer", [ld.A(lp.public_key), a, ld.I128(ONE)])
    debt, _ = loan()
    have = bal(usdc)
    show("paid everything and unlocked, one signature",
         do("submit", requests((REPAY, usdc, min(have, debt + debt // 500 + 100_000)), (UNLOCK, basket, EVERYTHING)), pool))
    debt, locked = loan()
    assert (debt, locked) == (0, 0) and bal(basket) == shares, (debt, locked, bal(basket), shares)
    say(f"PASS: owes nothing, all {shares / ONE:.4f} shares are back, interest paid ${(have - bal(usdc)) / ONE - 25:.6f}")


if __name__ == "__main__":
    main()

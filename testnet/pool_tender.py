#!/usr/bin/env python3
"""Testnet only: keep OUR USDC/USTRY Soroswap pool near the bond's value, so baskets can buy their Treasuries.

The pool is small (about 2,000 a side) and nobody else trades in it, so every basket purchase moves its price and the next
one is refused by the keeper's 0.5% rule, correctly. A real market would be pulled back by traders; here that is us. The rule
itself is never touched.

It makes a buy of SIZE USDC cost between 0.20% and 0.40% more than the oracle value (the pool's own fee is 0.30%):
  too expensive -> sell a little USTRY into the pool (bought on the testnet order book if we have none);
  too cheap     -> buy a little USTRY from it.
Bounded: at most MAX_USTRY per run, and it never pays more than 3% over the oracle on the order book.

    python testnet/pool_tender.py [SIZE=25] [--dry-run] [--sale] [--for-selling]

--for-selling: the same the other way round, so a basket can SELL about SIZE USDC of Treasuries (people are withdrawing). A small
pool can't serve both directions at once: run it again without the flag afterwards.

--sale (owner's yes, 20 Dec 2026, to fill the stuck Treasury Reserve): sell down to 8% under the fair price instead of 3%. Only in
a pool that is all ours, so what is given up stays with us. Never an idea for mainnet. Set the price back afterwards.
"""
from __future__ import annotations

import sys
import time
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ustry_pool import (A, HORIZON, I128, ONE, ROOT, ROUTER, TESTNET, USDC_CLASSIC, USDC_SAC, USTRY_CLASSIC, USTRY_SAC,  # noqa: E402
                        Keypair, Net, Server, TransactionBuilder, balances, lp_secret, scval)

LOW, HIGH = -0.0040, -0.0020
MAX_USTRY = 60.0
FEE = 0.997


def edge(usdc: float, ustry: float, size: float, price: float) -> float:
    """What a buy of `size` USDC gets, against the oracle value (negative = costs more)."""
    return ustry * size * FEE / (usdc + size * FEE) * price / size - 1


def worst_discount(sale: bool, owned: float) -> float:
    """How far under the oracle value we may sell. 3% every day; 8% in a sale, and only when the whole pool is ours."""
    if not sale:
        return 0.03
    if owned < 0.999:
        raise SystemExit(f"refusing a sale: {100 - owned * 100:.1f}% of this pool is not ours, so others would take the discount")
    return 0.08


def proceeds(usdc: float, ustry: float, n: float) -> float:
    return usdc * n * FEE / (ustry + n * FEE)


def check_price(usdc: float, ustry: float, n: float, price: float, worst: float) -> None:
    """Before buying anything: would the sale itself be refused?"""
    under = 1 - proceeds(usdc, ustry, n) / (n * price)
    if under > worst:
        raise SystemExit(f"refusing: selling {n:.1f} USTRY would go {under * 100:.1f}% under fair value, over the {worst * 100:g}% limit")


def this_run(side: str, amount: float, usdc: float, ustry: float, price: float) -> float:
    """At most MAX_USTRY per run. More than that is done in parts only while the pool pays us fair value or better."""
    if (amount if side == "sell" else amount / price) <= MAX_USTRY:
        return amount
    if side == "sell" and proceeds(usdc, ustry, MAX_USTRY) >= MAX_USTRY * price:
        return MAX_USTRY
    raise SystemExit(f"refusing: it would take {amount:.1f} ({side}), over the {MAX_USTRY:g} USTRY limit per run")


def edge_sell(usdc: float, ustry: float, size: float, price: float) -> float:
    """What selling `size` USDC worth of USTRY gets, against the oracle value (negative = gets less)."""
    n = size / price
    return usdc * n * FEE / (ustry + n * FEE) / size - 1


def correction(usdc: float, ustry: float, size: float, price: float, step: float = 0.1, selling: bool = False):
    """("sell", USTRY in) | ("buy", USDC in) | None, the smallest trade that brings the edge into the window."""
    k = usdc * ustry
    if selling:
        if edge_sell(usdc, ustry, size, price) < LOW:
            y = 0.0
            while edge_sell(usdc + y, k / (usdc + y * FEE), size, price) < (LOW + HIGH) / 2:
                y += step
            return "buy", y
        if edge_sell(usdc, ustry, size, price) > HIGH:
            x = 0.0
            while edge_sell(k / (ustry + x * FEE), ustry + x, size, price) > (LOW + HIGH) / 2:
                x += step
            return "sell", x
        return None
    if edge(usdc, ustry, size, price) < LOW:
        x = 0.0
        while edge(k / (ustry + x * FEE), ustry + x, size, price) < (LOW + HIGH) / 2:
            x += step
        return "sell", x
    if edge(usdc, ustry, size, price) > HIGH:
        y = 0.0
        while edge(usdc + y, k / (usdc + y * FEE), size, price) > (LOW + HIGH) / 2:
            y += step
        return "buy", y
    return None


def tend(size: float = 25.0, dry_run: bool = False, sale: bool = False, selling: bool = False) -> str:
    import json
    st = json.loads((ROOT / "testnet/state/config.json").read_text())
    lp = Keypair.from_secret(lp_secret())
    net = Net("https://soroban-testnet.stellar.org", "https://friendbot.stellar.org", TESTNET, allowed=(TESTNET,))
    h, src, pair = Server(HORIZON), lp.public_key, st["ustry"]["soroswap_pair"]
    price = int(net.view(st["contracts"]["oracle"], "asset_price", [A(USTRY_SAC)], src)["price"]) / ONE
    read = lambda: [r / ONE for r in net.view(pair, "get_reserves", [], src)[:2]]  # token_0 is USDC
    usdc, ustry = read()
    look, what = (edge_sell, "sale") if selling else (edge, "buy")
    before, act = look(usdc, ustry, size, price), correction(usdc, ustry, size, price, selling=selling)
    if act is None:
        return f"in range: a {size:g} USDC {what} costs {-before * 100:.2f}%"
    side, amount = act
    whole, amount = amount, this_run(side, amount, usdc, ustry, price)
    worst = 0.03
    if side == "sell":
        share = lambda fn, *a: int(net.view(pair, fn, list(a), src))
        worst = worst_discount(sale, share("balance", A(src)) / share("total_supply"))
        check_price(usdc, ustry, amount, price, worst)
    if dry_run:
        return f"would {side} {amount:.1f}: a {size:g} USDC {what} costs {-before * 100:.2f}% now"
    if side == "sell":
        have = float(balances(h, src).get("USTRY", 0))
        if have < amount:
            tx = (TransactionBuilder(h.load_account(src), TESTNET, base_fee=1000)
                  .append_manage_buy_offer_op(selling=USDC_CLASSIC, buying=USTRY_CLASSIC, amount=f"{amount - have + 0.1:.7f}",
                                              price=str(Decimal(str(price * 1.03)).quantize(Decimal("0.0001")))).set_timeout(60).build())
            tx.sign(lp)
            h.submit_transaction(tx)
            time.sleep(6)
            if float(balances(h, src).get("USTRY", 0)) < amount:
                raise SystemExit("not enough test USTRY on the order book within 3% of the oracle")
        path, n, floor = [USTRY_SAC, USDC_SAC], amount, amount * price * (1 - worst)
    else:
        path, n, floor = [USDC_SAC, USTRY_SAC], amount, amount / price * 0.97
    net.invoke(lp, ROUTER, "swap_exact_tokens_for_tokens", [I128(int(n * ONE)), I128(int(floor * ONE)), scval.to_vec([A(x) for x in path]),
                                                          A(src), scval.to_uint64(int(time.time()) + 600)])
    usdc, ustry = read()
    more = f" (part of {whole:.1f}: run it again)" if amount < whole else ""
    return f"{side} {amount:.1f}{more}: a {size:g} USDC {what} cost {-before * 100:.2f}%, now {-look(usdc, ustry, size, price) * 100:.2f}%"


if __name__ == "__main__":
    nums = [a for a in sys.argv[1:] if not a.startswith("-")]
    print(tend(float(nums[0]) if nums else 25.0, "--dry-run" in sys.argv, "--sale" in sys.argv, "--for-selling" in sys.argv))

"""Testnet only: look after OUR small test market, so baskets can trade there.

Nobody else trades in it. After a basket buys, the price stays up and the next purchase is refused by the keeper's 0.5% rule,
correctly. On a real market other traders bring the price back; here that is this helper, with its own key that holds only a
little test money. It never changes a rule: it moves the price to 0.2%-0.4% from fair value in the direction a basket needs.

Limits: at most MAX_PER_STEP of the asset per action and MAX_PER_DAY a day, and it never trades more than 3% from fair value.
"""
from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

ONE, FEE = 10 ** 7, 0.997
LOW, HIGH = -0.0040, -0.0020      # what the basket's next trade should cost
MAX_PER_STEP, MAX_PER_DAY, WORST = 30.0, 150.0, 0.03
SIZE = {"buy": 25.0, "sell": 12.0}  # the trade it prepares the market for, in USDC
TESTNET = "Test SDF Network ; September 2015"


def edge(cash: float, other: float, side: str, price: float) -> float:
    """What a basket's next trade gets against fair value (negative = costs it)."""
    size = SIZE[side]
    if side == "buy":
        return other * size * FEE / (cash + size * FEE) * price / size - 1
    n = size / price
    return cash * n * FEE / (other + n * FEE) / size - 1


def wanted_move(cash: float, other: float, side: str, price: float, step: float = 0.1) -> Optional[Tuple[str, float]]:
    """("sell", asset) | ("buy", USDC): the smallest trade of ours after which the basket's trade costs 0.2%-0.4%. None = it
    already does, or better: then the market is not what stops it."""
    if edge(cash, other, side, price) >= LOW:
        return None
    k, n = cash * other, 0.0
    ours = "sell" if side == "buy" else "buy"
    while n < 10_000:
        n += step
        a, b = (k / (other + n * FEE), other + n) if ours == "sell" else (cash + n, k / (cash + n * FEE))
        if edge(a, b, side, price) >= (LOW + HIGH) / 2:
            return ours, n
    return None


def within_limits(ours: str, n: float, cash: float, other: float, price: float, today: float) -> Tuple[float, Optional[str]]:
    """(how much to trade now, or 0 and why not). Sizes in units of the asset count towards the day."""
    units = n if ours == "sell" else n / price
    units = min(units, MAX_PER_STEP, MAX_PER_DAY - today)
    if units < 0.5:
        return 0.0, f"already {today:.0f} of {MAX_PER_DAY:g} today"
    m = units if ours == "sell" else units * price
    got = cash * m * FEE / (other + m * FEE) / (m * price) - 1 if ours == "sell" else other * m * FEE / (cash + m * FEE) * price / m - 1
    if got < -WORST:
        return 0.0, f"it would cost {-got * 100:.1f}%, over {WORST * 100:g}%"
    return m, None


class TestMarket:
    __test__ = False  # not a test class

    def __init__(self, rpc: str, passphrase: str, secret: str, pair: str, asset: str, usdc: str, oracle: str, router: str):
        if passphrase != TESTNET:
            raise SystemExit("the test-market helper runs on testnet only")
        from constella_keeper.chain import Chain
        self.chain = Chain(rpc, passphrase, secret)
        self.pair, self.asset, self.usdc, self.oracle, self.router = pair, asset, usdc, oracle, router

    def __call__(self, short: List[List[str]], state: Dict, dry_run: bool) -> List[Dict]:
        from stellar_sdk import scval
        sides = {("buy" if a == self.usdc else "sell") for a, b in short if {a, b} == {self.usdc, self.asset}}
        if not sides:
            return []
        side = "sell" if "sell" in sides else "buy"  # someone who wants out goes first
        me, read, A = self.chain.keeper, self.chain.read, scval.to_address
        r = read(self.pair, "get_reserves")
        first = read(self.pair, "token_0")
        a, b = int(r[0]) / ONE, int(r[1]) / ONE
        cash, other = (a, b) if getattr(first, "address", str(first)) == self.usdc else (b, a)
        price = int(read(self.oracle, "asset_price", A(self.asset))["price"]) / ONE
        move = wanted_move(cash, other, side, price)
        if not move:
            return []
        now = time.time()
        book = [e for e in state.get("test_market", []) if now - e[0] < 86400]
        n, why = within_limits(*move, cash, other, price, sum(x for _, x in book))
        what = {"for": side, "we": move[0], "cost_before": round(-edge(cash, other, side, price) * 100, 2)}
        if why:
            return [{**what, "held_back": why}]
        pay = self.asset if move[0] == "sell" else self.usdc
        have = int(read(pay, "balance", A(me))) / ONE
        n = min(n, have)
        if n < 0.5:
            return [{**what, "held_back": f"out of {'the asset' if pay == self.asset else 'USDC'}: the key needs a top-up"}]
        if dry_run:
            return [{**what, "would_trade": round(n, 2)}]
        fair = n * price if move[0] == "sell" else n / price
        path = scval.to_vec([A(pay), A(self.usdc if pay == self.asset else self.asset)])
        res = self.chain.submit(self.router, "swap_exact_tokens_for_tokens", scval.to_int128(int(n * ONE)), scval.to_int128(int(fair * (1 - WORST) * ONE)),
                                path, A(me), scval.to_uint64(int(now) + 300))
        state["test_market"] = book + [[now, n if move[0] == "sell" else n / price]]
        return [{**what, "traded": round(n, 2), **res}]

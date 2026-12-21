"""Testnet only: look after OUR small test market, so baskets can trade there.

Nobody else trades in it. After a basket buys, the price stays up and the next purchase is refused by the keeper's 0.5% rule,
correctly. On a real market other traders bring the price back; here that is this helper, with its own key that holds only a
little test money. It never changes a rule: it moves the price to 0.2%-0.4% from fair value in the direction a basket needs.

Limits: at most MAX_PER_STEP dollars per action and MAX_PER_DAY dollars a day in each market, and it never trades more than 3%
from fair value. Step 20: it looks after several markets (gold, bitcoin, bonds), so every size is in dollars, never in units.
"""
from __future__ import annotations

import time
from typing import Dict, List, Mapping, Optional, Tuple

ONE, FEE = 10 ** 7, 0.997
LOW, HIGH = -0.0040, -0.0020      # what the basket's next trade should cost
MAX_PER_STEP, MAX_PER_DAY, WORST = 30.0, 150.0, 0.03   # dollars, dollars, fraction of fair value
SEARCH_STEP, SEARCH_MAX = 0.1, 10_000.0               # dollars
SIZE = {"buy": 25.0, "sell": 12.0}  # the trade it prepares the market for, in USDC
TESTNET = "Test SDF Network ; September 2015"


def edge(cash: float, other: float, side: str, price: float) -> float:
    """What a basket's next trade gets against fair value (negative = costs it)."""
    size = SIZE[side]
    if side == "buy":
        return other * size * FEE / (cash + size * FEE) * price / size - 1
    n = size / price
    return cash * n * FEE / (other + n * FEE) / size - 1


def wanted_move(cash: float, other: float, side: str, price: float) -> Optional[Tuple[str, float]]:
    """("sell", asset units) | ("buy", USDC): the smallest trade of ours after which the basket's trade costs 0.2%-0.4%. None =
    it already does, or better: then the market is not what stops it. Searched in steps of SEARCH_STEP dollars."""
    if edge(cash, other, side, price) >= LOW:
        return None
    k, n = cash * other, 0.0
    ours = "sell" if side == "buy" else "buy"
    step = SEARCH_STEP / price if ours == "sell" else SEARCH_STEP
    limit = SEARCH_MAX / price if ours == "sell" else SEARCH_MAX
    while n < limit:
        n += step
        a, b = (k / (other + n * FEE), other + n) if ours == "sell" else (cash + n, k / (cash + n * FEE))
        if edge(a, b, side, price) >= (LOW + HIGH) / 2:
            return ours, n
    return None


def within_limits(ours: str, n: float, cash: float, other: float, price: float, today: float) -> Tuple[float, Optional[str]]:
    """(how much to trade now, in what we pay: asset units to sell or USDC to buy; or 0 and why not). `today` = dollars
    already traded in this market in the last 24 hours."""
    usd = n * price if ours == "sell" else n
    usd = min(usd, MAX_PER_STEP, MAX_PER_DAY - today)
    if usd < 0.5:
        return 0.0, f"already ${today:.0f} of ${MAX_PER_DAY:g} today"
    m = usd / price if ours == "sell" else usd
    got = cash * m * FEE / (other + m * FEE) / (m * price) - 1 if ours == "sell" else other * m * FEE / (cash + m * FEE) * price / m - 1
    if got < -WORST:
        return 0.0, f"it would cost {-got * 100:.1f}%, over {WORST * 100:g}%"
    return m, None


def markets_from_env(env: Mapping[str, str]) -> List[Tuple[str, str, str]]:
    """[(asset, pair, oracle)]. Step 20: TEST_MARKET_MARKETS = "ASSET:PAIR[:ORACLE];..." (the oracle defaults to
    TEST_MARKET_ORACLE); without it, the single market of TEST_MARKET_ASSET / TEST_MARKET_PAIR."""
    spec = env.get("TEST_MARKET_MARKETS", "").strip()
    if not spec:
        return [(env["TEST_MARKET_ASSET"], env["TEST_MARKET_PAIR"], env["TEST_MARKET_ORACLE"])]
    out = []
    for part in filter(None, (p.strip() for p in spec.split(";"))):
        bits = [b.strip() for b in part.split(":")]
        if len(bits) not in (2, 3) or not all(bits):
            raise SystemExit(f"bad TEST_MARKET_MARKETS entry: {part!r} (want ASSET:PAIR[:ORACLE])")
        oracle = bits[2] if len(bits) == 3 else env.get("TEST_MARKET_ORACLE", "")
        if not oracle:
            raise SystemExit(f"TEST_MARKET_MARKETS entry {part!r} names no oracle and TEST_MARKET_ORACLE is not set")
        out.append((bits[0], bits[1], oracle))
    return out


class TestMarket:
    __test__ = False  # not a test class

    def __init__(self, rpc: str, passphrase: str, secret: str, markets: List[Tuple[str, str, str]], usdc: str, router: str):
        if passphrase != TESTNET:
            raise SystemExit("the test-market helper runs on testnet only")
        from constella_keeper.chain import Chain
        self.chain = Chain(rpc, passphrase, secret)
        self.markets, self.usdc, self.router = markets, usdc, router

    def __call__(self, short: List[List[str]], state: Dict, dry_run: bool) -> List[Dict]:
        out: List[Dict] = []
        books = state.get("test_market", {})
        if not isinstance(books, dict):
            # Before step 20: one market, one list of units (about a dollar each). It counts for every market for its last
            # day: the cautious reading, since nothing says which market it was.
            old = [e for e in books if isinstance(e, list) and len(e) == 2] if isinstance(books, list) else []
            books = {asset: list(old) for asset, _, _ in self.markets}
        state["test_market"] = books  # attached before any trade, so every trade is on record whatever fails later
        for asset, pair, oracle in self.markets:
            try:
                out += self._one(asset, pair, oracle, short, books, dry_run)
            except Exception as e:  # one broken market never stops the others
                out.append({"market": asset, "error": f"{type(e).__name__}: {e}"[:200]})
        return out

    def _one(self, asset: str, pair: str, oracle: str, short: List[List[str]], books: Dict, dry_run: bool) -> List[Dict]:
        from stellar_sdk import scval
        sides = {("buy" if a == self.usdc else "sell") for a, b in short if {a, b} == {self.usdc, asset}}
        if not sides:
            return []
        side = "sell" if "sell" in sides else "buy"  # someone who wants out goes first
        me, read, A = self.chain.keeper, self.chain.read, scval.to_address
        r = read(pair, "get_reserves")
        first = read(pair, "token_0")
        a, b = int(r[0]) / ONE, int(r[1]) / ONE
        cash, other = (a, b) if getattr(first, "address", str(first)) == self.usdc else (b, a)
        price = int(read(oracle, "asset_price", A(asset))["price"]) / ONE
        move = wanted_move(cash, other, side, price)
        if not move:
            return []
        now = time.time()
        book = [e for e in books.get(asset, []) if now - e[0] < 86400]
        books[asset] = book
        n, why = within_limits(*move, cash, other, price, sum(x for _, x in book))
        what = {"market": asset, "for": side, "we": move[0], "cost_before": round(-edge(cash, other, side, price) * 100, 2)}
        if why:
            return [{**what, "held_back": why}]
        pay = asset if move[0] == "sell" else self.usdc
        have = int(read(pay, "balance", A(me))) / ONE
        n = min(n, have)
        usd = n * price if move[0] == "sell" else n
        if usd < 0.5:
            return [{**what, "held_back": f"out of {'the asset' if pay == asset else 'USDC'}: the key needs a top-up"}]
        if dry_run:
            return [{**what, "would_trade": round(n, 7), "usd": round(usd, 2)}]
        fair = n * price if move[0] == "sell" else n / price
        path = scval.to_vec([A(pay), A(self.usdc if pay == asset else asset)])
        res = self.chain.submit(self.router, "swap_exact_tokens_for_tokens", scval.to_int128(int(n * ONE)), scval.to_int128(int(fair * (1 - WORST) * ONE)),
                                path, A(me), scval.to_uint64(int(now) + 300))
        books[asset] = book + [[now, usd]]
        return [{**what, "traded": round(n, 7), "usd": round(usd, 2), **res}]

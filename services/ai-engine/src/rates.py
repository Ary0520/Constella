"""Stella v2 S2V-1: today's rates, for display only (never the optimizer: the review found rates written into current_yield_pct
would change both stacks' mixes).

Bond tokens (USTRY, CETES, TESOURO): Etherfuse's `current_basis_points` from GET /lookup/tokens/cost/{symbol}, an annualised rate
in the bond's own currency, after Etherfuse's fee, read with its time. On testnet the test token's price follows the real token's
(our price relays read the same Etherfuse figures). Dollar cash, gold and bitcoin pay no interest: 0%.

Only dollar holdings are summed ("interest at today's rates from the dollar holdings: about X% of the basket a year"); a peso or
real rate is shown apart, with its currency, because its dollar value moves with that currency. No money figure: "$21 a year" is
a projection (research: performance_display_rules.md).
"""
from __future__ import annotations

import json
import math
import threading
import time
import urllib.request
from typing import Callable, Dict, List, Optional

COST_URL = "https://api.etherfuse.com/lookup/tokens/cost/{symbol}"
SOURCE = "Etherfuse (api.etherfuse.com), the real token's current annual rate, after Etherfuse's fee"
BONDS = ("USTRY", "CETES", "TESOURO")
USD_BONDS = ("USTRY",)  # a missing peso or real rate never blanks the dollar figure
ZERO = {"USDC": "digital dollars pay no interest", "TGOLD": "gold pays no interest", "TBTC": "bitcoin pays no interest"}
NOTE = ("Rates change daily. Interest at today's rates is not a forecast and is before Constella's fee. A peso or real rate is in "
        "that currency: its dollar value moves with the currency.")


def parse_cost(body: bytes, symbol: str) -> Optional[Dict]:
    try:
        d = json.loads(body)
        bp, cur, at = d["current_basis_points"], str(d["currency"]).upper(), str(d["current_time"])
        if isinstance(bp, bool) or not isinstance(bp, (int, float)) or not math.isfinite(bp) or not (0 <= bp <= 10_000) or len(cur) != 3:
            return None
    except (ValueError, KeyError, TypeError):
        return None
    return {"asset": symbol, "pct": round(bp / 100, 2), "currency": cur, "at": at[:19] + "Z", "source": SOURCE}


class RateBook:
    def __init__(self, rates: Dict[str, Optional[Dict]]):
        self.rates = {k: v for k, v in rates.items() if v}


def rates_for(weights: Dict[str, float], book: RateBook) -> Dict:
    by_asset: Dict[str, Dict] = {}
    foreign: List[Dict] = []
    missing: List[str] = []
    usd = 0.0
    for asset, w in sorted(weights.items()):
        if w <= 0:
            continue
        if asset in ZERO:
            by_asset[asset] = {"pct": 0, "currency": "USD", "why": ZERO[asset]}
            continue
        r = book.rates.get(asset)
        if r is None:
            by_asset[asset] = {"pct": None, "why": "today's rate could not be read"}
            missing.append(asset)
            continue
        by_asset[asset] = dict(r)
        if r["currency"] == "USD":
            usd += w * r["pct"]
        else:
            foreign.append(dict(r, share=round(w * 100, 2)))
    return {"by_asset": by_asset, "foreign": foreign, "missing": missing, "note": NOTE,
            "usd_interest_pct": None if any(a in USD_BONDS for a in missing) else round(usd, 2)}


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read()


def rate_provider(get: Callable[[str], bytes] = _get, every_s: float = 1800, start: bool = True) -> Callable[[], RateBook]:
    """Today's rates, refreshed every 30 minutes in the background; a failed read keeps the last good rate."""
    state = {"book": RateBook({})}

    def refresh() -> None:
        rates = dict(state["book"].rates)
        for s in BONDS:
            try:
                r = parse_cost(get(COST_URL.format(symbol=s)), s)
            except Exception:
                r = None
            if r:
                rates[s] = r
        state["book"] = RateBook(rates)

    def loop() -> None:
        while True:
            refresh()
            time.sleep(every_s)
    if start:
        threading.Thread(target=loop, daemon=True).start()
    return lambda: state["book"]

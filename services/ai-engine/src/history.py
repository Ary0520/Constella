"""Step 20 P2-F: a basket's best and worst 12 months in the past, and each holding's own worst 12 months as a stress.

Method: month-end prices; the basket is traded back to its targets every month; a 12-month result is the product of 12 monthly
results. Past results, not a forecast. History is of what each token holds (US Treasury bills, Mexican CETES, Brazil's Selic,
gold, bitcoin), before the token's own costs (the Etherfuse tokens accrued about 0.7 points a year less, measured 3-21 Dec 2026).
No figure is shown for a basket with a holding that has no history: never a partial basket's past.

Data (decided by the owner 21 Dec 2026):
  data/history_open.csv - openly licensed series, committed (sources, licences and method in its header);
  bitcoin - fetched at run time from a free public endpoint and never committed (see btc_history.py; testnet only, a paid
  licence before mainnet).
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

# Which series each registry asset follows ("flat": dollar cash, no change).
SERIES_FOR = {
    "USDC": "flat",
    "USTRY": "tbill_index",
    "CETES": "cetes_usd_index",
    "TESOURO": "tesouro_usd_index",
    "TGOLD": "gold_usd",
    "TBTC": "btc_usd",
}
NOTE = ("Past results, not a forecast: month-end prices from Dec 2021, the basket traded back to its targets each month, before "
        "the tokens' own costs.")
DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "history_open.csv"


class History:
    def __init__(self, frame: pd.DataFrame, sources: List[str]):
        self.frame = frame.sort_index()
        self.sources = list(sources)

    def _returns(self, weights: Dict[str, float]) -> Optional[pd.Series]:
        cols = {}
        for asset, w in weights.items():
            if w <= 0:
                continue
            name = SERIES_FOR.get(asset)
            if name == "flat":
                continue
            if name is None or name not in self.frame.columns:
                return None
            cols[asset] = self.frame[name]
        monthly = pd.Series(0.0, index=self.frame.index[1:])
        for asset, series in cols.items():
            monthly = monthly + weights[asset] * series.pct_change().iloc[1:]
        return monthly

    def missing(self, weights: Dict[str, float]) -> List[str]:
        return sorted(a for a, w in weights.items() if w > 0 and SERIES_FOR.get(a) != "flat"
                      and (SERIES_FOR.get(a) is None or SERIES_FOR[a] not in self.frame.columns))

    def best_worst(self, weights: Dict[str, float]) -> Dict:
        out = {"best": None, "worst": None, "without_history": self.missing(weights), "note": NOTE, "sources": self.sources,
               "start": str(self.frame.index[0]), "end": str(self.frame.index[-1])}
        monthly = None if out["without_history"] else self._returns(weights)
        if monthly is None or len(monthly) < 12:
            return out
        growth = (1 + monthly).rolling(12).apply(lambda x: x.prod(), raw=True).dropna() - 1
        months = list(self.frame.index)
        pick = lambda i: {"pct": round(float(growth.iloc[i]) * 100, 2),  # noqa: E731
                          "from": str(months[months.index(growth.index[i]) - 12]), "to": str(growth.index[i])}
        out["best"], out["worst"] = pick(int(growth.values.argmax())), pick(int(growth.values.argmin()))
        return out

    def stress(self, weights: Dict[str, float]) -> Dict:
        """Each holding at its own worst 12 months (not at the same time: a harsh case). Gains count as 0."""
        by_asset: Dict[str, float] = {}
        for asset, w in weights.items():
            if w <= 0 or SERIES_FOR.get(asset) == "flat":
                continue
            h = self.best_worst({asset: 1.0})
            if h["worst"] is None:
                return {"by_asset": None, "basket_pct": None, "without_history": [asset]}
            by_asset[asset] = h["worst"]["pct"]
        return {"by_asset": by_asset, "without_history": [],
                "basket_pct": round(sum(weights[a] * min(0.0, p) for a, p in by_asset.items()), 2)}


def load_open(path: Path = DATA_FILE) -> pd.DataFrame:
    """The committed, openly licensed series: rows after the '#' header, one per month-end."""
    with open(path, newline="") as f:
        rows = [r for r in csv.DictReader(line for line in f if not line.startswith("#"))]
    frame = pd.DataFrame(rows).set_index("month")
    keep = ["tbill_index", "cetes_usd_index", "tesouro_usd_index", "gold_usd"]
    return frame[keep].astype(float)

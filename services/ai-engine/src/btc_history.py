"""Step 20 P2-F: bitcoin month-end closes, fetched at run time and cached on the server; never committed to the repo.

Owner decision (21 Dec 2026): on testnet the engine uses Coinbase Exchange's free public candles; before mainnet, a paid licence
that allows showing figures to users. Only computed figures (best and worst 12 months) are shown, with the source named. If any
month-end close is missing or the fetch fails, there is no bitcoin series: never a guess.
"""
from __future__ import annotations

import calendar
import json
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional

SOURCE = "Coinbase Exchange BTC-USD daily close (free public data; testnet only)"
URL = "https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400&start={start}&end={end}"
MAX_DAYS = 290  # Coinbase returns at most 300 candles a request


def month_ends(first: str, last: str) -> List[str]:
    y, m = map(int, first.split("-"))
    ly, lm = map(int, last.split("-"))
    out = []
    while (y, m) <= (ly, lm):
        out.append(f"{y:04d}-{m:02d}-{calendar.monthrange(y, m)[1]:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _http_get(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def fetch_month_end_closes(first: str, last: str, get: Callable = _http_get) -> Optional[Dict[str, float]]:
    days = month_ends(first, last)
    start = datetime.strptime(days[0], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    stop = datetime.strptime(days[-1], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    closes: Dict[str, float] = {}
    t = start
    while t <= stop:
        end = min(t + timedelta(days=MAX_DAYS), stop + timedelta(days=1))
        for row in get(URL.format(start=t.strftime("%Y-%m-%dT00:00:00Z"), end=end.strftime("%Y-%m-%dT00:00:00Z"))):
            d = datetime.fromtimestamp(int(row[0]), tz=timezone.utc).strftime("%Y-%m-%d")
            closes[d] = float(row[4])
        t = end
    out = {d[:7]: closes[d] for d in days if d in closes}
    return out if len(out) == len(days) else None


def load_or_fetch(cache: Path, first: str, last: str, get: Callable = _http_get, max_age_s: float = 86400) -> Optional[Dict[str, float]]:
    """The cached series if it covers `last` and is fresh enough; else fetch (and cache). None if neither works."""
    cached = None
    try:
        cached = json.loads(Path(cache).read_text())
    except (OSError, ValueError):
        pass
    if cached and cached.get("through") == last and time.time() - Path(cache).stat().st_mtime < max_age_s:
        return {k: float(v) for k, v in cached["closes"].items()}
    try:
        fresh = fetch_month_end_closes(first, last, get)
    except Exception:
        fresh = None
    if fresh:
        try:
            Path(cache).write_text(json.dumps({"through": last, "closes": fresh}))
        except OSError:
            pass
        return fresh
    if cached and cached.get("closes"):
        return {k: float(v) for k, v in cached["closes"].items()}  # stale but real: better than none
    return None

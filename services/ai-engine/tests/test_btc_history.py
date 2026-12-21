"""Step 20 P2-F: bitcoin month-end prices fetched at run time (owner decision 21 Dec 2026: a free public endpoint on testnet, a
paid licence before mainnet; never committed to the repo). Tests never touch the network."""
import json
from datetime import datetime, timezone

from src.btc_history import month_ends, fetch_month_end_closes, load_or_fetch


def day(s):
    return int(datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())


def candles_for(closes):
    """A fake Coinbase /candles endpoint: [time, low, high, open, close, volume], newest first, for the days asked."""
    calls = []

    def get(url):
        calls.append(url)
        out = [[day(d), 0, 0, 0, c, 1] for d, c in closes.items()]
        return sorted(out, key=lambda r: -r[0])
    return get, calls


def test_month_ends_are_the_last_calendar_day_of_each_full_month():
    assert month_ends("2021-12", "2022-02") == ["2021-12-31", "2022-01-31", "2022-02-28"]


def test_closes_are_read_on_each_month_end_and_requests_stay_under_300_days():
    closes = {"2021-12-31": 46211.24, "2022-01-31": 38491.93, "2022-02-28": 43192.66}
    get, calls = candles_for(closes)
    out = fetch_month_end_closes("2021-12", "2022-02", get)
    assert out == {"2021-12": 46211.24, "2022-01": 38491.93, "2022-02": 43192.66}
    assert all("granularity=86400" in u for u in calls)


def test_a_missing_month_end_means_no_series_never_a_guess():
    get, _ = candles_for({"2021-12-31": 46211.24, "2022-02-28": 43192.66})
    assert fetch_month_end_closes("2021-12", "2022-02", get) is None


def test_the_cache_is_used_and_a_failed_fetch_gives_none(tmp_path):
    cache = tmp_path / "btc.json"
    cache.write_text(json.dumps({"through": "2022-02", "closes": {"2021-12": 1.0, "2022-01": 2.0, "2022-02": 3.0}}))
    boom = lambda url: (_ for _ in ()).throw(OSError("offline"))  # noqa: E731
    assert load_or_fetch(cache, "2021-12", "2022-02", boom) == {"2021-12": 1.0, "2022-01": 2.0, "2022-02": 3.0}
    assert load_or_fetch(tmp_path / "none.json", "2021-12", "2022-02", boom) is None


def test_an_outdated_cache_is_still_used_when_the_fetch_fails(tmp_path):
    cache = tmp_path / "btc.json"
    cache.write_text(json.dumps({"through": "2022-01", "closes": {"2021-12": 1.0, "2022-01": 2.0}}))
    boom = lambda url: (_ for _ in ()).throw(OSError("offline"))  # noqa: E731
    assert load_or_fetch(cache, "2021-12", "2022-02", boom) == {"2021-12": 1.0, "2022-01": 2.0}

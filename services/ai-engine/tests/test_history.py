"""Step 20 P2-F (21 Dec 2026): a basket's best and worst 12 months in the past, and each holding's worst 12 months as a stress.
Past results, not a forecast. Monthly rebalanced to the basket's targets."""
import pandas as pd
import pytest

from src.history import History, SERIES_FOR

MONTHS = [f"2022-{m:02d}" for m in range(1, 13)] + [f"2023-{m:02d}" for m in range(1, 13)] + ["2024-01"]


def frame():
    n = len(MONTHS)
    gold = [100.0] * 13 + [100.0 * (1.02 ** k) for k in range(1, n - 12)]           # flat for a year, then +2% a month
    btc = [100.0 * (0.95 ** k) for k in range(13)] + [100.0 * 0.95 ** 12] * (n - 13)  # -5% a month for a year, then flat
    tbill = [100.0 * (1.004 ** k) for k in range(n)]                                  # +0.4% a month throughout
    return pd.DataFrame({"gold_usd": gold, "btc_usd": btc, "tbill_index": tbill}, index=MONTHS)


def hist():
    return History(frame(), sources=["test"])


def test_cash_alone_never_moves():
    h = hist().best_worst({"USDC": 1.0})
    assert h["best"]["pct"] == pytest.approx(0.0) and h["worst"]["pct"] == pytest.approx(0.0)


def test_a_single_holding_reports_its_own_best_and_worst_year():
    h = hist().best_worst({"TBTC": 1.0})
    assert h["worst"]["pct"] == pytest.approx((0.95 ** 12 - 1) * 100, abs=0.01)
    assert (h["worst"]["from"], h["worst"]["to"]) == ("2022-01", "2023-01")
    assert h["best"]["pct"] == pytest.approx(0.0, abs=0.01)


def test_a_mix_is_rebalanced_each_month():
    h = hist().best_worst({"USDC": 0.5, "TGOLD": 0.5})
    assert h["best"]["pct"] == pytest.approx((1.01 ** 12 - 1) * 100, abs=0.01)  # half of +2% a month, every month
    assert h["worst"]["pct"] == pytest.approx(0.0, abs=0.01)


def test_no_figure_when_a_holding_has_no_history():
    h = hist().best_worst({"USDC": 0.8, "BLEND_USDC_SUPPLY": 0.2})
    assert h["best"] is None and h["worst"] is None and h["without_history"] == ["BLEND_USDC_SUPPLY"]


def test_each_holdings_worst_year_as_a_stress():
    s = hist().stress({"USDC": 0.6, "TBTC": 0.2, "TGOLD": 0.2})
    assert s["by_asset"]["TBTC"] == pytest.approx((0.95 ** 12 - 1) * 100, abs=0.01)
    assert s["by_asset"]["TGOLD"] == pytest.approx(0.0, abs=0.01)
    assert s["basket_pct"] == pytest.approx(0.2 * (0.95 ** 12 - 1) * 100, abs=0.01)


def test_every_stack_two_asset_has_a_series_name():
    assert {"USDC", "USTRY", "CETES", "TESOURO", "TGOLD", "TBTC"} <= set(SERIES_FOR)


def test_the_window_and_the_words_are_honest():
    h = hist().best_worst({"TGOLD": 1.0})
    assert (h["start"], h["end"]) == ("2022-01", "2024-01")
    assert "not a forecast" in h["note"]


def test_a_holding_whose_worst_year_was_still_a_gain_adds_nothing_to_the_stress():
    s = hist().stress({"USDC": 0.5, "USTRY": 0.5})
    assert s["by_asset"]["USTRY"] > 0 and s["basket_pct"] == 0

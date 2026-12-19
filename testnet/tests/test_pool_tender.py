import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pool_tender import FEE, HIGH, LOW, correction, edge  # noqa: E402

P = 1.084


@pytest.mark.parametrize("usdc,ustry", [(2167.7, 1997.7), (2154.6, 2009.9), (2100.0, 2060.0), (2300.0, 1900.0), (2168.0, 2000.0)])
@pytest.mark.parametrize("size", [5.0, 25.0])
def test_the_correction_lands_in_the_window(usdc, ustry, size):
    act, k = correction(usdc, ustry, size, P), usdc * ustry
    if act is None:
        assert LOW <= edge(usdc, ustry, size, P) <= HIGH
        return
    side, n = act
    a, b = (k / (ustry + n * FEE), ustry + n) if side == "sell" else (usdc + n, k / (usdc + n * FEE))
    assert LOW <= edge(a, b, size, P) <= HIGH
    assert (side == "sell") == (edge(usdc, ustry, size, P) < LOW)


def test_the_keeper_rule_would_accept_the_result():
    assert LOW > -0.005, "must stay inside the 0.5% slippage rule"

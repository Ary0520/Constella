"""22 Dec 2026 (review): the owner raised the testnet relayer's deposit/redeem caps on Railway for the rent spike. Pushing the
whole services.env would put RELAYER_FN_MAX_FEE back to 0.30 XLM behind their back. `--only` pushes just the named keys."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import push_railway_env as P  # noqa: E402

ALL = {"KEEPER_SECRET": "s", "KEEPER_RENT_BUDGET_XLM_PER_DAY": "4000", "WATCHDOG_STATE_RPCS": "mainnet=x",
       "RELAYER_FN_MAX_FEE": "deposit:3000000,redeem:3000000", "ACCOUNT_MAX_FEE_STROOPS": "30000000"}


def test_without_only_everything_is_pushed_as_before():
    assert P.select(ALL, None) == ALL


def test_only_pushes_exactly_the_named_keys():
    assert P.select(ALL, "KEEPER_RENT_BUDGET_XLM_PER_DAY, WATCHDOG_STATE_RPCS") == {
        "KEEPER_RENT_BUDGET_XLM_PER_DAY": "4000", "WATCHDOG_STATE_RPCS": "mainnet=x"}


def test_a_prefix_picks_a_services_keys_and_never_the_relayer_caps():
    got = P.select(ALL, "KEEPER_*,WATCHDOG_*")
    assert set(got) == {"KEEPER_SECRET", "KEEPER_RENT_BUDGET_XLM_PER_DAY", "WATCHDOG_STATE_RPCS"}
    assert "RELAYER_FN_MAX_FEE" not in got and "ACCOUNT_MAX_FEE_STROOPS" not in got


def test_a_name_that_is_not_in_the_file_is_refused():
    with pytest.raises(SystemExit):
        P.select(ALL, "KEEPER_RENT_BUDGET_XLM_PER_DAY,NOPE")
    with pytest.raises(SystemExit):
        P.select(ALL, "NOTHING_*")


def test_only_sends_only_the_selection(monkeypatch):
    sent = []

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"data": {"variableCollectionUpsert": true}}'

    files = {"~/.config/constella/railway.env": {"RAILWAY_API_TOKEN": "t"}, "~/.config/constella/testnet/services.env": ALL}
    monkeypatch.setattr(P, "read_env", lambda path: dict(files[path]))
    monkeypatch.setattr(P, "railway_ids", lambda: {"project": "p", "environment": "e", "service": "s"})
    monkeypatch.setattr(P.urllib.request, "urlopen", lambda req, timeout=0: sent.append(json.loads(req.data)) or Resp())
    P.main(["--only", "WATCHDOG_*"])
    assert sent[0]["variables"]["i"]["variables"] == {"WATCHDOG_STATE_RPCS": "mainnet=x"}
    P.main([])
    assert sent[1]["variables"]["i"]["variables"] == ALL

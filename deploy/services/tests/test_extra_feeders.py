"""Step 20 (21 Dec 2026): stack 2 adds five relayed price sources. The supervisor starts any number of relays from
EXTRA_FEEDERS (a JSON list); each names the env var holding its key, so no secret sits in the list."""
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location("supervisor", Path(__file__).resolve().parents[1] / "supervisor.py")
sup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sup)

ONE = {"tag": "feeder-tgold-rs", "interval": 1800, "source": "TGOLD_REDSTONE", "secret": "S2_TGOLD_RS_SECRET",
       "env": {"FEEDER_KIND": "redstone_mainnet", "REDSTONE_FEED": "XAUm_FUNDAMENTAL/USD", "FEEDER_PROFILE": "GOLD"}}


def base(**extra):
    return {"CONSTELLA_ORACLE_ID": "CORACLE", "FEEDER_SOURCE_ID": "EURC_ECB", "FEEDER_SECRET": "SECB", "FEEDER_KIND": "ecb_eurc",
            "EXTRA_FEEDERS": json.dumps([ONE]), **extra}


def test_each_extra_relay_runs_with_its_own_key_source_and_kind():
    [(tag, interval, env)] = sup.extra_feeders(base(S2_TGOLD_RS_SECRET="SGOLD"))
    assert (tag, interval) == ("feeder-tgold-rs", 1800)
    assert (env["FEEDER_SECRET"], env["FEEDER_SOURCE_ID"], env["FEEDER_KIND"]) == ("SGOLD", "TGOLD_REDSTONE", "redstone_mainnet")
    assert env["REDSTONE_FEED"] == "XAUm_FUNDAMENTAL/USD" and env["CONSTELLA_ORACLE_ID"] == "CORACLE"


def test_the_ecb_relays_settings_never_leak_into_another_relay():
    [(_, _, env)] = sup.extra_feeders(base(S2_TGOLD_RS_SECRET="SGOLD"))
    assert env["FEEDER_SECRET"] != "SECB" and env["FEEDER_SOURCE_ID"] != "EURC_ECB"


def test_a_relay_whose_key_is_missing_is_not_started():
    assert sup.extra_feeders(base()) == []


def test_no_secret_may_sit_in_the_list():
    bad = dict(ONE, env=dict(ONE["env"], FEEDER_SECRET="SLEAK"))
    try:
        sup.extra_feeders(base(EXTRA_FEEDERS=json.dumps([bad]), S2_TGOLD_RS_SECRET="SGOLD"))
    except ValueError as e:
        assert "secret" in str(e).lower()
    else:
        raise AssertionError("a secret in EXTRA_FEEDERS must be refused")


def test_without_the_setting_nothing_changes():
    assert sup.extra_feeders({"FEEDER_SECRET": "SECB"}) == []

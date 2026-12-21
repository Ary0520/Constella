"""C6 (STEP-20): make room on the fee sponsor for stack 2's factory without any basket losing free transactions.

The sponsor trusts at most 4 vault factories and all 4 slots are taken (read 21 Dec 2026). Factories v1 and v2 cannot list their
baskets (no vault_count) and v1 made the Cash Reserve, so only a factory that can list every basket may be retired, and only
after each of its baskets is whitelisted on its own.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sponsor_room import RoomError, plan  # noqa: E402

V1, V2, V3, F1, S2 = "CV1", "CV2", "CV3", "CF1", "CS2"
TRUSTED = [F1, V1, V2, V3]
V3_BASKETS = ["B1", "B2", "B3", "B4", "B5"]


def test_whitelists_every_basket_of_the_retired_factory_before_it_is_untrusted():
    steps = plan(TRUSTED, direct={"WORLD"}, baskets_of={V3: V3_BASKETS}, retire=V3, trust=S2, extra=[S2])
    names = [fn for fn, _ in steps]
    untrust = names.index("untrust_factory")
    assert {a for fn, a in steps[:untrust] if fn == "whitelist_contract"} >= set(V3_BASKETS)
    assert steps[untrust] == ("untrust_factory", V3)
    assert steps[untrust + 1:] == [("trust_factory", S2)] or ("trust_factory", S2) in steps[untrust + 1:]


def test_the_new_factory_itself_is_whitelisted_so_creating_a_basket_on_it_can_be_sponsored():
    steps = plan(TRUSTED, direct=set(), baskets_of={V3: V3_BASKETS}, retire=V3, trust=S2, extra=[S2])
    assert ("whitelist_contract", S2) in steps


def test_refuses_to_retire_a_factory_that_cannot_list_its_baskets():
    with pytest.raises(RoomError, match="cannot list"):
        plan(TRUSTED, direct=set(), baskets_of={V1: None}, retire=V1, trust=S2, extra=[])


def test_refuses_to_retire_a_factory_that_is_not_trusted():
    with pytest.raises(RoomError, match="not trusted"):
        plan([F1, V1, V2], direct=set(), baskets_of={V3: V3_BASKETS}, retire=V3, trust=S2, extra=[])


def test_never_plans_more_trusted_factories_than_the_contract_allows():
    with pytest.raises(RoomError, match="full"):
        plan(TRUSTED, direct=set(), baskets_of={}, retire=None, trust=S2, extra=[])


def test_already_whitelisted_baskets_are_not_sent_again():
    steps = plan(TRUSTED, direct={"B1", "B2", S2}, baskets_of={V3: V3_BASKETS}, retire=V3, trust=S2, extra=[S2])
    sent = [a for fn, a in steps if fn == "whitelist_contract"]
    assert sorted(sent) == ["B3", "B4", "B5"], "the contract refuses a second whitelist of the same address"


def test_a_finished_change_plans_nothing():
    done = [F1, V1, V2, S2]
    assert plan(done, direct=set(V3_BASKETS) | {S2}, baskets_of={V3: V3_BASKETS}, retire=V3, trust=S2, extra=[S2]) == []


def test_resumes_after_the_untrust_step():
    steps = plan([F1, V1, V2], direct=set(V3_BASKETS) | {S2}, baskets_of={V3: V3_BASKETS}, retire=V3, trust=S2, extra=[S2])
    assert steps == [("trust_factory", S2)]

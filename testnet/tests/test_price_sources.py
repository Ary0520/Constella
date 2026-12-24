"""24 Dec 2026: gold was paused by a frozen feed and bitcoin lost its price for hours a day. The repair tool must never act on
prices that still disagree, and never slip a new price source in without the 48-hour notice."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import price_sources as ps  # noqa: E402

NOW = 1_798_130_000


def src(price, age=60, active=True, limit=10_800, sid="A"):
    return {"source_id": sid, "price": price, "timestamp": NOW - age, "is_active": active, "staleness_limit_seconds": limit}


def test_the_frozen_gold_price_would_still_be_refused():
    assert "3.03%" in ps.disagreement([src(36_785_000_000), src(35_706_629_642)], 300, NOW)   # 3.0201%, rounded up
    assert ps.disagreement([src(36_690_393_455), src(36_469_360_001)], 300, NOW) is None   # 0.61%, the repaired feed


def test_exactly_at_the_limit_passes_and_one_step_over_does_not():
    assert ps.disagreement([src(10_000), src(10_300)], 300, NOW) is None
    assert ps.disagreement([src(1_000_000), src(1_030_001)], 300, NOW)


def test_stale_inactive_missing_or_future_prices_do_not_count():
    for bad in (src(100, age=10_801), src(100, active=False), src(0), src(100, age=-5)):
        assert "only 1" in ps.disagreement([src(100), bad], 300, NOW)


def test_a_new_source_is_only_proposed_while_the_notice_applies():
    assert ps.proposal_refusal(priced=True, exists=False, pending=False) is None
    assert "48-hour" in ps.proposal_refusal(priced=False, exists=False, pending=False)
    assert ps.proposal_refusal(True, True, False) and ps.proposal_refusal(True, False, True)


def test_limits_match_the_source_it_replaces():
    from stack2_deploy import SOURCES
    old = next(s for s in SOURCES if s.source_id == ps.OLD)
    assert ps.STALENESS == old.staleness and len(ps.NEW) <= 32

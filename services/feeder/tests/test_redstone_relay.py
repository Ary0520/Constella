"""Second USTRY source on testnet (step 16): RedStone's MAINNET USTRY price
(verified on chain by RedStone's 3-of-5 signers in adapter CA526Y...XUSG),
relayed to testnet by its own feeder key. Contracts cannot read across networks,
and RedStone's gateway needs an API key (403, 3 Dec), so the mainnet adapter is
the source. Values below were read from that adapter on 3 Dec 2026."""
import pytest

from constella_feeder.pricing import GateRejected, USTRY_MAX_JUMP_BPS
from constella_feeder.redstone import redstone_cross_usdc

USTRY = {"price": 108_240_600, "package_timestamp": 1_796_297_340_000, "write_timestamp": 1_796_297_345_000}
USDC = {"price": 99_979_805, "package_timestamp": 1_796_307_194_000, "write_timestamp": 1_796_307_200_000}


def test_cross_rates_through_redstones_own_usdc_and_rounds_down():
    u = redstone_cross_usdc(USTRY, USDC)
    # 1.08240600 / 0.99979805 = 1.0826246... USDC per USTRY -> 7 decimals, rounded down
    assert u.price == 10_826_246
    assert u.timestamp == 1_796_297_340  # the staler leg, in seconds


def test_a_missing_or_zero_leg_is_refused():
    with pytest.raises(GateRejected):
        redstone_cross_usdc(USTRY, {**USDC, "price": 0})
    with pytest.raises(GateRejected):
        redstone_cross_usdc({**USTRY, "price": 0}, USDC)
    with pytest.raises(GateRejected):
        redstone_cross_usdc(None, USDC)


def test_the_bond_sanity_band_applies():
    with pytest.raises(GateRejected):
        redstone_cross_usdc({**USTRY, "price": 160_000_000}, USDC)  # 1.60


def test_the_kind_uses_the_bond_jump_limit(monkeypatch):
    from constella_feeder import main
    monkeypatch.setattr(main, "read_redstone_mainnet", lambda feed, env: USTRY if feed == "USTRY" else USDC)
    upd, label, jump = main.derive({"FEEDER_KIND": "redstone_mainnet", "REDSTONE_FEED": "USTRY"})
    assert upd.price == 10_826_246 and jump == USTRY_MAX_JUMP_BPS and "RedStone" in label


def test_a_new_usdc_leg_with_the_same_ustry_observation_keeps_the_onchain_value(monkeypatch):
    """Live 3 Dec 14:52 UTC: RedStone's USDC moved while USTRY did not, so the cross
    price changed under the same (staler-leg) timestamp and the gate refused. Same
    USTRY observation = nothing new to publish: skip, never refuse, never restate."""
    from constella_feeder import main
    from constella_feeder.pricing import OnChain
    upd = redstone_cross_usdc(USTRY, USDC)
    cur = OnChain(price=upd.price + 15, timestamp=upd.timestamp)
    assert main.decide_for("redstone_mainnet", upd, cur, upd.timestamp + 60, USTRY_MAX_JUMP_BPS) == "skip"
    # Other kinds keep the strict rule.
    with pytest.raises(GateRejected):
        main.decide_for("ecb_eurc", upd, cur, upd.timestamp + 60, 500)

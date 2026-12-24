"""Step 20 (21 Dec 2026): test gold's second price is Reflector's FX feed (an operator independent of RedStone),
relayed because our oracle can't read it directly (Reflector FX quotes in USD and has no USDC key to cross-rate through).
Reflector FX freezes at weekends, which is why its source is registered with a 74-hour limit."""
import pytest

from constella_feeder import main
from constella_feeder.pricing import GateRejected, profile_for
from constella_feeder.reflector import REFLECTOR_FX_MAINNET, reflector_usd

GOLD = {"price": 365_277_166_900_000_000, "timestamp": 1_797_840_000}   # 3,652.771669 USD per ounce, 14 decimals


def test_a_reflector_price_becomes_oracle_units_dated_by_reflector():
    u = reflector_usd(GOLD, 14, profile_for("GOLD"))
    assert (u.price, u.timestamp) == (36_527_716_690, 1_797_840_000)


def test_a_missing_or_broken_price_is_refused():
    with pytest.raises(GateRejected):
        reflector_usd(None, 14, profile_for("GOLD"))
    with pytest.raises(GateRejected):
        reflector_usd({"price": 0, "timestamp": 1}, 14, profile_for("GOLD"))
    with pytest.raises(GateRejected, match="outside"):
        reflector_usd(GOLD, 12, profile_for("GOLD"))   # wrong decimals: 100 times too much


def test_the_feeder_runs_the_new_kind(monkeypatch):
    asked = []
    monkeypatch.setattr(main, "read_reflector_mainnet", lambda asset, env: asked.append(asset) or (GOLD, 14))
    update, what, jump = main.derive({"FEEDER_KIND": "reflector_fx", "REFLECTOR_ASSET": "XAU", "FEEDER_PROFILE": "GOLD"})
    assert asked == ["XAU"] and update.price == 36_527_716_690 and jump == profile_for("GOLD").max_jump_bps
    assert "Reflector mainnet" in what


def test_it_reads_reflectors_mainnet_feed(monkeypatch):
    """24 Dec 2026: the testnet feed repeated one gold price for hours with fresh timestamps, until the price contract paused gold."""
    import stellar_sdk
    seen = {}

    class Server:
        def __init__(self, url):
            seen["rpc"] = url

        def simulate_transaction(self, tx):
            op = tx.transaction.operations[0].host_function.invoke_contract
            seen["contract"] = stellar_sdk.Address.from_xdr_sc_address(op.contract_address).address
            seen["passphrase"] = tx.network_passphrase
            raise GateRejected("stop here")

    monkeypatch.setattr(stellar_sdk, "SorobanServer", Server)
    with pytest.raises(GateRejected, match="stop here"):
        main.read_reflector_mainnet("XAU", {})
    assert seen == {"rpc": main.NETWORKS["mainnet"].rpc_url, "contract": REFLECTOR_FX_MAINNET,
                    "passphrase": stellar_sdk.Network.PUBLIC_NETWORK_PASSPHRASE}

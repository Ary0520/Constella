import pytest

from constella_relayer.accounts import RateLimiter
from constella_relayer.faucet import Faucet, parse_address
from constella_relayer.gateway import Rejected


def test_the_faucet_refuses_mainnet():
    with pytest.raises(ValueError, match="test networks only"):
        Faucet(None, "Public Global Stellar Network ; September 2015", "S" + "A" * 55, "C", 1, RateLimiter(1, 1), RateLimiter(1, 1))


def test_addresses_are_validated():
    assert parse_address("GAD5SR3CXQLQUU64C6MN7VKRXRY5WCWYB3HT5JQI6NHV6BYX3MI5QRHF")
    assert parse_address("CBVEAQSRMIIH5CGQWWVKWX3JRAT6RAKXOCZBABHIV4QCELLEU6E675Z4")
    for bad in [None, "", "hello", "GAD5SR3CXQLQ"]:
        with pytest.raises(Rejected):
            parse_address(bad)


def test_limits_apply_before_anything_is_sent():
    from stellar_sdk import Keypair
    f = Faucet(None, "Test SDF Network ; September 2015", Keypair.random().secret, "C", 1,
               RateLimiter(1, 10, clock=lambda: 0.0), RateLimiter(3, 10, clock=lambda: 0.0))
    f.per_address.count("GADDR")
    with pytest.raises(Rejected, match="RATE_LIMITED"):
        f.send("GADDR", "1.1.1.1")   # refused before touching the network (server is None)


@pytest.mark.parametrize("left,code", [(5, "FAUCET_EMPTY"), (10 ** 9, "FAUCET_REFUSED"), (None, "FAUCET_REFUSED")])
def test_an_empty_faucet_says_so_instead_of_blaming_the_account(left, code):
    """Live 20 Dec 2026: it ran dry and told new users their account was the problem."""
    from types import SimpleNamespace as N
    from stellar_sdk import Account, Keypair, scval
    me = Keypair.random()

    class Net:
        def load_account(self, a): return Account(a, 1)
        def prepare_transaction(self, tx): raise RuntimeError("balance is not sufficient")
        def simulate_transaction(self, tx):
            if left is None: raise RuntimeError("down")
            return N(results=[N(xdr=scval.to_int128(left).to_xdr())])
    f = Faucet(Net(), "Test SDF Network ; September 2015", me.secret, "CBIELTK6YBZJU5UP2WWQEUCYKLPU6AUNZ2BQ4WWFEIE3USCIHMXQDAMA", 1000,
               RateLimiter(1, 10, clock=lambda: 0.0), RateLimiter(3, 10, clock=lambda: 0.0))
    with pytest.raises(Rejected) as e:
        f.send(Keypair.random().public_key, "1.1.1.1")
    assert e.value.code == code


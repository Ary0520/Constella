"""Step 11: completing CCTP transfers into Stellar (relayer side).

The relayer fetches Circle's attestation for a burn on another chain and
submits CctpForwarder.mint_and_forward itself (the user pays nothing on
Stellar). It only submits a message addressed to Stellar (domain 27) whose
mint recipient AND destination caller are the forwarder, with a valid forward
hook; anything else is refused (Circle docs: other routes strand funds)."""
from __future__ import annotations

import pytest
from stellar_sdk import StrKey

from constella_relayer.bridge import Bridge, FORWARDER, TOKEN_MESSENGER_MINTER, parse_message
from constella_relayer.gateway import Rejected

FWD = StrKey.decode_contract(FORWARDER)
TMM = StrKey.decode_contract(TOKEN_MESSENGER_MINTER)
RECIPIENT = "CDAJDSXBYMHJMGL35WXL73MDRLPLFOSEM4MZ4VZRWNY6F7XMFGAP4QQS"


def hook(recipient: str = RECIPIENT, magic: bytes = bytes(24)) -> bytes:
    r = recipient.encode()
    return magic + (0).to_bytes(4, "big") + len(r).to_bytes(4, "big") + r


def message(dest=27, recipient=TMM, caller=FWD, mint_recipient=FWD, amount=1_000_000, fee=100, hook_data=None) -> bytes:
    body = ((1).to_bytes(4, "big") + bytes(12) + bytes.fromhex("036CbD53842c5426634e7929541eC2318f3dCF7e") + mint_recipient
            + amount.to_bytes(32, "big") + bytes(32) + (500).to_bytes(32, "big") + fee.to_bytes(32, "big") + (99).to_bytes(32, "big")
            + (hook() if hook_data is None else hook_data))
    header = ((1).to_bytes(4, "big") + (6).to_bytes(4, "big") + dest.to_bytes(4, "big") + bytes(range(32)) + bytes(32)
              + recipient + caller + (1000).to_bytes(4, "big") + (1000).to_bytes(4, "big"))
    return header + body


def test_a_message_for_stellar_parses_to_its_recipient_and_the_amount_that_arrives():
    m = parse_message(message())
    assert m.source_domain == 6 and m.recipient == RECIPIENT
    assert m.stellar_amount == (1_000_000 - 100) * 10, "fee taken at mint; Stellar has 7 decimals"


@pytest.mark.parametrize("bad", [
    dict(dest=0),                                      # not to Stellar
    dict(mint_recipient=bytes(32)),                    # funds would not reach the forwarder
    dict(caller=bytes(32)),                            # destination caller is not the forwarder
    dict(recipient=bytes(32)),                         # not addressed to Stellar's TokenMessengerMinter
    dict(hook_data=hook(magic=b"cctp-forward" + bytes(12))),  # Circle Forwarding-Service hook: wrong format
    dict(hook_data=hook(recipient="0xd16eEDe4a5871b4A8f8195078219Ad72565E5c83")),  # not a Stellar address
    dict(hook_data=b""),                               # no recipient at all
])
def test_anything_else_is_refused(bad):
    with pytest.raises(Rejected):
        parse_message(message(**bad))


class FakeIris:
    def __init__(self, status="complete"):
        self.status, self.calls = status, 0

    def __call__(self, domain, tx):
        self.calls += 1
        if self.status != "complete":
            return {"messages": [{"status": "pending_confirmations", "message": "0x", "attestation": "PENDING"}]}
        return {"messages": [{"status": "complete", "message": "0x" + message().hex(), "attestation": "0x" + "ab" * 65}]}


def test_complete_waits_for_circle_then_submits_once(tmp_path):
    submitted = []
    iris = FakeIris("pending")
    b = Bridge(str(tmp_path / "b.json"), iris=iris, submit=lambda msg, att: submitted.append((msg, att)) or "txhash")
    tx = "0x" + "11" * 32
    assert b.complete(6, tx)["status"] == "pending"
    iris.status = "complete"
    out = b.complete(6, tx)
    assert out["status"] == "done" and out["recipient"] == RECIPIENT and out["stellar_tx"] == "txhash"
    assert submitted == [(message(), bytes.fromhex("ab" * 65))]
    again = Bridge(str(tmp_path / "b.json"), iris=iris, submit=lambda *a: pytest.fail("submitted twice"))
    assert again.complete(6, tx)["status"] == "done", "remembered across restarts"


def test_bad_requests_are_refused_before_calling_circle(tmp_path):
    iris = FakeIris()
    b = Bridge(str(tmp_path / "b.json"), iris=iris, submit=lambda *a: "x")
    for domain, tx in [(27, "0x" + "11" * 32), (6, "0x123"), (6, "11" * 32), (99, "0x" + "11" * 32)]:
        with pytest.raises(Rejected):
            b.complete(domain, tx)
    assert iris.calls == 0

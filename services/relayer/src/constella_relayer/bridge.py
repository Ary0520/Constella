"""Step 11: complete Circle CCTP V2 transfers into Stellar.

A user burns USDC on another chain (Base, Ethereum) naming Stellar's
CctpForwarder as mint recipient AND destination caller, with a forward hook
carrying their Stellar address. Circle attests; this module fetches the
attestation and submits `CctpForwarder.mint_and_forward(message, attestation)`
(publicly callable; the relayer pays, so the user needs no XLM). The forwarder
mints native USDC and sends it to the hook's recipient atomically.

Layout (Circle technical guide, big-endian): header 148 bytes - version 4,
sourceDomain 4, destinationDomain 4, nonce 32, sender 32, recipient 32,
destinationCaller 32, minFinalityThreshold 4, finalityThresholdExecuted 4; body
- version 4, burnToken 32, mintRecipient 32, amount 32, messageSender 32,
maxFee 32, feeExecuted 32, expirationBlock 32, hookData. Hook (CctpForwarder):
24 zero bytes, uint32 version 0, uint32 length, recipient strkey (UTF-8).
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.request
from dataclasses import dataclass
from typing import Callable, Optional

from stellar_sdk import StrKey

from .gateway import Rejected

STELLAR_DOMAIN = 27
FORWARDER = "CA66Q2WFBND6V4UEB7RD4SAXSVIWMD6RA4X3U32ELVFGXV5PJK4T4VSZ"  # testnet CctpForwarder (Circle docs)
TOKEN_MESSENGER_MINTER = "CDNG7HXAPBWICI2E3AUBP3YZWZELJLYSB6F5CC7WLDTLTHVM74SLRTHP"  # testnet, the message's recipient
SOURCE_DOMAINS = {0: "Ethereum Sepolia", 6: "Base Sepolia"}
IRIS = "https://iris-api-sandbox.circle.com"
_TX = re.compile(r"^0x[0-9a-fA-F]{64}$")


@dataclass(frozen=True)
class CctpMessage:
    source_domain: int
    nonce: str
    recipient: str        # Stellar address the forwarder pays
    stellar_amount: int   # 7-decimal units that will arrive (amount - fee, x10)
    raw: bytes


def _u(b: bytes) -> int:
    return int.from_bytes(b, "big")


def parse_message(raw: bytes) -> CctpMessage:
    """Validate a CCTP V2 burn message for Stellar via the forwarder."""
    if len(raw) < 148 + 228 + 32:
        raise Rejected("BAD_MESSAGE", "too short for a CCTP V2 burn message with a forward hook")
    fwd = StrKey.decode_contract(FORWARDER)
    dest = _u(raw[8:12])
    if dest != STELLAR_DOMAIN:
        raise Rejected("WRONG_DESTINATION", f"message is for domain {dest}, not Stellar ({STELLAR_DOMAIN})")
    if raw[76:108] != StrKey.decode_contract(TOKEN_MESSENGER_MINTER):
        raise Rejected("WRONG_RECIPIENT", "message is not addressed to Stellar's TokenMessengerMinter")
    if raw[108:140] != fwd:
        raise Rejected("WRONG_CALLER", "destination caller is not the CctpForwarder")
    body = raw[148:]
    if body[36:68] != fwd:
        raise Rejected("WRONG_RECIPIENT", "mint recipient is not the CctpForwarder")
    amount, fee = _u(body[68:100]), _u(body[164:196])
    hook = body[228:]
    if hook[:24] != bytes(24) or _u(hook[24:28]) != 0:
        raise Rejected("BAD_HOOK", "not a CctpForwarder hook (24 zero bytes, version 0)")
    n = _u(hook[28:32])
    try:
        recipient = hook[32:32 + n].decode()
    except UnicodeDecodeError:
        raise Rejected("BAD_HOOK", "recipient is not UTF-8") from None
    if len(hook) < 32 + n or not (StrKey.is_valid_contract(recipient) or StrKey.is_valid_ed25519_public_key(recipient)):
        raise Rejected("BAD_HOOK", "forward recipient is not a Stellar address")
    if fee > amount:
        raise Rejected("BAD_MESSAGE", "fee above amount")
    return CctpMessage(source_domain=_u(raw[4:8]), nonce=raw[12:44].hex(), recipient=recipient,
                       stellar_amount=(amount - fee) * 10, raw=raw)


def iris_fetch(domain: int, tx: str) -> dict:
    req = urllib.request.Request(f"{IRIS}/v2/messages/{domain}?transactionHash={tx}", headers={"User-Agent": "constella-relayer"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code == 404:  # not indexed yet
            return {"messages": []}
        raise


class Bridge:
    """Completes transfers; remembers finished ones (JSON file) so each is submitted once."""

    def __init__(self, path: Optional[str], iris: Callable[[int, str], dict] = iris_fetch,
                 submit: Optional[Callable[[bytes, bytes], str]] = None, clock: Callable[[], float] = time.time):
        self.path, self.iris, self.submit, self.clock = path, iris, submit, clock
        self._lock = threading.Lock()
        self._done: dict[str, dict] = {}
        if path and os.path.exists(path):
            with open(path) as f:
                self._done = json.load(f)

    def _save(self) -> None:
        if self.path:
            tmp = self.path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(self._done, f)
            os.replace(tmp, self.path)

    def complete(self, source_domain: int, tx_hash: str) -> dict:
        if not isinstance(source_domain, int) or source_domain not in SOURCE_DOMAINS:
            raise Rejected("UNSUPPORTED_SOURCE", f"supported source domains: {sorted(SOURCE_DOMAINS)}")
        if not isinstance(tx_hash, str) or not _TX.match(tx_hash):
            raise Rejected("BAD_TX", "tx_hash must be 0x + 64 hex characters")
        key = f"{source_domain}:{tx_hash.lower()}"
        with self._lock:
            if key in self._done:
                return {"status": "done", **self._done[key]}
        msgs = (self.iris(source_domain, tx_hash) or {}).get("messages") or []
        if not msgs or msgs[0].get("status") != "complete":
            return {"status": "pending", "detail": "waiting for Circle's attestation"}
        m = msgs[0]
        raw = bytes.fromhex(str(m["message"]).removeprefix("0x"))
        att = bytes.fromhex(str(m["attestation"]).removeprefix("0x"))
        msg = parse_message(raw)
        with self._lock:
            if key in self._done:
                return {"status": "done", **self._done[key]}
            stellar_tx = self.submit(raw, att) if self.submit else None
            rec = {"recipient": msg.recipient, "stellar_amount": str(msg.stellar_amount), "stellar_tx": stellar_tx,
                   "at": self.clock()}
            self._done[key] = rec
            self._save()
            return {"status": "done", **rec}

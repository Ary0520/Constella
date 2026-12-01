"""Step 11 live proof: USDC from Base Sepolia into a Constella account on Stellar
testnet through Circle CCTP V2 and the HOSTED relayer.

  1. a fresh Constella smart account (factory) is the recipient (C... address)
  2. the testnet EVM key (~/.config/constella/testnet/evm_bridge_key.json, funded
     by the owner from faucets) approves USDC and burns it with
     depositForBurnWithHook: mintRecipient = destinationCaller = Stellar's
     CctpForwarder, hookData = the account (Circle 'Hook format')
  3. the relayer's /bridge/complete waits for Circle's attestation and submits
     CctpForwarder.mint_and_forward (the user pays nothing on Stellar)
  4. the account's USDC balance rose by (amount - Circle fee) x 10 (7 decimals)

  python testnet/e2e_bridge.py [AMOUNT_USDC=1] [--fast]
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

from eth_abi import encode
from eth_account import Account
from eth_utils import keccak
from stellar_sdk import StrKey, scval

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "testnet"))
import e2e_recovery as R  # noqa: E402  (Ctx, post, account creation)

RPC = "https://sepolia.base.org"
CHAIN_ID, DOMAIN = 84532, 6
USDC = "0x036CbD53842c5426634e7929541eC2318f3dCF7e"
TOKEN_MESSENGER = "0x8FE6B999Dc680CcFDD5Bf7EB0974218be2542DAA"
FORWARDER = "CA66Q2WFBND6V4UEB7RD4SAXSVIWMD6RA4X3U32ELVFGXV5PJK4T4VSZ"
say = lambda *a: print(*a, flush=True)


def rpc(method: str, params: list):
    req = urllib.request.Request(RPC, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 {"Content-Type": "application/json", "User-Agent": "constella-e2e"})
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.loads(r.read())
    if "error" in out:
        raise RuntimeError(f"{method}: {out['error']}")
    return out["result"]


def selector(sig: str) -> bytes:
    return keccak(text=sig)[:4]


def send(acct, to: str, data: bytes) -> str:
    nonce = int(rpc("eth_getTransactionCount", [acct.address, "pending"]), 16)
    gas = int(int(rpc("eth_estimateGas", [{"from": acct.address, "to": to, "data": "0x" + data.hex()}]), 16) * 1.3)
    base = int(rpc("eth_getBlockByNumber", ["latest", False])["baseFeePerGas"], 16)
    tip = 1_000_000  # 0.001 gwei, Base Sepolia
    tx = {"chainId": CHAIN_ID, "nonce": nonce, "to": to, "data": data, "value": 0, "gas": gas,
          "maxFeePerGas": base * 2 + tip, "maxPriorityFeePerGas": tip, "type": 2}
    signed = acct.sign_transaction(tx)
    h = rpc("eth_sendRawTransaction", ["0x" + signed.raw_transaction.hex()])
    for _ in range(60):
        rec = rpc("eth_getTransactionReceipt", [h])
        if rec:
            if int(rec["status"], 16) != 1:
                raise RuntimeError(f"EVM tx failed: {h}")
            return h
        time.sleep(2)
    raise RuntimeError(f"EVM tx not mined: {h}")


def hook(recipient: str) -> bytes:
    r = recipient.encode()
    return bytes(24) + (0).to_bytes(4, "big") + len(r).to_bytes(4, "big") + r


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    usdc = float(args[0]) if args else 1.0
    fast = "--fast" in sys.argv
    amount = round(usdc * 1_000_000)
    key = json.loads((Path.home() / ".config/constella/testnet/evm_bridge_key.json").read_text())
    acct = Account.from_key(key["private_key"])
    bal = int(rpc("eth_call", [{"to": USDC, "data": "0x70a08231" + "00" * 12 + acct.address[2:].lower()}, "latest"]), 16)
    eth = int(rpc("eth_getBalance", [acct.address, "latest"]), 16)
    say(f"EVM {acct.address}: {bal / 1e6} USDC, {eth / 1e18} ETH (Base Sepolia)")
    if bal < amount or eth == 0:
        raise SystemExit("fund it first: faucet.circle.com (Base Sepolia USDC) + a Base Sepolia ETH faucet")

    c = R.Ctx()
    owner = R.SoftwarePasskey()
    account = c.new_account(owner)
    usdc_sac = c.cfg["assets"]["USDC"]
    before = int(c.view(usdc_sac, "balance", [scval.to_address(account)]) or 0)
    say("1. recipient: new Constella account", account)

    fee = 0
    if fast:
        rows = json.loads(urllib.request.urlopen(urllib.request.Request(
            f"https://iris-api-sandbox.circle.com/v2/burn/USDC/fees/{DOMAIN}/27", headers={"User-Agent": "constella-e2e"}), timeout=30).read())
        bps = next(float(r["minimumFee"]) for r in rows if int(r["finalityThreshold"]) == 1000)
        fee = int(amount * bps / 10000) + 1
        fee += fee // 5
    fwd = StrKey.decode_contract(FORWARDER)
    approve = selector("approve(address,uint256)") + encode(["address", "uint256"], [TOKEN_MESSENGER, amount])
    h1 = send(acct, USDC, approve)
    burn = selector("depositForBurnWithHook(uint256,uint32,bytes32,address,bytes32,uint256,uint32,bytes)") + encode(
        ["uint256", "uint32", "bytes32", "address", "bytes32", "uint256", "uint32", "bytes"],
        [amount, 27, fwd, USDC, fwd, fee, 1000 if fast else 2000, hook(account)])
    h2 = send(acct, TOKEN_MESSENGER, burn)
    say(f"2. approved ({h1[:12]}) and burned {usdc} USDC on Base Sepolia ({'fast' if fast else 'standard'}): {h2}")

    t0 = time.time()
    while True:
        out = R.post(c.rel + "/bridge/complete", {"source_domain": DOMAIN, "tx_hash": h2})
        if out["status"] == "done":
            break
        if time.time() - t0 > 40 * 60:
            raise SystemExit("Circle did not attest within 40 minutes")
        time.sleep(20)
    say(f"3. relayer completed it on Stellar after {int(time.time() - t0)} s: tx {out['stellar_tx']} -> {out['recipient']}")
    assert out["recipient"] == account

    after = int(c.view(usdc_sac, "balance", [scval.to_address(account)]) or 0)
    got = after - before
    say(f"4. account USDC +{got / 1e7} (expected {int(out['stellar_amount']) / 1e7})")
    assert got == int(out["stellar_amount"]) and got > 0
    say("BRIDGE OK", account)


if __name__ == "__main__":
    main()

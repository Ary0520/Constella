/**
 * Step 11: bring USDC from another chain into Constella (Circle CCTP V2).
 * The source chain burns USDC; Circle attests; on Stellar the CctpForwarder
 * mints native USDC and forwards it to the user's account (a passkey C... or a
 * wallet G...). Facts: developers.circle.com/cctp/references/stellar and
 * stellar-contracts (testnet), checked 1 Dec 2026.
 *
 * Safety (Circle docs): if mintRecipient or destinationCaller is anything but
 * the CctpForwarder, the funds are permanently stuck. This module is the only
 * place that builds the burn, and it always names the forwarder for both.
 */
import { StrKey } from "@stellar/stellar-sdk";
import { encodeFunctionData, parseAbi, type Hex } from "viem";

export const STELLAR_DOMAIN = 27;
export const CCTP = {
  stellar: {
    forwarder: "CA66Q2WFBND6V4UEB7RD4SAXSVIWMD6RA4X3U32ELVFGXV5PJK4T4VSZ",
    tokenMessengerMinter: "CDNG7HXAPBWICI2E3AUBP3YZWZELJLYSB6F5CC7WLDTLTHVM74SLRTHP",
    messageTransmitter: "CBJ6MTCKKZG73PMDZCJMSFRD7DQEMI4FKDH7CGDSV4W6FHCRBCQAVVJY",
  },
  evm: {
    "base-sepolia": { name: "Base Sepolia", chainId: 84532, domain: 6, usdc: "0x036CbD53842c5426634e7929541eC2318f3dCF7e",
                      tokenMessenger: "0x8FE6B999Dc680CcFDD5Bf7EB0974218be2542DAA", explorer: "https://sepolia.basescan.org/tx/" },
    "ethereum-sepolia": { name: "Ethereum Sepolia", chainId: 11155111, domain: 0, usdc: "0x1c7D4B196Cb0C7B01d743Fbc6116a902379C7238",
                          tokenMessenger: "0x8FE6B999Dc680CcFDD5Bf7EB0974218be2542DAA", explorer: "https://sepolia.etherscan.io/tx/" },
  },
  iris: "https://iris-api-sandbox.circle.com",
} as const;
export type Source = keyof typeof CCTP.evm;

export const TOKEN_MESSENGER_ABI = parseAbi([
  "function depositForBurnWithHook(uint256 amount, uint32 destinationDomain, bytes32 mintRecipient, address burnToken, bytes32 destinationCaller, uint256 maxFee, uint32 minFinalityThreshold, bytes hookData)",
]);
export const ERC20_ABI = parseAbi([
  "function approve(address spender, uint256 amount) returns (bool)",
  "function allowance(address owner, address spender) view returns (uint256)",
  "function balanceOf(address owner) view returns (uint256)",
]);

const isStellarAddress = (s: string) => StrKey.isValidContract(s) || StrKey.isValidEd25519PublicKey(s);

export function contractToBytes32(strkey: string): Hex {
  if (!StrKey.isValidContract(strkey)) throw new Error("not a Stellar contract address");
  return ("0x" + Array.from(StrKey.decodeContract(strkey), (b) => b.toString(16).padStart(2, "0")).join("")) as Hex;
}

/** CctpForwarder hook: bytes24 zero magic | uint32 version 0 | uint32 length | recipient strkey (UTF-8). */
export function forwardHook(recipient: string): Uint8Array {
  if (!isStellarAddress(recipient)) throw new Error("The recipient must be a Stellar account (G…) or contract (C…).");
  const r = new TextEncoder().encode(recipient);
  const out = new Uint8Array(32 + r.length);
  new DataView(out.buffer).setUint32(28, r.length, false);
  out.set(r, 32);
  return out;
}

/** What a person typed (USDC) -> 6-decimal EVM units. */
export function toBurnUnits(text: string): bigint {
  const m = /^(\d+)(?:\.(\d{0,6}))?$/.exec(text.trim());
  if (!m) throw new Error("Enter an amount with at most 6 decimals, like 25 or 10.5.");
  const units = BigInt(m[1]) * 1_000_000n + BigInt((m[2] ?? "").padEnd(6, "0"));
  if (units <= 0n) throw new Error("Enter an amount above zero.");
  return units;
}

/** CCTP amounts are 6-decimal; Stellar mints x10 (7 decimals). */
export const stellarUnits = (burnUnits: bigint) => burnUnits * 10n;

export interface BurnInput { source: Source; amount: bigint; recipient: string; fast: boolean; maxFee: bigint }

/** The depositForBurnWithHook call to sign in the user's EVM wallet. */
export function burnCall(i: BurnInput): { to: Hex; data: Hex } {
  const src = CCTP.evm[i.source];
  if (!src) throw new Error("Unsupported source chain.");
  if (i.amount <= 0n) throw new Error("Amount must be above zero.");
  if (!i.fast && i.maxFee !== 0n) throw new Error("Standard transfers carry no fee.");
  const fwd = contractToBytes32(CCTP.stellar.forwarder);
  const hook = forwardHook(i.recipient);
  const data = encodeFunctionData({
    abi: TOKEN_MESSENGER_ABI, functionName: "depositForBurnWithHook",
    args: [i.amount, STELLAR_DOMAIN, fwd, src.usdc as Hex, fwd, i.maxFee, i.fast ? 1000 : 2000,
           ("0x" + Array.from(hook, (b) => b.toString(16).padStart(2, "0")).join("")) as Hex],
  });
  return { to: src.tokenMessenger as Hex, data };
}

export function approveCall(source: Source, amount: bigint): { to: Hex; data: Hex } {
  const src = CCTP.evm[source];
  return { to: src.usdc as Hex, data: encodeFunctionData({ abi: ERC20_ABI, functionName: "approve", args: [src.tokenMessenger as Hex, amount] }) };
}

/** Circle's current Fast Transfer fee (bps of the amount) for source -> Stellar; never hardcoded. */
export async function fastFee(source: Source, amount: bigint): Promise<bigint> {
  const r = await fetch(`${CCTP.iris}/v2/burn/USDC/fees/${CCTP.evm[source].domain}/${STELLAR_DOMAIN}`);
  const rows: any[] = await r.json();
  const fast = rows.find((x) => Number(x.finalityThreshold) === 1000);
  if (!fast) throw new Error("Fast transfer is not available for this route right now; use standard.");
  const bps = Number(fast.minimumFee);
  // fee = amount * bps / 10000, rounded up, plus a 20% buffer (Circle: don't hardcode, keep a margin)
  const fee = (amount * BigInt(Math.round(bps * 100)) + 999_999n) / 1_000_000n;
  return fee + fee / 5n + 1n;
}

export interface PendingBridge { source: Source; tx: string; basket?: string; owner: string }

/** A transfer in flight, kept in this browser so closing the page loses nothing:
 * reopening /bring finishes it (relayer completes the mint) and deposits it. */
export function pendingBridge(kv: { getItem(k: string): string | null; setItem(k: string, v: string): void; removeItem(k: string): void }) {
  const K = "constella-app-bridge";
  return {
    load(): PendingBridge | null {
      try {
        const p = JSON.parse(kv.getItem(K) ?? "null");
        if (!p || !(p.source in CCTP.evm) || !/^0x[0-9a-fA-F]{64}$/.test(p.tx) || typeof p.owner !== "string") return null;
        return { source: p.source, tx: p.tx, owner: p.owner, ...(p.basket ? { basket: String(p.basket) } : {}) };
      } catch { return null; }
    },
    save(p: PendingBridge) { try { kv.setItem(K, JSON.stringify(p)); } catch { /* storage blocked */ } },
    clear() { try { kv.removeItem(K); } catch { /* */ } },
  };
}

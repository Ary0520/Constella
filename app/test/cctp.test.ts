/** Step 11: bring USDC from another chain (Circle CCTP V2 -> Stellar). Every byte
 * the user's EVM wallet signs is built here; a wrong recipient or caller means
 * funds stuck forever (Circle docs), so the forwarder is enforced. */
import { StrKey } from "@stellar/stellar-sdk";
import { decodeFunctionData } from "viem";
import { burnCall, CCTP, forwardHook, contractToBytes32, toBurnUnits, stellarUnits, TOKEN_MESSENGER_ABI } from "../src/core/cctp";

const PASSKEY_ACCOUNT = "CDAJDSXBYMHJMGL35WXL73MDRLPLFOSEM4MZ4VZRWNY6F7XMFGAP4QQS";
const G = "GAD5SR3CXQLQUU64C6MN7VKRXRY5WCWYB3HT5JQI6NHV6BYX3MI5QRHF";

describe("forward hook (Circle 'Hook format')", () => {
  it("24 zero bytes, uint32 version 0, uint32 length, then the strkey as UTF-8", () => {
    const h = forwardHook(PASSKEY_ACCOUNT);
    expect(h.length).toBe(32 + 56);
    expect(Array.from(h.slice(0, 24)).every((b) => b === 0)).toBe(true);
    expect(Array.from(h.slice(24, 28))).toEqual([0, 0, 0, 0]);
    expect(Array.from(h.slice(28, 32))).toEqual([0, 0, 0, 56]);
    expect(new TextDecoder().decode(h.slice(32))).toBe(PASSKEY_ACCOUNT);
    expect(new TextDecoder().decode(forwardHook(G).slice(32))).toBe(G);
  });
  it("refuses anything that is not a Stellar account or contract address", () => {
    for (const bad of ["", "0xd16eEDe4a5871b4A8f8195078219Ad72565E5c83", "CDAJDSXB", "SBAD"]) expect(() => forwardHook(bad), bad).toThrow();
  });
});

describe("amounts", () => {
  it("EVM USDC has 6 decimals, Stellar 7: 1 USDC = 1,000,000 burned = 10,000,000 minted", () => {
    expect(toBurnUnits("1")).toBe(1_000_000n);
    expect(toBurnUnits("12.345678")).toBe(12_345_678n);
    expect(stellarUnits(1_000_000n)).toBe(10_000_000n);
    for (const bad of ["0", "-1", "1.0000001", "abc"]) expect(() => toBurnUnits(bad), bad).toThrow();
  });
});

describe("the burn the user signs", () => {
  it("names the CctpForwarder as BOTH mint recipient and destination caller, Stellar domain 27", () => {
    const c = burnCall({ source: "base-sepolia", amount: 1_000_000n, recipient: PASSKEY_ACCOUNT, fast: true, maxFee: 500n });
    expect(c.to).toBe(CCTP.evm["base-sepolia"].tokenMessenger);
    const d = decodeFunctionData({ abi: TOKEN_MESSENGER_ABI, data: c.data });
    expect(d.functionName).toBe("depositForBurnWithHook");
    const [amount, domain, mintRecipient, burnToken, destinationCaller, maxFee, finality, hook] = d.args as unknown as any[];
    const fwd = contractToBytes32(CCTP.stellar.forwarder);
    expect([amount, domain, mintRecipient, destinationCaller]).toEqual([1_000_000n, 27, fwd, fwd]);
    expect(burnToken.toLowerCase()).toBe(CCTP.evm["base-sepolia"].usdc.toLowerCase());
    expect([maxFee, finality]).toEqual([500n, 1000]);
    expect(hook.toLowerCase()).toBe("0x" + Buffer.from(forwardHook(PASSKEY_ACCOUNT)).toString("hex"));
  });
  it("standard transfers use finality 2000 and no fee", () => {
    const d = decodeFunctionData({ abi: TOKEN_MESSENGER_ABI, data: burnCall({ source: "ethereum-sepolia", amount: 5n, recipient: G, fast: false, maxFee: 0n }).data });
    expect([(d.args as unknown as any[])[5], (d.args as unknown as any[])[6]]).toEqual([0n, 2000]);
  });
  it("refuses a fee on a free standard transfer, a zero amount, or an unknown chain", () => {
    expect(() => burnCall({ source: "base-sepolia", amount: 5n, recipient: G, fast: false, maxFee: 1n })).toThrow(/no fee/);
    expect(() => burnCall({ source: "base-sepolia", amount: 0n, recipient: G, fast: true, maxFee: 1n })).toThrow();
    expect(() => burnCall({ source: "polygon" as any, amount: 5n, recipient: G, fast: true, maxFee: 1n })).toThrow();
  });
  it("the forwarder's bytes32 is its raw contract id", () => {
    expect(contractToBytes32(CCTP.stellar.forwarder)).toBe("0x" + Buffer.from(StrKey.decodeContract(CCTP.stellar.forwarder)).toString("hex"));
  });
});

describe("a transfer in flight survives closing the page", () => {
  it("is remembered with its basket until finished, and ignores garbage", async () => {
    const { pendingBridge } = await import("../src/core/cctp");
    const { memoryStore } = await import("../src/core/accounts");
    const kv = memoryStore();
    const p = pendingBridge(kv);
    expect(p.load()).toBeNull();
    const tx = "0x" + "ab".repeat(32);
    p.save({ source: "base-sepolia", tx, basket: PASSKEY_ACCOUNT, owner: G });
    expect(p.load()).toEqual({ source: "base-sepolia", tx, basket: PASSKEY_ACCOUNT, owner: G });
    p.clear();
    expect(p.load()).toBeNull();
    for (const bad of ["{", "null", '{"source":"polygon","tx":"0x1"}', JSON.stringify({ source: "base-sepolia", tx: "0x12", owner: G })]) {
      kv.setItem("constella-app-bridge", bad);
      expect(p.load(), bad).toBeNull();
    }
  });
});

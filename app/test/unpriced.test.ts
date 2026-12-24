/** 24 Dec 2026: gold and bitcoin lost their testnet price, the World Reserve could not total itself, and that one basket blanked
 * everyone's whole Home screen with "HostError: Error(Contract, #10)". */
import { describe, expect, it } from "vitest";
import { basketStatus } from "../src/core/vaults";
import { homeTotals, readEach } from "../src/core/home";
import { orUnpriced, readPosition } from "../src/core/vaults";

const NO_PRICE = new Error("total_assets: HostError: Error(Contract, #10)");
const USER = "GBBD47IF6LWK7P7MDEVSCWR7DPUWV3NY3DTQEVFL4NAT4AQH3ZLLFLA5";

describe("a basket without a price", () => {
  it("has an unknown value, and any other failure is still a failure", async () => {
    expect(await orUnpriced(Promise.reject(NO_PRICE))).toBeNull();
    expect(await orUnpriced(Promise.resolve(5n))).toBe(5n);
    await expect(orUnpriced(Promise.reject(new Error("Error(Contract, #100)")))).rejects.toThrow("#100");
    await expect(orUnpriced(Promise.reject(new Error("fetch failed")))).rejects.toThrow("fetch failed");
  });
  it("keeps the shares someone holds, with no made-up $0", async () => {
    const chain = { view: async (_: string, fn: string) => { if (fn === "balance") return 70n; throw NO_PRICE; } } as any;
    expect(await readPosition(chain, "C", USER)).toEqual({ shares: 70n, value: null, locked: 0n, lockedValue: 0n });
    const none = { view: async () => 0n } as any;
    expect((await readPosition(none, "C", USER)).value).toBe(0n); // no shares are worth nothing, priced or not
  });
  it("says a price is unavailable, never that the basket is empty", () => {
    expect(basketStatus({ paused: false, totalAssets: null, sleeves: [] })).toEqual({ kind: "warn", text: "A price is unavailable" });
  });
});

describe("Home", () => {
  it("adds up what has a price and says how many baskets it left out", () => {
    const row = (value: bigint | null, shares: bigint) => ({ pos: { value, shares, locked: 0n, lockedValue: 0n } });
    expect(homeTotals([row(100n, 1n), row(null, 5n), row(0n, 0n)])).toEqual({ total: 100n, held: 2, unpriced: 1 });
  });
  it("shows the other baskets when one can't be read at all", async () => {
    const r = await readEach([1, 2, 3], async (n) => { if (n === 2) throw new Error("fetch failed"); return n * 10; });
    expect(r).toEqual({ rows: [10, 30], failed: [2] });
    await expect(readEach([1, 2], async () => { throw new Error("offline"); })).rejects.toThrow("offline"); // all of them: the network
    expect(await readEach([], async () => 1)).toEqual({ rows: [], failed: [] });
  });
});

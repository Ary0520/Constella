import { describe, expect, it } from "vitest";
import { depositOutlook, roomInPool, waitingText, outlookText, type Holding } from "../src/core/room";

const ONE = 10_000_000n, PX = 10_842_216n;
const usd = (n: number) => BigInt(Math.round(n * 1e7));
const quote = (u: bigint, t: bigint, x: bigint) => (x * 997n * t) / (u * 1000n + x * 997n);
const minOut = (x: bigint) => (x * ONE / PX) * 9950n / 10_000n;

describe("how much a market can take at a fair price", () => {
  for (const [u, t] of [[2154.5, 2010.3], [2268.8, 2100], [46_511, 42_971], [1_098_870, 1_015_792]] as const)
    it(`matches the keeper's own rule in a pool of ${u}`, () => {
      const r = roomInPool(usd(u), usd(t), PX, 50);
      expect(quote(usd(u), usd(t), r)).toBeGreaterThanOrEqual(minOut(r) - 2n);
      const more = r + r / 50n + ONE;
      expect(quote(usd(u), usd(t), more)).toBeLessThan(minOut(more));
    });
  it("is zero when the market is off, drained or empty", () => {
    expect(roomInPool(usd(2268.8), usd(1909.7), PX, 50)).toBe(0n);     // too expensive
    expect(roomInPool(usd(3039.67), usd(7.16), 10_684_557n, 50)).toBe(0n); // the drained euro pool of 20 Dec 2026
    expect(roomInPool(0n, 0n, PX, 50)).toBe(0n);
  });
});

const basket = (cash: number, tsy: number, lend: number, room: number): Holding[] => [
  { id: "USDC", target: 6000, value: usd(cash), room: null, cash: true },
  { id: "USTRY", target: 2500, value: usd(tsy), room: usd(room), cash: false },
  { id: "BLEND_USDC_SUPPLY", target: 1500, value: usd(lend), room: null, cash: false }];

describe("what happens to a deposit", () => {
  it("all of it is invested when the market has room", () => {
    const o = depositOutlook(basket(60, 25, 15, 50), usd(100));
    expect(o.waiting).toBe(0n);
    expect(outlookText(o)).toBeNull();
  });
  it("says how much waits, for what, and the most that can go in at once", () => {
    const o = depositOutlook(basket(60, 25, 15, 30), usd(400));   // needs $100 of Treasuries, the market takes $30
    expect(o.waiting).toBe(usd(70));
    expect(o.blocked).toEqual(["USTRY"]);
    expect(o.most).toBe(usd(120));
    const t = outlookText(o)!;
    expect(t).toContain("$70.00"); expect(t).toContain("US Treasuries"); expect(t).toMatch(/waits in dollars/);
  });
  it("counts what is already waiting in the basket", () => {
    const o = depositOutlook(basket(97, 2, 1, 23), usd(100));
    expect(o.waiting).toBe(usd(25));             // 50 wanted - 2 held - 23 of room
    expect(o.most).toBe(0n);                     // the market is already spoken for
  });
  it("a market that is not working is said plainly, with no false promise of 'a few hours'", () => {
    const o = depositOutlook(basket(60, 25, 15, 0), usd(100));
    expect(o.dead).toEqual(["USTRY"]);
    expect(outlookText(o)).toMatch(/can't be bought at a fair price right now/);
    expect(outlookText(o)).not.toMatch(/hours/);
  });
  it("a few cents waiting is not worth a warning", () => {
    expect(outlookText(depositOutlook(basket(60, 25, 15, 24.9), usd(100)))).toBeNull();
  });
  it("an unreadable market is not shown as a working one", () => {
    const h = basket(60, 25, 15, 0); h[1].room = "unknown";
    const o = depositOutlook(h, usd(100));
    expect(o.unknown).toBe(true);
    expect(outlookText(o)).toMatch(/couldn't check/);
  });
  it("an empty basket works", () => {
    expect(depositOutlook(basket(0, 0, 0, 30), usd(100)).waiting).toBe(0n);
    expect(depositOutlook(basket(0, 0, 0, 30), usd(100)).most).toBe(usd(120));
  });
});

it("never promises an instant exit: only part of a basket can leave at once", () => {
  for (const o of [depositOutlook(basket(60, 25, 15, 30), usd(400)), depositOutlook(basket(60, 25, 15, 0), usd(100))]) expect(outlookText(o)).not.toMatch(/any time|instant/i);
});

describe("what a basket says afterwards", () => {
  it("shows the dollars that wait, and for what", () => {
    const t = waitingText(basket(97, 2, 1, 5), 200)!;
    expect(t).toContain("$37.00"); expect(t).toContain("US Treasuries"); expect(t).toContain("lending");
  });
  it("says nothing when it is at its mix", () => { expect(waitingText(basket(60.5, 24.6, 14.9, 5), 200)).toBeNull(); });
  it("says nothing about an empty basket", () => { expect(waitingText(basket(0, 0, 0, 5), 200)).toBeNull(); });
});

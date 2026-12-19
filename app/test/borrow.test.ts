/** Step 18: the numbers a borrower sees. Every one is worked out from what the lending pool itself reports. */
import { borrowRate, BORROW, buildBorrow, buildRepay, friendlyPoolError, fallRoom, loanFrom, loanState, saleValue, lockFor, maxBorrow, monthlyCost, repayAllAmount,
  REPAY, SUPPLY_COLLATERAL, WITHDRAW_COLLATERAL, type Market } from "../src/core/borrow";

const ONE = 10_000_000n, RATE = 1_000_000_000_000n;
const T = "CTREASURY", C = "CCASH", USDC = "CUSDC";
const market = (over: Partial<Market> = {}): Market => ({
  pool: "CPOOL", usdc: USDC, usdcIndex: 0, open: true, rate: { base: 400_000n, one: 400_000n, two: 2_000_000n, three: 10_000_000n, target: 8_000_000n, modifier: ONE },
  supplied: 2_000n * ONE, borrowed: 0n, maxUse: 9_500_000n, dRate: RATE, liability: ONE, usdcPrice: ONE,
  baskets: { [C]: { index: 1, factor: 8_696_000n, price: ONE, bRate: RATE }, [T]: { index: 2, factor: 8_575_000n, price: 10_003_817n, bRate: RATE } }, ...over });

describe("what can I borrow", () => {
  it("offers 70% of the pool's real limit, never more", () => {
    // $100 of the Treasury basket: the pool allows $85.78, the app offers $60.05
    expect(maxBorrow(market(), T, 100n * ONE, loanFrom(market(), {}, {}))).toBe(600_479_114n);
  });
  it("is limited by the money actually in the market", () => {
    expect(maxBorrow(market({ supplied: 10n * ONE }), T, 1_000n * ONE, loanFrom(market(), {}, {}))).toBe(95_000_000n); // 95% of $10
  });
  it("is zero when the basket has no price, the market is closed, or the basket isn't listed", () => {
    const noPrice = market(); noPrice.baskets[T] = { ...noPrice.baskets[T], price: null };
    expect(maxBorrow(noPrice, T, 100n * ONE, loanFrom(noPrice, {}, {}))).toBe(0n);
    expect(maxBorrow(market({ open: false }), T, 100n * ONE, loanFrom(market(), {}, {}))).toBe(0n);
    expect(maxBorrow(market(), "CPRIVATE", 100n * ONE, loanFrom(market(), {}, {}))).toBe(0n);
  });
  it("counts an existing loan", () => {
    const m = market(), loan = loanFrom(m, { 2: 100n * ONE }, { 0: 50n * ONE });
    expect(maxBorrow(m, T, 0n, loan)).toBe(100_479_114n); // 60.05 - 50
    expect(maxBorrow(m, T, 0n, loanFrom(m, { 2: 100n * ONE }, { 0: 80n * ONE }))).toBe(0n); // already past it: never negative
  });
});

describe("how much of the basket gets locked", () => {
  it("locks enough to keep the loan at half the limit, and leaves the rest free", () => {
    const m = market(), s = lockFor(m, T, 40n * ONE, 1_000n * ONE, loanFrom(m, {}, {}));
    expect(Number(s) / 1e7).toBeCloseTo(93.26, 1);          // $40 / (0.5 x 0.8575) at $1.0004 a share
    const after = loanFrom(m, { 2: s }, { 0: 40n * ONE });
    expect(fallRoom(after)).toBeGreaterThanOrEqual(50);
  });
  it("locks everything when the loan needs it, and the result is still inside the 70%", () => {
    const m = market(), free = 100n * ONE, none = loanFrom(m, {}, {}), most = maxBorrow(m, T, free, none);
    expect(lockFor(m, T, most, free, none)).toBe(free);
    const after = loanFrom(m, { 2: free }, { 0: most });
    expect(after.debt * 100n <= after.limit * 70n).toBe(true);
    expect(fallRoom(after)).toBe(30); // more than the whole 25% Treasury part
  });
  it("locks nothing more when what is already locked covers it", () => {
    const m = market(), loan = loanFrom(m, { 2: 1_000n * ONE }, { 0: 10n * ONE });
    expect(lockFor(m, T, 10n * ONE, 500n * ONE, loan)).toBe(0n);
  });
});

describe("what it costs and what is owed", () => {
  it("reads the rate off the pool's own curve", () => {
    expect(borrowRate(market())).toBeCloseTo(4, 6);                                              // nothing lent out
    expect(borrowRate(market({ borrowed: 800n * ONE }))).toBeCloseTo(6, 6);                       // 40% of the way to 80%
    expect(borrowRate(market({ borrowed: 1_600n * ONE }))).toBeCloseTo(8, 6);                     // at the target
    expect(borrowRate(market({ borrowed: 1_750n * ONE }))).toBeCloseTo(18, 6);                    // half way up the steep part
  });
  it("says the cost of a month in dollars", () => { expect(monthlyCost(400n * ONE, 6)).toBe(20_000_000n); }); // $2 on $400
  it("debt includes the interest the pool has added", () => {
    const m = market({ dRate: 1_010_000_000_000n });
    expect(loanFrom(m, {}, { 0: 100n * ONE }).debt).toBe(101n * ONE);
    expect(loanFrom(m, {}, { 0: 1n }).debt).toBe(2n); // rounds up, like the pool
  });
  it("repaying everything asks for a little more than the debt, because it grows until the payment lands", () => {
    const ask = repayAllAmount(100n * ONE);
    expect(ask > 100n * ONE && ask < 101n * ONE).toBe(true);
    expect(repayAllAmount(10n) > 10n).toBe(true);
  });
});

describe("one signature for each action", () => {
  it("borrowing locks first, then borrows", () => {
    const r = buildBorrow(market(), T, 93n * ONE, 40n * ONE);
    expect(r).toEqual([{ type: SUPPLY_COLLATERAL, asset: T, amount: 93n * ONE }, { type: BORROW, asset: USDC, amount: 40n * ONE }]);
    expect(buildBorrow(market(), T, 0n, 40n * ONE)).toHaveLength(1);
  });
  it("repaying everything also unlocks every basket; repaying some unlocks nothing", () => {
    const m = market(), loan = loanFrom(m, { 1: 5n * ONE, 2: 93n * ONE }, { 0: 40n * ONE });
    const all = buildRepay(m, loan, loan.debt, 1_000n * ONE);
    expect(all[0].type).toBe(REPAY);
    expect(all[0].amount > loan.debt).toBe(true);
    expect(all.slice(1).map((r) => [r.type, r.asset])).toEqual([[WITHDRAW_COLLATERAL, C], [WITHDRAW_COLLATERAL, T]]);
    expect(buildRepay(m, loan, 10n * ONE, 1_000n * ONE)).toEqual([{ type: REPAY, asset: USDC, amount: 10n * ONE }]);
  });
});

describe("risk in dollars, not ratios", () => {
  it("says the value at which the basket could start being sold", () => {
    const m = market(), loan = loanFrom(m, { 1: 100n * ONE }, { 0: 35n * ONE });
    expect(Number(saleValue(loan)!.now) / 1e7).toBeCloseTo(100, 4);
    expect(Number(saleValue(loan)!.at) / 1e7).toBeCloseTo(40.25, 1); // 35 / 0.8696
    expect(saleValue(loanFrom(m, { 1: ONE }, {}))).toBeNull();
    const noPrice = market(); noPrice.baskets[C] = { ...noPrice.baskets[C], price: null };
    expect(saleValue(loanFrom(noPrice, { 1: 100n * ONE }, { 0: ONE }))).toBeNull(); // never a number we can't stand behind
  });
  it("grades a loan by how much of the limit it uses", () => {
    const at = (usd: bigint) => loanState(loanFrom(market(), { 1: 100n * ONE }, { 0: usd * ONE }));
    expect([at(0n), at(50n), at(55n), at(73n), at(75n)]).toEqual(["room", "room", "watch", "watch", "act"]);
  });
  it("never asks to take more USDC than the person has when paying everything", () => {
    const m = market(), loan = loanFrom(m, { 2: 93n * ONE }, { 0: 40n * ONE });
    expect(buildRepay(m, loan, loan.debt, 40n * ONE + 5n)[0].amount).toBe(40n * ONE + 5n);
  });
});

describe("plain words when the pool refuses", () => {
  it("explains the refusals a person can meet", () => {
    expect(friendlyPoolError("HostError: Error(Contract, #1205)")).toMatch(/more than this basket can safely cover/);
    expect(friendlyPoolError("HostError: Error(Contract, #1207)")).toMatch(/not enough USDC/i);
    expect(friendlyPoolError("something else")).toBe("something else");
  });
});

/** Step 18: the numbers a borrower sees. Every one is worked out from what the lending pool itself reports. */
import { closeLoan, borrowRate, BORROW, buildBorrow, buildRepay, friendlyPoolError, fallRoom, loanFrom, loanState, saleValue, lockFor, maxBorrow, monthlyCost, planClose, suggest, repayAllAmount, usable,
  REPAY, SUPPLY_COLLATERAL, WITHDRAW_COLLATERAL, type Market } from "../src/core/borrow";

const ONE = 10_000_000n, RATE = 1_000_000_000_000n;
const T = "CTREASURY", C = "CCASH", USDC = "CUSDC";
const market = (over: Partial<Market> = {}): Market => ({
  pool: "CPOOL", usdc: USDC, usdcIndex: 0, open: true, rate: { base: 400_000n, one: 400_000n, two: 2_000_000n, three: 10_000_000n, target: 8_000_000n, modifier: ONE },
  supplied: 2_000n * ONE, borrowed: 0n, maxUse: 9_500_000n, dRate: RATE, liability: ONE, usdcPrice: ONE,
  baskets: { [C]: { index: 1, factor: 8_696_000n, price: ONE, bRate: RATE }, [T]: { index: 2, factor: 8_575_000n, price: 10_003_817n, bRate: RATE } }, ...over });

describe("what can I borrow", () => {
  it("offers 70% of the pool's real limit, never more", () => {
    // $100 of the Treasury basket, 1% kept back: the pool allows $84.92 on the rest, the app offers $59.45
    expect(maxBorrow(market(), T, 100n * ONE, loanFrom(market(), {}, {}))).toBe(594_474_323n);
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

describe("the amount suggested first", () => {
  it("is a round number, at most half of what is offered", () => {
    const usd = (n: number) => BigInt(Math.round(n * 1e7));
    expect([59.42, 1_250, 18.9, 7.3, 2.5, 1.2].map((x) => Number(suggest(usd(x))) / 1e7)).toEqual([25, 600, 9, 3, 1, 0]);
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
    expect(lockFor(m, T, most, free, none)).toBe(usable(m, T, free));
    const after = loanFrom(m, { 2: usable(m, T, free) }, { 0: most });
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

describe("closing a loan when you only have what you borrowed (live 19 Dec 2026: short by $0.000002, basket stuck)", () => {
  const m = market();
  it("always keeps a sliver of the basket unlocked, to cover the interest", () => {
    expect(usable(m, T, 100n * ONE)).toBe(99n * ONE);
    expect(Number(5n * ONE - usable(m, T, 5n * ONE)) / 1e7).toBeCloseTo(0.1, 2);   // at least 10 cents
    expect(usable(m, T, ONE / 100n)).toBe(0n);                                     // a one-cent basket can't back a loan
  });
  it("is one signature when the person has enough", () => {
    const loan = loanFrom(m, { 2: 99n * ONE }, { 0: 40n * ONE });
    expect(planClose(m, loan, { [T]: ONE }, 41n * ONE)).toEqual([{ kind: "pay" }]);
  });
  it("cashes out a little of the unlocked part first when they are short", () => {
    const loan = loanFrom(market({ dRate: 1_000_000_050_000n }), { 2: 99n * ONE }, { 0: 40n * ONE });
    const steps = planClose(m, loan, { [T]: ONE }, 40n * ONE)!;
    expect(steps.map((s) => s.kind)).toEqual(["cash", "pay"]);
    const s: any = steps[0];
    expect(s.basket).toBe(T);
    const got = s.shares * m.baskets[T].price! / ONE;
    expect(40n * ONE + got >= repayAllAmount(loan.debt)).toBe(true);
    expect(got < 2n * ONE / 10n).toBe(true);                                        // cents, not dollars
  });
  it("can pay a spent loan from the basket itself, if what stays locked still covers it on the way", () => {
    const loan = loanFrom(m, { 2: 99n * ONE }, { 0: 40n * ONE });
    expect(planClose(m, loan, { [T]: ONE }, 0n)!.map((s) => s.kind)).toEqual(["unlock", "cash", "pay"]);
    const heavy = loanFrom(m, { 2: 99n * ONE }, { 0: 59n * ONE });
    expect(planClose(m, heavy, { [T]: ONE }, 0n)).toBeNull();                       // it would leave the loan too thin: ask for USDC instead
  });
});

describe("found by an independent review (19 Dec 2026)", () => {
  const m = market(), plenty = { [T]: 1_000n * ONE };
  it("someone whose wallet covers the debt is not told they are short", () => {
    const loan = loanFrom(m, { 2: 200n * ONE }, { 0: 100n * ONE });
    expect(planClose(m, loan, { [T]: ONE }, 100n * ONE + ONE / 10n)).toEqual([{ kind: "pay" }]);
    expect(planClose(m, loan, { [T]: ONE }, 100n * ONE)!.map((s) => s.kind)).toEqual(["cash", "pay"]); // exactly the debt: interest is still running
  });
  it("never offers to cash out more than the basket can pay right now", () => {
    const loan = loanFrom(m, { 2: 99n * ONE }, { 0: 40n * ONE });
    expect(planClose(m, loan, { [T]: ONE }, 0n, { [T]: 10n * ONE })).toBeNull();       // would unlock, then fail to cash out
    expect(planClose(m, loan, { [T]: ONE }, 0n, plenty)!.map((s) => s.kind)).toEqual(["unlock", "cash", "pay"]);
  });

  /** A person, the pool and the basket, as closeLoan sees them. `fail` makes the nth action fail once (a closed prompt). */
  function world(start: { locked: bigint; free: bigint; debt: bigint; usdc: bigint }, fail = -1) {
    const w = { ...start }, did: string[] = []; let n = 0;
    const act = (what: string, f: () => void) => { if (n++ === fail) throw new Error("NotAllowedError"); did.push(what); f(); };
    const io = {
      read: async () => ({ loan: loanFrom(m, w.locked ? { 2: w.locked } : {}, w.debt ? { 0: w.debt } : {}), free: { [T]: w.free }, balance: w.usdc, instant: plenty }),
      unlock: async (_: string, s: bigint) => act("unlock", () => { w.locked -= s; w.free += s; }),
      cash: async (_: string, s: bigint) => act("cash", () => { w.free -= s; w.usdc += s * 10_003_817n / ONE; }),
      pay: async () => act("pay", () => { if (w.usdc < w.debt) throw new Error("#1205"); w.usdc -= w.debt; w.debt = 0n; w.free += w.locked; w.locked = 0n; }),
    };
    return { w, did, io };
  }
  it("stopping half way and trying again never unlocks twice", async () => {
    const { w, did, io } = world({ locked: 99n * ONE, free: ONE, debt: 40n * ONE, usdc: 0n }, 1); // the second prompt is closed
    await expect(closeLoan(m, io)).rejects.toThrow("NotAllowedError");
    expect(did).toEqual(["unlock"]);
    await closeLoan(m, io);
    expect(did).toEqual(["unlock", "cash", "pay"]);
    expect(w).toMatchObject({ debt: 0n, locked: 0n });
    expect(Number(w.free) / 1e7).toBeCloseTo(59.7, 0);  // $40 and a little interest came out of $100, once
  });
  it("covers a shortfall that appears while closing, instead of failing at the last step", async () => {
    const { w, did, io } = world({ locked: 50n * ONE, free: 20n * ONE, debt: 20n * ONE, usdc: 20n * ONE + 50_000n });
    const cash = io.cash; let first = true;
    io.pay = ((pay) => async () => { if (first) { first = false; w.debt += 200_000n; } return pay(); })(io.pay); // interest jumped
    io.cash = cash;
    await expect(closeLoan(m, io)).rejects.toThrow("#1205");
    await closeLoan(m, io);
    expect(did.filter((d) => d === "pay").length).toBeGreaterThan(0);
    expect(w.debt).toBe(0n);
  });
  it("says so when it can't be closed from here", async () => {
    const { io } = world({ locked: 99n * ONE, free: ONE, debt: 59n * ONE, usdc: 0n });
    await expect(closeLoan(m, io)).rejects.toThrow(/short/);
  });
});

describe("plain words when the pool refuses", () => {
  it("explains the refusals a person can meet", () => {
    expect(friendlyPoolError("HostError: Error(Contract, #1205)")).toMatch(/more than this basket can safely cover/);
    expect(friendlyPoolError("HostError: Error(Contract, #1207)")).toMatch(/not enough USDC/i);
    expect(friendlyPoolError("something else")).toBe("something else");
  });
});

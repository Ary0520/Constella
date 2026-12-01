/** Step 13: the Collateral Passport, per basket, from the basket's own on-chain
 * views (redemption capacity, risk sheet, listing kit) and the lender feed. */
import { capacityRows, ltvText } from "../src/core/passport";

const ONE = 10_000_000n;

it("exit capacity: cumulative amounts and shares of the basket", () => {
  const rows = capacityRows({ instant: 85n * ONE, in_24h: 15n * ONE, in_1w: 0n, longer: 0n });
  expect(rows.map((r) => [r.label, r.cumulative, r.pct])).toEqual([
    ["Right now", 85n * ONE, 85], ["Within 24 hours", 100n * ONE, 100], ["Within a week", 100n * ONE, 100], ["Longer", 100n * ONE, 100]]);
  expect(capacityRows({ instant: 0n, in_24h: 0n, in_1w: 0n, longer: 0n }).every((r) => r.pct === 0)).toBe(true);
});

it("loan-to-value in words a lender and a user both read", () => {
  expect(ltvText({ recommended_ltv_bps: 8800, recommended_haircut_bps: 1200 })).toBe("Borrow up to 88% of its value (12% haircut)");
  expect(ltvText({ recommended_ltv_bps: 0, recommended_haircut_bps: 10000 })).toBe("No borrowing power recommended");
});

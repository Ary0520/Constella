// Stella v2 S2V-3 (21 Dec 2026): the data behind an option card. Every number carries its label, source and time; nothing is a
// forecast; peso and real rates stay in their currency; the risk scale uses the harsher of the stress and the worst year.
// Fixture: a real engine /options answer (stack-2 registry, the committed open history, saved Etherfuse rates); its bitcoin
// price series is synthetic, made up for this test.
import { describe, expect, it } from "vitest";
import data from "./fixtures/options.json";
import { compareRows, costsLine, optionCard } from "../src/core/cards";

const [asSaid, half] = (data as any).options;
const powers = { USDC: { can_freeze: true, can_claw_back: false, can_pause: false, can_upgrade: false, source: "x", checked_at: 0 },
  USTRY: { can_freeze: true, can_claw_back: true, can_pause: false, can_upgrade: false, source: "x", checked_at: 0 } } as any;

describe("an option card", () => {
  const c = optionCard(asSaid, powers, 1000);

  it("lists every holding with its share and its limit", () => {
    const btc = c.holdings.find((h) => h.asset === "TBTC")!;
    expect(btc.pct).toBeCloseTo(10.03, 1);
    expect(btc.capPct).toBe(15);
    expect(c.holdings.find((h) => h.asset === "TGOLD")!.capPct).toBe(25);
    expect(c.holdings.find((h) => h.asset === "USDC")!.capPct).toBeNull();
  });

  it("gives each holding's rate with its currency, source and time, and 0% where nothing is paid", () => {
    expect(c.holdings.find((h) => h.asset === "USTRY")!.rate).toMatch(/3\.65% a year in US dollars.*Etherfuse.*21 Dec/);
    expect(c.holdings.find((h) => h.asset === "CETES")!.rate).toMatch(/5\.34% a year in Mexican pesos/);
    expect(c.holdings.find((h) => h.asset === "TBTC")!.rate).toMatch(/No interest/);
  });

  it("sums only the dollar holdings, never shows money, and says it is not a forecast", () => {
    expect(c.ratesLine).toMatch(/0\.91% of the basket a year/);
    expect(c.ratesLine).toMatch(/not a forecast/i);
    expect(`${c.ratesLine} ${c.foreign.join(" ")}`).not.toMatch(/\$\d/);
    expect(c.foreign[0]).toMatch(/peso/);
  });

  it("shows the past as hypothetical and places the risk by the harsher figure", () => {
    expect(c.past!.headline).toMatch(/Hypothetical/);
    const harsher = Math.min(asSaid.history.stress.basket_pct, asSaid.history.worst.pct);
    expect(c.risk.pct).toBeCloseTo(harsher, 5);
    expect(c.risk.scale).toBe("steadier ← → swings more");
  });

  it("says who can freeze each holding, and never reads 'not recorded' as 'no powers'", () => {
    expect(c.holdings.find((h) => h.asset === "USTRY")!.freeze).toMatch(/freeze it and take it back/);
    expect(c.holdings.find((h) => h.asset === "CETES")!.freeze).toMatch(/hasn't been recorded/);
  });

  it("has one line for every cost, true to the contract", () => {
    expect(costsLine(1000, 50)).toBe(
      "Constella keeps 10% of any rise above the basket's previous high (gold, bitcoin and currency gains included), at most 0.2% of the basket a year. Network fees: paid by Constella. Trades: at most 0.5% from the fair price.");
  });
});

describe("compare", () => {
  it("shows only the rows that differ", () => {
    const rows = compareRows(optionCard(asSaid, powers, 1000), optionCard(half, powers, 1000));
    const labels = rows.map((r) => r.label);
    expect(labels).toContain("Test gold (stand-in for tokenized gold)");
    expect(labels).toContain("Instant cash, at least");
    expect(labels).not.toContain("US Treasuries (USTRY)");  // 25% in both
  });
});

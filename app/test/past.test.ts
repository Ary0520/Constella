// Stella v2, S2V-0 (21 Dec 2026): before new baskets move to stack 2, today's Stella shows each basket's past range and a
// stress figure (labelled hypothetical, never a forecast), names the new assets plainly, and suggests starters that exist.
import { describe, expect, it } from "vitest";
import { pastLines, plainReason, startersFor } from "../src/core/stella";

const history = {
  best: { pct: 20.12, from: "2023-09", to: "2024-09" },
  worst: { pct: -7.52, from: "2021-12", to: "2022-12" },
  stress: { basket_pct: -8.95, by_asset: { TGOLD: -12.5, TBTC: -64.23 } },
  without_history: [], start: "2021-12", end: "2026-11",
  note: "Past results, not a forecast: month-end prices from Dec 2021, the basket traded back to its targets each month, before the tokens' own costs.",
  sources: ["US Treasury (public domain)", "National Bank of Ukraine open data (bank.gov.ua/en/open-data)"],
};

describe("the past range", () => {
  it("is labelled hypothetical and never a forecast, with the periods in words", () => {
    const p = pastLines(history)!;
    expect(p.headline).toMatch(/hypothetical/i);
    expect(p.best).toBe("Best 12 months: +20.1% (Sep 2023 to Sep 2024)");
    expect(p.worst).toBe("Worst 12 months: -7.5% (Dec 2021 to Dec 2022)");
    expect(p.note).toMatch(/not a forecast/);
    expect(p.sources).toMatch(/National Bank of Ukraine/);
  });
  it("shows the harsher of the stress and the worst year (review: the stress can be milder)", () => {
    expect(pastLines(history)!.stress).toMatch(/-9\.0%/);
    expect(pastLines({ ...history, stress: { ...history.stress, basket_pct: -2.0 } })!.stress).toMatch(/-7\.5%/);
    expect(pastLines(history)!.stress).toMatch(/they did not/);
  });
  it("says why there is no figure when a holding has no history", () => {
    const p = pastLines({ ...history, best: null, worst: null, without_history: ["TBTC"] })!;
    expect(p.best).toBeNull();
    expect(p.missing).toMatch(/Test bitcoin/);
  });
  it("is absent when the engine sent none", () => {
    expect(pastLines(null)).toBeNull();
  });
});

describe("plain words for stack 2's assets", () => {
  it("names each new asset honestly", () => {
    expect(plainReason("TGOLD")).toMatch(/stand-in/);
    expect(plainReason("TBTC")).toMatch(/stand-in/);
    expect(plainReason("CETES")).toMatch(/peso/);
    expect(plainReason("TESOURO")).toMatch(/real/);
  });
});

describe("starters", () => {
  it("only suggest what the stack can build", () => {
    for (const goal of ["runway", "savings", "reserve", "exploring"]) {
      expect(startersFor(2, goal).join(" ")).not.toMatch(/lend|euro/i);
      expect(startersFor(1, goal).join(" ")).not.toMatch(/gold|bitcoin/i);
    }
    expect(startersFor(2, "savings").join(" ")).toMatch(/gold/);
  });
});

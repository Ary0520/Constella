// Step 20 (21 Dec 2026): the basket page says who can freeze each holding, from the registry's on-chain record.
import { describe, expect, it } from "vitest";
import { powersText } from "../src/core/powers";
import { assetName, sleeveLabel } from "../src/core/labels";

const rec = (f: boolean, c: boolean, p = false, u = false) => ({ can_freeze: f, can_claw_back: c, can_pause: p, can_upgrade: u, source: "s", checked_at: 1 });

describe("who can freeze a holding", () => {
  it("names each power in plain words", () => {
    expect(powersText(rec(true, true))).toBe("Its issuer can freeze it and take it back.");
    expect(powersText(rec(true, false))).toBe("Its issuer can freeze it.");
    expect(powersText(rec(false, false, true, true))).toBe("Its issuer can pause all transfers and change the token's code.");
  });
  it("says so when the issuer has none of these powers", () => {
    expect(powersText(rec(false, false))).toBe("Its issuer can't freeze it, take it back, pause it or change it.");
  });
  it("never turns 'not checked' into 'no powers'", () => {
    expect(powersText(null)).toBe("Who can freeze it hasn't been recorded yet.");
  });
});

describe("plain names for step 20's assets", () => {
  it("labels the test stand-ins as tests", () => {
    expect(assetName("TGOLD")).toMatch(/test/i);
    expect(assetName("TBTC")).toMatch(/test/i);
    expect(assetName("CETES")).toMatch(/Mexic/);
    expect(assetName("TESOURO")).toMatch(/Brazil/);
  });
  it("names the new kinds", () => {
    expect(sleeveLabel("gold", "USD")).toBe("Gold · USD");
    expect(sleeveLabel("foreign_sovereign", "MXN")).toBe("Foreign government bonds · MXN");
  });
});

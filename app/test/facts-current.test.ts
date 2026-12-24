/** 24 Dec 2026: the facts page had fallen behind the contracts and the plan. */
import { describe, expect, it } from "vitest";
import { ADMIN_POWERS, FAQ, RULES } from "../src/core/facts";

const all = JSON.stringify({ ADMIN_POWERS, FAQ, RULES });
const can = ADMIN_POWERS.can.join(" ");
const answer = (q: string) => FAQ.find((f) => f.q === q)!.a;

describe("facts page matches the contracts", () => {
  it("names every shared basket Constella runs", () => {
    for (const n of ["Cash Reserve", "Treasury Reserve", "World Reserve"]) expect(ADMIN_POWERS.who).toContain(n);
  });
  it("lists the power to choose who can pause, to re-list holdings, and to change the shared baskets' rules", () => {
    expect(can).toMatch(/who else can pause/i);
    expect(can).toMatch(/list of assets/i);
    expect(ADMIN_POWERS.who).toMatch(/signed rules/i);
    expect(ADMIN_POWERS.who).toMatch(/48 hours/);
  });
  it("does not promise an audit before every mainnet step", () => {
    expect(all).not.toMatch(/audit comes before mainnet/i);
    expect(answer("Is Constella audited?")).toMatch(/^Not yet\. .*before any public launch/);
  });
  it("says the bond prices really come from the issuer", () => {
    expect(answer("What are the US Treasuries in my basket?")).toMatch(/both follow the issuer/i);
  });
});

/** Onboarding profile (owner, 2 Dec): asked once when an account is made; it
 * "prepares Stella" - country decides eligibility, experience sets her tone. */
import { beforeEach, describe, expect, it } from "vitest";
import { COUNTRIES, investorClass, loadProfile, saveProfile, stellaOpening, type Profile } from "../src/core/profile";

const P: Profile = { name: "Asha", who: "company", country: "DE", experience: "new", goal: "runway" };
const store = new Map<string, string>();
beforeEach(() => {
  store.clear();
  (globalThis as any).localStorage = { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) };
});

describe("profile", () => {
  it("is stored per account and read back", () => {
    expect(loadProfile("CABC")).toBeNull();
    saveProfile("CABC", P);
    expect(loadProfile("CABC")).toEqual(P);
    expect(loadProfile("COTHER")).toBeNull();
  });
  it("ignores a corrupt or incomplete stored profile", () => {
    store.set("constella-profile:CABC", "{not json");
    expect(loadProfile("CABC")).toBeNull();
    store.set("constella-profile:CABC", JSON.stringify({ name: "x" }));
    expect(loadProfile("CABC")).toBeNull();
  });
  it("offers ISO country codes and never a sanctioned one", () => {
    expect(COUNTRIES.find((c) => c.code === "IN")?.name).toBe("India");
    for (const bad of ["CU", "IR", "KP"]) expect(COUNTRIES.some((c) => c.code === bad)).toBe(false);
  });
  it("is retail for everyone in the app today (professional classes come via a licensed partner)", () => {
    expect(investorClass(P)).toBe("retail");
    expect(investorClass({ ...P, who: "individual" })).toBe("retail");
  });
  it("Stella opens with the user's name and goal", () => {
    expect(stellaOpening(P)).toMatch(/Asha/);
    expect(stellaOpening(P)).toMatch(/runway/);
    expect(stellaOpening({ ...P, name: "" })).toMatch(/^Hi\b/);
  });
});

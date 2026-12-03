/** OPEN-ISSUES #5 closed 3 Dec 2026: the bounded pause (D-T) is live on testnet; the facts must say so exactly. */
import { describe, expect, it } from "vitest";
import { ADMIN_POWERS, FAQ } from "../src/core/facts";

describe("pause facts after D-T", () => {
  const text = JSON.stringify({ ADMIN_POWERS, FAQ });
  it("no longer claims a pause has no time limit", () => expect(text).not.toMatch(/no time limit/));
  it("states the 7-day cap and the 7-day open exit window", () => {
    expect(text).toMatch(/ends by itself within 7 days/);
    expect(text).toMatch(/exits stay open for at least 7 days/);
  });
});

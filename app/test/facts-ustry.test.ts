/** Step 16: the facts page tells the truth about the US Treasury sleeve. */
import { describe, expect, it } from "vitest";
import { FAQ } from "../src/core/facts";

describe("USTRY facts", () => {
  const f = FAQ.find((x) => /US Treasuries/.test(x.q));
  it("explains where its price comes from, honestly for testnet", () => {
    expect(f).toBeTruthy();
    expect(f!.a).toMatch(/Etherfuse/);
    expect(f!.a).toMatch(/RedStone/);
    expect(f!.a).toMatch(/never from exchange trades/);
    expect(f!.a).toMatch(/on testnet, Constella relays both/i);
  });
  it("states the issuer's powers and who cannot hold it", () => {
    expect(f!.a).toMatch(/freeze or claw back/);
    expect(f!.a).toMatch(/US persons/);
  });
});

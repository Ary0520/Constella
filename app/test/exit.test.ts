import { describe, expect, it } from "vitest";
import { asItIsText, exitText, previewAsItIs, readExit, waitText } from "../src/core/exit";
import { friendlyChainError } from "../src/core/errors";

const ONE = 10_000_000n, d = (n: number) => BigInt(Math.round(n * 1e7));
const S = [{ contract_address: "CUSDC", asset_id: "USDC" }, { contract_address: "CTSY", asset_id: "USTRY" }, { contract_address: "CLEND", asset_id: "BLEND_USDC_SUPPLY" }];
const U = "GCEIPAZP6PVNBT6COVBMQPYWPYFO54AJCDIILRVIL5J5A6NCVVNZFPT3";
const A = ["CCUGMX7HX6CH6T4XNPALQ7HCVU37RLUNHAYNSAIALTPFHFQVIRIHALBC", "CBIELTK6YBZJU5UP2WWQEUCYKLPU6AUNZ2BQ4WWFEIE3USCIHMXQDAMA"];
const real = [{ contract_address: A[1], asset_id: "USDC" }, { contract_address: A[0], asset_id: "USTRY" }];
const chain = (views: Record<string, any>) => ({ view: async (_: string, fn: string) => { if (!(fn in views)) throw new Error("no such function"); return views[fn]; } }) as any;

describe("what we say before someone withdraws", () => {
  it("the real case of 20 Dec 2026: 47% now, never 'any time'", () => {
    const t = exitText(d(99.92), { freeNow: d(46.69), ready: false });
    expect(t).toContain("$46.69 of your $99.92"); expect(t).not.toMatch(/any time|as it is/);
    expect(exitText(d(99.92), { freeNow: d(46.69), ready: true })).toContain("take everything as it is");
  });
  it("all of it when that is true", () => expect(exitText(d(50), { freeNow: d(50), ready: true })).toBe("All of your $50.00 can leave in dollars right now."));
  it("the live proof in words", () => {
    expect(asItIsText({ dollars: d(63.83), tokens: [{ asset: "", id: "USTRY", units: d(19.5181) }], kept: [] })).toBe("You get $63.83 and 19.52 US Treasuries, straight to your account.");
    expect(asItIsText({ dollars: d(63.83), tokens: [], kept: [{ asset: "", id: "USTRY", units: 1n }] })).toMatch(/can't be sent right now: the basket keeps it for you/);
  });
  it("new money in a shared basket waits, and says how long", () => {
    expect(waitText({ waits: d(100), waitsUntil: 10 * 3600 }, d(100), 0)).toMatch(/Your money went in less than a day ago.*about 10 hours.*Dollars can leave now/);
    expect(waitText({ waits: d(10), waitsUntil: 60 }, d(100), 0)).toMatch(/^Part of your money.*1 hour\./);
    expect(waitText({ waits: 0n, waitsUntil: 0 }, d(100), 0)).toBeNull();
    expect(waitText({ waits: d(10), waitsUntil: 60 }, d(100), 61)).toBeNull();
  });
});

describe("reading it from the basket", () => {
  it("old code: no new exit is offered", async () => {
    const e = await readExit(chain({ max_redeem: 467n * ONE }), "V", U, d(1000), 1000n * ONE, real);
    expect(e).toMatchObject({ ready: false, freeNow: d(467), kept: [] });
  });
  it("new code: what is kept for the person is found", async () => {
    const e = await readExit(chain({ max_redeem: 10n * ONE, fresh_shares: [5n, 99n], get_owed_in_kind: 7n }), "V", U, d(100), 100n * ONE, real);
    expect(e).toMatchObject({ ready: true, freeNow: d(10), waits: 5n, waitsUntil: 99 }); expect(e.kept.length).toBe(2);
  });
  it("the preview adds lending to the dollars and names the rest", async () => {
    const p = await previewAsItIs(chain({ redeem_in_kind: { paid: [[A[1], d(63.83)], [A[0], d(19.5)]], owed: [] } }), "V", U, ONE, A[1], real);
    expect(p).toEqual({ dollars: d(63.83), tokens: [{ asset: A[0], id: "USTRY", units: d(19.5) }], kept: [] });
  });
});
it("the errors people can meet are in plain words", () => {
  for (const c of [9, 32, 33, 34]) expect(friendlyChainError(`HostError: Error(Contract, #${c})`)).not.toMatch(/HostError/);
  expect(S.length).toBe(3);
});

/** Step 12: the facts everyone can check. Every deployed contract must have a
 * documented role (a new contract cannot ship undocumented), and every number
 * the facts page shows carries a label: live from the chain, a rule, or an example. */
import { readFileSync } from "node:fs";
import { CONTRACT_ROLES, factsJson, RULES } from "../src/core/facts";

const cfg = JSON.parse(readFileSync("config.testnet.json", "utf8"));

it("every contract in the network config has a documented role", () => {
  const missing = Object.keys(cfg.contracts).filter((k) => !CONTRACT_ROLES[k]);
  expect(missing).toEqual([]);
  for (const r of Object.values(CONTRACT_ROLES)) expect(r.role.length).toBeGreaterThan(20);
});

it("every rule says where it is enforced and is labelled", () => {
  for (const r of RULES) {
    expect(["rule", "example"]).toContain(r.label);
    expect(r.where.length).toBeGreaterThan(3);
  }
  expect(RULES.map((r) => r.value).join(" ")).toMatch(/48 hours/);
  expect(RULES.map((r) => r.value).join(" ")).toMatch(/10% of profit/);
});

it("facts.json lists every contract with role and explorer link, and bakes in no live numbers", () => {
  const j = factsJson(cfg);
  expect(j.network).toBe("testnet");
  expect(j.contracts.map((c: any) => c.key).sort()).toEqual(Object.keys(cfg.contracts).sort());
  for (const c of j.contracts) expect(c.explorer).toBe(`https://stellar.expert/explorer/testnet/contract/${c.address}`);
  expect(j.live_numbers).toMatch(/read them from the chain/i);
  expect(JSON.stringify(j)).not.toMatch(/\bS[A-Z2-7]{55}\b/); // never a secret key
});

describe("backing check", () => {
  it("each holding: held >= booked is backed; less is flagged; lending positions are shown as booked", async () => {
    const { backingRows } = await import("../src/core/facts");
    const rows = backingRows(
      [{ asset_id: "USDC", contract_address: "CU", current_balance: 100n }, { asset_id: "EURC", contract_address: "CE", current_balance: 50n },
       { asset_id: "BLEND_USDC_SUPPLY", contract_address: "CB", current_balance: 7n }],
      { CU: 100n, CE: 49n }, new Set(["CB"]));
    expect(rows.map((r) => [r.asset_id, r.status])).toEqual([["USDC", "backed"], ["EURC", "short"], ["BLEND_USDC_SUPPLY", "lending"]]);
    expect(backingRows([{ asset_id: "USDC", contract_address: "CU", current_balance: 0n }], { CU: 5n }, new Set())[0].status).toBe("backed");
  });
});

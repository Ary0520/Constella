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

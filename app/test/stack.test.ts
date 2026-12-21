// Step 20 P2-E (21 Dec 2026): new baskets can be made on stack 2. The config names the stack; each engine stamps its drafts with
// its stack, and a draft is only ever created on that stack's factory.
import { describe, expect, it } from "vitest";
import { engineUrl, factoryForDraft, newBasketStack, ownFactories } from "../src/core/stack";

const cfg = (extra: Record<string, unknown> = {}) => ({
  services: { relayer: "R", thesis_api: "https://x/api", thesis_api2: "https://x/api2" },
  contracts: { vault_factory: "CF1", s2_vault_factory: "CF2" },
  ...extra,
}) as any;

describe("which stack new baskets use", () => {
  it("is stack 1 unless the config asks for stack 2", () => {
    expect(newBasketStack(cfg())).toBe(1);
    expect(newBasketStack(cfg({ new_basket_stack: 2 }))).toBe(2);
  });
  it("stays on stack 1 when stack 2 is not fully configured", () => {
    const c = cfg({ new_basket_stack: 2 });
    delete c.services.thesis_api2;
    expect(newBasketStack(c)).toBe(1);
    const d = cfg({ new_basket_stack: 2 });
    delete d.contracts.s2_vault_factory;
    expect(newBasketStack(d)).toBe(1);
  });
  it("talks to the engine of that stack", () => {
    expect(engineUrl(cfg())).toBe("https://x/api");
    expect(engineUrl(cfg({ new_basket_stack: 2 }))).toBe("https://x/api2");
  });
});

describe("creating a draft", () => {
  it("uses the factory of the stack the draft was made for", () => {
    expect(factoryForDraft(cfg({ new_basket_stack: 2 }), { stack: 2 })).toBe("CF2");
    expect(factoryForDraft(cfg(), { stack: 1 })).toBe("CF1");
    expect(factoryForDraft(cfg(), {})).toBe("CF1"); // drafts from before step 20 carry no stack: stack 1
  });
  it("refuses a draft made for the other stack", () => {
    expect(() => factoryForDraft(cfg(), { stack: 2 })).toThrow(/Draft it again/);
    expect(() => factoryForDraft(cfg({ new_basket_stack: 2 }), { stack: 1 })).toThrow(/Draft it again/);
    expect(() => factoryForDraft(cfg(), { stack: 7 })).toThrow(/Draft it again/);
  });
});

describe("my baskets", () => {
  it("are read from every factory people's own baskets come from", () => {
    expect(ownFactories(cfg())).toEqual(["CF1", "CF2"]);
    const c = cfg();
    delete c.contracts.s2_vault_factory;
    expect(ownFactories(c)).toEqual(["CF1"]);
  });
});

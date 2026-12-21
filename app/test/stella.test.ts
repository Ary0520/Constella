/** Stella (redesign brief): tap answers become a thesis the engine understands
 * (phrasings verified against the live engine 2 Dec 2026), and the engine's
 * draft becomes plain-language rules the user confirms one by one. */
import { draftThesis } from "../src/core/basket";
import { composeThesis, DEFAULT_ANSWERS, differenceLines, ruleMessages } from "../src/core/stella";

describe("answers -> thesis", () => {
  it("uses only phrasings the engine parses correctly", () => {
    // the default is savings (6 Dec 2026: "runway" was pushed on everyone); runway stays an explicit choice
    expect(composeThesis(DEFAULT_ANSWERS)).toBe("Savings I will not touch for years, in dollars, at least 20% instant cash; lend a little.");
    const runway = { ...DEFAULT_ANSWERS, purpose: "runway", instant: 10 } as const;
    expect(composeThesis(runway)).toBe("Keep 18 months of runway safe in dollars, at least 10% instant cash; lend a little.");
    expect(composeThesis({ ...DEFAULT_ANSWERS, purpose: "reserve", instant: 50 })).toBe("A reserve I may need any time, in dollars, at least 50% instant cash; lend a little.");
    expect(composeThesis({ ...runway, currency: "some-eur" }))
      .toBe("Keep 18 months of runway safe, 20% in euro, at least 10% instant cash; lend a little. Up to 40% per issuer and 40% per asset.");
    expect(composeThesis({ ...runway, currency: "third-eur", lending: "none" }))
      .toBe("Keep 18 months of runway safe, a third in euro, at least 10% instant cash; no lending. Up to 40% per issuer and 40% per asset.");
    expect(composeThesis({ ...DEFAULT_ANSWERS, purpose: "savings", instant: 20 })).toBe("Savings I will not touch for years, in dollars, at least 20% instant cash; lend a little.");
  });
  it("never sends 'some in euro' (the engine reads it as 100% euro)", () => {
    expect(composeThesis({ ...DEFAULT_ANSWERS, currency: "some-eur" })).not.toMatch(/some in euro/);
  });
});

describe("draft -> rules to confirm", () => {
  it("states every signed term in plain words, in order", () => {
    const rules = ruleMessages({ min_liquidity_sleeve_bps: 1000, max_single_asset_bps: 4000, max_issuer_bps: 4000, max_slippage_bps: 50, rebalance_band_bps: 200 });
    expect(rules.map((r) => r.key)).toEqual(["floor", "asset", "issuer", "band", "slippage"]);
    expect(rules[0].text).toBe("At least 10% of the basket can always be taken out instantly.");
    // The basket's own currency (USDC) is exempt from these two caps (policy D-A): say so.
    // Step 20 review: "will ever be more than" was not true; price moves can carry a holding past its cap until it is rebalanced.
    expect(rules[1].text).toBe("Apart from your dollar cash, no single asset is set above 40% of it. Price moves can carry one past that until the basket is rebalanced.");
    expect(rules[2].text).toBe("Apart from your dollar cash, no single company behind your assets is set above 40%.");
    expect(rules[3].text).toBe("If a holding drifts more than 2 points from its target, it gets rebalanced.");
    expect(rules[4].text).toBe("No trade is ever made more than 0.5% below the fair price.");
  });
});


describe("plain-language reasons per asset (no engine jargon)", () => {
  it("explains each asset in everyday words and says testnet yield is 0", async () => {
    const { plainReason } = await import("../src/core/stella");
    expect(plainReason("USDC")).toMatch(/instantly/);
    expect(plainReason("EURC")).toMatch(/euro/i);
    expect(plainReason("BLEND_USDC_SUPPLY")).toMatch(/up to a day/);
    expect(plainReason("BLEND_USDC_SUPPLY")).toMatch(/0%/);
    for (const a of ["USDC", "EURC", "BLEND_USDC_SUPPLY"]) expect(plainReason(a)).not.toMatch(/num[eé]raire|Tier-|sleeve/i);
  });
});

describe("chat client", () => {
  it("sends the transcript, profile and current basket; returns Stella's turn", async () => {
    const { stellaTurn } = await import("../src/core/stella");
    let sent: any = null;
    (globalThis as any).fetch = async (url: string, init: any) => { sent = { url, body: JSON.parse(init.body) };
      return { ok: true, status: 200, json: async () => ({ reply: "Hi", quick_replies: ["A"], ready: false, thesis: null, source: "llm" }) }; };
    const out = await stellaTurn({ services: { thesis_api: "https://x/api" } } as any, [{ role: "user", text: "hello" }], { name: "A" } as any, null);
    expect(sent.url).toBe("https://x/api/chat");
    expect(sent.body.messages).toEqual([{ role: "user", text: "hello" }]);
    expect(out?.reply).toBe("Hi");
  });
  it("returns null when chat is unavailable so the app reads the words directly", async () => {
    const { stellaTurn } = await import("../src/core/stella");
    (globalThis as any).fetch = async () => ({ ok: false, status: 503, json: async () => ({ error: "CHAT_UNAVAILABLE" }) });
    expect(await stellaTurn({ services: { thesis_api: "https://x/api" } } as any, [{ role: "user", text: "hello" }], null, null)).toBeNull();
    (globalThis as any).fetch = async () => { throw new TypeError("network"); };
    expect(await stellaTurn({ services: { thesis_api: "https://x/api" } } as any, [{ role: "user", text: "hello" }], null, null)).toBeNull();
  });
});

describe("fallback when chat is down", () => {
  it("builds from everything the user said, not just the last reply (live 2 Dec: it used 'Yes, lend a small part' alone)", async () => {
    const { fallbackThesis } = await import("../src/core/stella");
    const t = fallbackThesis([
      { role: "user", text: "An emergency cushion of 4 to 5 months, in dollars" },
      { role: "stella", text: "What share should be instant?" },
      { role: "user", text: "25% instant" },
      { role: "user", text: "Yes, lend a small part" },
      { role: "user", text: "Please build it now with what you know." },
    ]);
    expect(t).toBe("An emergency cushion of 4 to 5 months, in dollars. 25% instant. Yes, lend a small part.");
  });
  it("stays within the engine's 4000-character limit", async () => {
    const { fallbackThesis } = await import("../src/core/stella");
    expect(fallbackThesis([{ role: "user", text: "x".repeat(1200) }, { role: "user", text: "y".repeat(1200) }, { role: "user", text: "z".repeat(1200) }, { role: "user", text: "w".repeat(1200) }]).length).toBeLessThanOrEqual(4000);
  });
});

describe("build progress never freezes", () => {
  it("has a message for every moment, and keeps going past the planned stages", async () => {
    const { buildStage } = await import("../src/core/stella");
    expect(buildStage(0)).toBe("Reading what you said");
    expect(buildStage(1.3 * 5)).not.toBe(buildStage(1.3 * 4));
    expect(buildStage(30)).toMatch(/30 s/);
    expect(buildStage(31)).not.toBe(buildStage(30)); // the line keeps moving
  });
});

describe("US Treasuries (step 16)", () => {
  it("names and explains USTRY in plain words, with its issuer powers", async () => {
    const { plainReason } = await import("../src/core/stella");
    const { assetName } = await import("../src/core/labels");
    expect(assetName("USTRY")).toBe("US Treasuries (USTRY)");
    const r = plainReason("USTRY");
    expect(r).toMatch(/US government/);
    expect(r).toMatch(/Etherfuse/);
    expect(r).toMatch(/freeze/);
    expect(r).not.toMatch(/guarant|risk-free|safe as/i);
  });
});

describe("asset type labels (Assets page)", () => {
  it("uses plain words, never internal sleeve codes", async () => {
    const { sleeveLabel, breakableId } = await import("../src/core/labels");
    expect(sleeveLabel("usd_gov_fund", "USD")).toBe("US government fund · USD");
    expect(sleeveLabel("lending", "USD")).toBe("Lending · USD");
    expect(sleeveLabel("cash", "EUR")).toBe("Cash · EUR");
    expect(sleeveLabel("something_new", "USD")).toBe("Something new · USD");
    expect(breakableId("BLEND_USDC_SUPPLY")).toBe("BLEND_​USDC_​SUPPLY");
  });
});

describe("what differs from what they asked for (19 Dec 2026)", () => {
  afterEach(() => vi.unstubAllGlobals());
  const cfg = { services: { thesis_api: "https://x/api" } } as any;
  it("sends the numbers the user said to the engine, and only when there are any", async () => {
    const bodies: any[] = [];
    vi.stubGlobal("fetch", async (_: string, o: any) => { bodies.push(JSON.parse(o.body)); return new Response(JSON.stringify({ ok: 1 }), { status: 200 }); });
    await draftThesis(cfg, "lend a little", null, { jurisdiction: "IN", asked: { lending: 35 } });
    await draftThesis(cfg, "lend a little", null, { jurisdiction: "IN" });
    expect(bodies[0].asked).toEqual({ lending: 35 });
    expect("asked" in bodies[1]).toBe(false);
  });
  it("turns each difference into one plain line, and copes with an engine that sends none", () => {
    expect(differenceLines({ differences: [{ what: "lending", asked: "35% lent out", got: "15%", why: "Lending is limited to 15% of a basket." }] }))
      .toEqual([{ key: "lending", said: "35% lent out", got: "15%", why: "Lending is limited to 15% of a basket." }]);
    expect(differenceLines({})).toEqual([]);
    expect(differenceLines({ differences: "broken" })).toEqual([]);
  });
});

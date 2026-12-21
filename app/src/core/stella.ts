/**
 * Stella - Constella's careful, plain-spoken advisor (REDESIGN-BRIEF). Her
 * questions replace the thesis form: tap answers compose a thesis using ONLY
 * phrasings verified against the live engine (2 Dec 2026; "some in euro" is
 * read as 100% euro, so "some euro" sends "20% in euro"). The engine's draft is
 * then stated back as rules the user confirms one by one. Stella never acts on
 * her own: the user confirms, signs, and the contracts enforce.
 */
import { engineUrl } from "./stack";
import { assetName } from "./labels";
export type Purpose = "runway" | "savings" | "reserve";
export type Currency = "usd" | "some-eur" | "third-eur";
export interface Answers { purpose: Purpose; currency: Currency; instant: 10 | 20 | 50; lending: "a-little" | "none" }

export const DEFAULT_ANSWERS: Answers = { purpose: "savings", currency: "usd", instant: 20, lending: "a-little" };

const PURPOSE: Record<Purpose, string> = {
  runway: "Keep 18 months of runway safe", savings: "Savings I will not touch for years", reserve: "A reserve I may need any time",
};

export function composeThesis(a: Answers): string {
  const lend = a.lending === "none" ? "no lending" : "lend a little";
  if (a.currency === "usd") return `${PURPOSE[a.purpose]}${a.purpose === "runway" ? "" : ","} in dollars, at least ${a.instant}% instant cash; ${lend}.`;
  const eur = a.currency === "third-eur" ? "a third in euro" : "20% in euro";
  return `${PURPOSE[a.purpose]}, ${eur}, at least ${a.instant}% instant cash; ${lend}. Up to 40% per issuer and 40% per asset.`;
}

export interface Terms { min_liquidity_sleeve_bps: number; max_single_asset_bps: number; max_issuer_bps: number; max_slippage_bps: number; rebalance_band_bps: number }
export interface RuleMessage { key: "floor" | "asset" | "issuer" | "band" | "slippage"; title: string; text: string }

const pct = (bps: number) => `${(bps / 100).toFixed(bps % 100 === 0 ? 0 : 1)}%`;

export function ruleMessages(t: Terms): RuleMessage[] {
  return [
    { key: "floor", title: "Instant cash", text: `At least ${pct(t.min_liquidity_sleeve_bps)} of the basket can always be taken out instantly.` },
    // The basket's own currency is exempt from these two caps (policy D-A); its cash is governed by the floor.
    { key: "asset", title: "Per asset", text: `Apart from your dollar cash, no single asset is set above ${pct(t.max_single_asset_bps)} of it. Price moves can carry one past that until the basket is rebalanced.` },
    { key: "issuer", title: "Per company", text: `Apart from your dollar cash, no single company behind your assets is set above ${pct(t.max_issuer_bps)}.` },
    { key: "band", title: "Rebalancing", text: `If a holding drifts more than ${t.rebalance_band_bps / 100} points from its target, it gets rebalanced.` },
    { key: "slippage", title: "Fair prices", text: `No trade is ever made more than ${pct(t.max_slippage_bps)} below the fair price.` },
  ];
}

/** What each asset is, in everyday words (the engine's own reasons stay available, but use finance jargon). */
const REASONS: Record<string, string> = {
  USDC: "Digital dollars. You can take them out instantly, any time.",
  EURC: "Digital euros, for the euro part of your plans. Also available instantly.",
  BLEND_USDC_SUPPLY: "Dollars lent out to earn a little interest. Getting them back can take up to a day. (On testnet nobody borrows, so this earns 0% for now.)",
  USTRY: "Loans to the US government (Treasury notes), as a token issued by Etherfuse. Its value grows slowly as interest builds up; turning it back into dollars can take up to a day. Etherfuse can freeze or claw back these tokens, and they're not available to US persons.",
  // Step 20 (stack 2)
  CETES: "Mexican government bonds as a token, issued by Etherfuse. Their dollar value moves with the Mexican peso; turning them back into dollars can take up to a day. Etherfuse can freeze or claw back these tokens, and they're not available to US persons.",
  TESOURO: "Brazilian government bonds (Tesouro Selic) as a token, issued by Etherfuse. Their dollar value moves with the Brazilian real; turning them back into dollars can take up to a day. Etherfuse can freeze or claw back these tokens, and they're not available to US persons.",
  TGOLD: "A testnet stand-in for gold, issued by Constella and priced from real gold. It is not gold, and its price can fall a lot. Nobody can freeze it.",
  TBTC: "A testnet stand-in for bitcoin, issued by Constella and priced from real bitcoin. It is not bitcoin, and it has lost more than half its value within a year before. Nobody can freeze it.",
};
export const plainReason = (assetId: string) => REASONS[assetId] ?? "An asset from Constella's approved list.";

/** Starter suggestions: only what the stack new baskets use can build (step 20). */
const STARTERS_1: Record<string, string[]> = {
  runway: ["Keep it in dollars, earning US Treasury yield", "Keep a quarter instantly available", "No lending, just Treasuries and cash"],
  savings: ["Put my idle USDC into US Treasuries", "Savings, no lending", "A little lending, a quarter instant"],
  reserve: ["A reserve I may need any time", "Keep half instantly available", "A reserve, no lending"],
  exploring: ["Put my idle USDC into US Treasuries", "A little lending, a quarter instant", "What can a basket hold?"],
};
const STARTERS_2: Record<string, string[]> = {
  runway: ["Mostly dollars, a quarter instantly available", "Dollars with 10% in US Treasuries", "What can a basket hold?"],
  savings: ["Mostly dollars, 20% in gold", "Dollars with 15% gold and 10% bitcoin", "Add Mexican and Brazilian government bonds"],
  reserve: ["A reserve I may need any time, mostly dollars", "Keep half instantly available", "Dollars with 10% in gold"],
  exploring: ["Mostly dollars, 20% in gold", "Dollars with 15% gold and 10% bitcoin", "What can a basket hold?"],
};
export function startersFor(stack: number, goal: string): string[] {
  const table = stack === 2 ? STARTERS_2 : STARTERS_1;
  return table[goal] ?? table.exploring;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const month = (ym: string) => `${MONTHS[Number(ym.slice(5, 7)) - 1]} ${ym.slice(0, 4)}`;
// Halves round away from zero, without binary error (-8.95 is stored as -8.9499..., which toFixed shows as the milder -8.9).
const round1 = (pct: number) => Math.sign(pct) * Math.round(Math.abs(pct) * 10 + 1e-9) / 10;
const signed = (pct: number) => `${pct >= 0 ? "+" : ""}${round1(pct).toFixed(1)}%`;

export interface PastLines { headline: string; best: string | null; worst: string | null; stress: string | null; missing: string | null; note: string; sources: string }

/** The engine's `history` in plain lines (step 20 P2-F): hypothetical, never a forecast. The stress shown is the harsher of the
 * combined worst years and the mix's own worst year (review: the combined figure can be milder). */
export function pastLines(h: any): PastLines | null {
  if (!h) return null;
  const has = h.best && h.worst;
  const stressPct = has && h.stress?.basket_pct != null ? Math.min(h.stress.basket_pct, h.worst.pct) : null;
  return {
    headline: `Hypothetical: nobody held this exact mix. Past ${month(h.start)} to ${month(h.end)}, month-end prices.`,
    best: has ? `Best 12 months: ${signed(h.best.pct)} (${month(h.best.from)} to ${month(h.best.to)})` : null,
    worst: has ? `Worst 12 months: ${signed(h.worst.pct)} (${month(h.worst.from)} to ${month(h.worst.to)})` : null,
    stress: stressPct != null ? `If every holding had its own worst 12 months at once (they did not): ${signed(stressPct)}. Not the worst possible.` : null,
    missing: (h.without_history ?? []).length ? `No past figures: ${(h.without_history as string[]).map((a) => assetName(a)).join(", ")} has no public price history here.` : null,
    note: String(h.note ?? "Past results, not a forecast."),
    sources: `Sources: ${(h.sources ?? []).join("; ")}.`,
  };
}

// ---------------------------------------------------------------- chat (POST /chat)
export interface ChatMsg { role: "user" | "stella"; text: string }
export interface StellaTurn { reply: string; quick_replies: string[]; ready: boolean; thesis: string | null; source: string; asked?: Record<string, number> }

/** Where the basket really differs from the numbers the user said. The engine works this out, not the model. */
export function differenceLines(draft: any): { key: string; said: string; got: string; why: string }[] {
  const d = draft?.differences;
  return Array.isArray(d) ? d.map((x) => ({ key: String(x.what), said: String(x.asked), got: String(x.got), why: String(x.why) })) : [];
}

/** One Stella turn from the engine. null = chat unavailable (model off, budget used, offline):
 * the app then sends the user's own words straight to the engine's rule-based reader. */
export async function stellaTurn(cfg: Parameters<typeof engineUrl>[0], messages: ChatMsg[], profile: unknown,
                                 context: { thesis: string; rules: string[] } | null): Promise<StellaTurn | null> {
  try {
    const r = await fetch(engineUrl(cfg) + "/chat", {  // step 20: the engine of the stack new baskets use
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: messages.slice(-40), profile, ...(context ? { context } : {}) }),
    });
    if (!r.ok) return null;
    const out = await r.json();
    return typeof out?.reply === "string" ? out : null;
  } catch { return null; }
}

export const BUILD_REQUEST = "Please build it now with what you know.";

/** Chat is down: give the engine's reader everything the user said (their words only, in order). */
export function fallbackThesis(transcript: ChatMsg[]): string {
  const said = transcript.filter((m) => m.role === "user" && m.text.trim() !== BUILD_REQUEST).map((m) => m.text.trim().replace(/[.\s]+$/, ""));
  return (said.join(". ") + ".").slice(0, 4000);
}

const STAGES = ["Reading what you said", "Checking which assets you can hold", "Building the basket", "Stress-testing it",
  "Explaining every choice", "Double-checking the numbers"];
/** Progress text for a build that has run `seconds` (a stage every 1.3 s, then an honest running clock). */
export function buildStage(seconds: number): string {
  const i = Math.floor(seconds / 1.3);
  return i < STAGES.length ? STAGES[i] : `Still working, almost there (${Math.round(seconds)} s)`;
}

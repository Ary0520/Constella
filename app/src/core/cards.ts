/**
 * Stella v2 S2V-3: the data behind an option card, from one engine /options answer. Every number carries its label, source and
 * time; nothing is a forecast (research: performance_display_rules.md). Attack-review rules: peso and real rates stay in their
 * currency and are never summed into a dollar figure; no money amounts; the risk scale uses the harsher of "every holding at its
 * own worst year" and the mix's own worst year; "not recorded" is never shown as "no powers"; the fee line follows the contract.
 */
import { assetName } from "./labels";
import { powersText, type Powers } from "./powers";
import { pastLines, type PastLines } from "./stella";

export interface HoldingRow { asset: string; name: string; pct: number; capPct: number | null; rate: string; freeze: string }
export interface OptionCardData {
  id: string; title: string; subtitle: string | null;
  holdings: HoldingRow[]; instantFloorPct: number;
  ratesLine: string | null; foreign: string[]; ratesNote: string;
  past: PastLines | null; risk: { pct: number | null; position: number | null; label: string; scale: string };
  costs: string; differences: { said: string; got: string; why: string }[];
}

const CURRENCY: Record<string, string> = { USD: "US dollars", MXN: "Mexican pesos", BRL: "Brazilian reais" };
const MOVES: Record<string, string> = { MXN: "the peso", BRL: "the real" };
const KIND_CAP: Record<string, number> = { TBTC: 15 }; // owner, 21 Dec 2026: bitcoin at most 15%
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2026-12-21T18:24:31Z" -> "21 Dec 18:24 UTC". */
export function when(at: string): string {
  const d = new Date(at);
  if (Number.isNaN(d.getTime())) return "time unknown";
  const hh = String(d.getUTCHours()).padStart(2, "0"), mm = String(d.getUTCMinutes()).padStart(2, "0");
  return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${hh}:${mm} UTC`;
}

const pct2 = (x: number) => `${Number(x.toFixed(2))}%`;

function rateText(r: any): string {
  if (!r) return "Today's rate unknown.";
  if (r.pct === 0) return `No interest (${r.why ?? "it pays none"}).`;
  if (r.pct == null) return `Today's rate could not be read.`;
  return `${pct2(r.pct)} a year in ${CURRENCY[r.currency] ?? r.currency}, variable (Etherfuse, read ${when(r.at)}).`;
}

/** Constella's costs in one line, as the basket contract charges them (performance fee above the high-water mark, capped). */
export function costsLine(feeBps: number, slippageBps: number): string {
  return `Constella keeps ${feeBps / 100}% of any rise above the basket's previous high (gold, bitcoin and currency gains included), ` +
    `at most 0.2% of the basket a year. Network fees: paid by Constella. Trades: at most ${slippageBps / 100}% from the fair price.`;
}

function risk(h: any) {
  const scale = "steadier ← → swings more";
  if (!h?.worst) return { pct: null, position: null, label: "No past figure for this mix.", scale };
  const harsher = Math.min(h.worst.pct, h.stress?.basket_pct ?? h.worst.pct);
  const label = harsher > -2 ? "Barely moved in its worst past year" : harsher > -8 ? "Moderate swings in the past"
    : harsher > -20 ? "Large swings in the past" : "Very large swings in the past";
  return { pct: harsher, position: Math.min(1, Math.max(0, -harsher / 30)), label, scale };
}

export function optionCard(o: any, powers: Record<string, Powers | null>, feeBps: number): OptionCardData {
  const w: Record<string, number> = o.allocation?.weights_bps ?? {};
  const numeraire = o.allocation?.numeraire ?? "USDC";
  const single = Math.round((o.draft?.max_single_asset_weight ?? 0.25) * 100);
  const rates = o.rates_now;
  const holdings = Object.entries(w).filter(([, x]) => x > 0).sort((a, b) => b[1] - a[1]).map(([a, x]) => ({
    asset: a, name: assetName(a), pct: x / 100,
    capPct: a === numeraire ? null : Math.min(single, KIND_CAP[a] ?? 100),
    rate: rateText(rates?.by_asset?.[a]),
    freeze: powersText(powers[a] ?? null),
  }));
  const usdRate = rates?.by_asset?.USTRY;
  const ratesLine = rates?.usd_interest_pct == null ? (rates ? "Today's US Treasury rate could not be read." : null)
    : `Interest at today's rates from the dollar holdings: about ${pct2(rates.usd_interest_pct)} of the basket a year` +
      (usdRate?.at ? ` (US Treasuries ${pct2(usdRate.pct)}, read ${when(usdRate.at)})` : "") + ". Not a forecast; before Constella's fee.";
  const foreign = (rates?.foreign ?? []).map((f: any) =>
    `${assetName(f.asset)}, ${f.share}% of the basket: ${pct2(f.pct)} a year in ${CURRENCY[f.currency] ?? f.currency} (read ${when(f.at)}). ` +
    `Its dollar value moves with ${MOVES[f.currency] ?? "that currency"}.`);
  return {
    id: String(o.id ?? "as_said"), title: String(o.title ?? "Your basket"), subtitle: o.subtitle ?? null,
    holdings, instantFloorPct: Math.round((o.draft?.min_liquidity_sleeve ?? 0.1) * 1000) / 10,
    ratesLine, foreign, ratesNote: String(rates?.note ?? ""),
    past: pastLines(o.history), risk: risk(o.history),
    costs: costsLine(feeBps, o.bind_policy?.max_slippage_bps ?? 50),
    differences: (o.differences ?? []).map((d: any) => ({ said: String(d.asked), got: String(d.got), why: String(d.why) })),
  };
}

export interface CompareRow { label: string; a: string; b: string }

/** Two cards side by side: only the rows that differ (research: "show only differences"). */
export function compareRows(a: OptionCardData, b: OptionCardData): CompareRow[] {
  const rows: CompareRow[] = [];
  const names = Array.from(new Set([...a.holdings, ...b.holdings].map((h) => h.asset)));
  for (const asset of names) {
    const x = a.holdings.find((h) => h.asset === asset)?.pct ?? 0, y = b.holdings.find((h) => h.asset === asset)?.pct ?? 0;
    if (Math.abs(x - y) >= 0.5) rows.push({ label: assetName(asset), a: `${x.toFixed(1)}%`, b: `${y.toFixed(1)}%` });
  }
  if (a.instantFloorPct !== b.instantFloorPct) rows.push({ label: "Instant cash, at least", a: `${a.instantFloorPct}%`, b: `${b.instantFloorPct}%` });
  const pairs: [string, string | null | undefined, string | null | undefined][] = [
    ["Worst 12 months (hypothetical)", a.past?.worst, b.past?.worst],
    ["Best 12 months (hypothetical)", a.past?.best, b.past?.best],
    ["Every holding at its worst year", a.risk.pct?.toFixed(1), b.risk.pct?.toFixed(1)],
  ];
  for (const [label, x, y] of pairs) if (x !== y) rows.push({ label, a: x ?? "-", b: y ?? "-" });
  return rows;
}

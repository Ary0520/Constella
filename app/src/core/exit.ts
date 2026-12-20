/** Getting money out of a basket (step 19). Two ways: dollars, as far as the basket has them, or your share as it is: the
 * dollars, the lending and the Treasuries themselves. The second always works, on baskets that run the new code. */
import { sv, type Chain } from "./chain";
import { formatUnits } from "./vaults";

const usd = (u: bigint) => "$" + formatUnits(u);
const NAMES: Record<string, string> = { USTRY: "US Treasuries", EURC: "euros", BLEND_USDC_SUPPLY: "lending" };

export interface AsItIs { dollars: bigint; tokens: { asset: string; id: string; units: bigint }[]; kept: { asset: string; id: string; units: bigint }[] }
/** `ready`: the basket has the new code. `freeNow`: what can leave in dollars at once. `waits`: shares that can't leave as they are yet. */
export interface Exit { ready: boolean; freeNow: bigint; freeShares: bigint; waits: bigint; waitsUntil: number; kept: { asset: string; id: string; units: bigint }[] }

export async function readExit(chain: Chain, vault: string, user: string, value: bigint, shares: bigint, sleeves: { contract_address: string; asset_id: string }[]): Promise<Exit> {
  const [free, fresh] = await Promise.all([
    chain.view(vault, "max_redeem", [sv.addr(user)]).then((x) => BigInt(x)).catch(() => 0n),
    chain.view(vault, "fresh_shares", [sv.addr(user)]).catch(() => null), // only the new code has it
  ]);
  const kept = fresh ? (await Promise.all(sleeves.map(async (s) => ({ asset: s.contract_address, id: s.asset_id,
    units: BigInt(await chain.view(vault, "get_owed_in_kind", [sv.addr(user), sv.addr(s.contract_address)]).catch(() => 0)) })))).filter((k) => k.units > 0n) : [];
  const freeShares = free < shares ? free : shares;
  return { ready: !!fresh, freeShares, freeNow: shares > 0n ? value * freeShares / shares : 0n, waits: fresh ? BigInt(fresh[0]) : 0n, waitsUntil: fresh ? Number(fresh[1]) : 0, kept };
}

/** What leaving as it is would give, from a simulation: nothing is sent. */
export async function previewAsItIs(chain: Chain, vault: string, user: string, shares: bigint, cash: string, sleeves: { contract_address: string; asset_id: string }[]): Promise<AsItIs> {
  const r = await chain.view(vault, "redeem_in_kind", [sv.i128(shares), sv.addr(user), sv.addr(user), sv.addr(user)]);
  const list = (x: any[]) => x.map(([a, n]) => ({ asset: String(a), id: sleeves.find((s) => s.contract_address === String(a))?.asset_id ?? "", units: BigInt(n) }));
  const paid = list(r.paid), dollars = paid.filter((p) => p.asset === cash).reduce((a, p) => a + p.units, 0n);
  return { dollars, tokens: paid.filter((p) => p.asset !== cash && p.units > 0n), kept: list(r.owed) };
}

/** Before withdrawing: how much can leave in dollars now. Never "any time" unless it is all of it. */
export function exitText(value: bigint, e: Pick<Exit, "freeNow" | "ready">): string {
  if (value === 0n) return "You have nothing in this basket yet.";
  if (e.freeNow * 1000n >= value * 999n) return `All of your ${usd(value)} can leave in dollars right now.`;
  return `${usd(e.freeNow)} of your ${usd(value)} can leave in dollars right now. The basket sells bit by bit to free more` + (e.ready ? ", or you can take everything as it is." : ".");
}

export function asItIsText(a: AsItIs): string {
  const t = a.tokens.map((x) => `${formatUnits(x.units)} ${NAMES[x.id] ?? "tokens"}`), k = a.kept.map((x) => NAMES[x.id] ?? "a holding");
  return `You get ${usd(a.dollars)}${t.length ? " and " + t.join(" and ") : ""}, straight to your account.` + (k.length ? ` Your ${k.join(" and ")} can't be sent right now: the basket keeps it for you to collect later.` : "");
}

export function waitText(e: Pick<Exit, "waits" | "waitsUntil">, shares: bigint, now = Date.now() / 1000): string | null {
  if (e.waits === 0n || e.waitsUntil <= now) return null;
  const h = Math.max(1, Math.ceil((e.waitsUntil - now) / 3600));
  return `${e.waits >= shares ? "Your money" : "Part of your money"} went in less than a day ago. In a basket shared with others it can leave as it is in about ${h} ${h === 1 ? "hour" : "hours"}. Dollars can leave now.`;
}

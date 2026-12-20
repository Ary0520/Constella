/** Can the money that goes into a basket be invested at a fair price right now? (step 19)
 * The keeper buys only within the signed price limit, so a small market takes small amounts. People are told before they
 * deposit, not after. Same formula as the keeper: what comes out must be worth at least (1 - limit) of what goes in. */
import { sv, type Chain } from "./chain";
import { formatUnits } from "./vaults";

const ONE = 10_000_000n, FEE = 997n; // Soroswap keeps 0.3%
const usd = (u: bigint) => "$" + formatUnits(u);

/** The most USDC one purchase can spend within the limit. `usdc` / `other`: the pool's two sides; `fair`: oracle price. */
export function roomInPool(usdc: bigint, other: bigint, fair: bigint, limitBps: number): bigint {
  if (usdc <= 0n || other <= 0n || fair <= 0n) return 0n;
  const x = (other * FEE * fair * 10_000n / (ONE * 1000n * BigInt(10_000 - limitBps)) - usdc) * 1000n / FEE;
  return x > 0n ? x : 0n;
}

/** `room`: null = needs no market (cash, lending); "unknown" = the market couldn't be read. */
export interface Holding { id: string; target: number; value: bigint; room: bigint | null | "unknown"; cash: boolean }
export interface Outlook { waiting: bigint; most: bigint | null; blocked: string[]; dead: string[]; unknown: boolean }

const NAMES: Record<string, string> = { USTRY: "US Treasuries", EURC: "euros", BLEND_USDC_SUPPLY: "lending" };
const named = (ids: string[]) => ids.map((i) => NAMES[i] ?? i).join(" and ");

/** What a deposit of `amount` would do. `most`: the largest deposit that can be invested at once (null = no market limits it). */
export function depositOutlook(hs: Holding[], amount: bigint): Outlook {
  const total = hs.reduce((a, h) => a + h.value, 0n), out: Outlook = { waiting: 0n, most: null, blocked: [], dead: [], unknown: false };
  for (const h of hs) {
    if (h.cash || h.room === null || h.target === 0) continue;
    if (h.room === "unknown") { out.unknown = true; continue; }
    const want = (total + amount) * BigInt(h.target) / 10_000n - h.value, short = want - h.room;
    const most = (h.value + h.room) * 10_000n / BigInt(h.target) - total;
    if (out.most === null || most < out.most) out.most = most > 0n ? most : 0n;
    if (short > 0n) { out.waiting += short; out.blocked.push(h.id); if (h.room === 0n) out.dead.push(h.id); }
  }
  return out;
}

/** One sentence before depositing, or null when there is nothing to warn about. */
export function outlookText(o: Outlook): string | null {
  if (o.unknown) return "We couldn't check the market just now. Part of your money may wait in dollars before it is invested.";
  if (o.waiting < ONE / 2n) return null;
  if (o.dead.length) return `${named(o.dead)[0].toUpperCase() + named(o.dead).slice(1)} can't be bought at a fair price right now. About ${usd(o.waiting)} would wait in dollars until that changes. Those dollars stay in your basket and stay yours.`;
  return `The market for ${named(o.blocked)} is small today. About ${usd(o.waiting)} waits in dollars and is invested bit by bit as the market allows. Those dollars stay in your basket and stay yours.`;
}

/** What a basket says about money that is still waiting, or null when it is at its mix. */
export function waitingText(hs: Holding[], bandBps: number): string | null {
  const total = hs.reduce((a, h) => a + h.value, 0n);
  if (total === 0n) return null;
  const gap = (h: Holding) => total * BigInt(h.target) / 10_000n - h.value;
  const late = hs.filter((h) => !h.cash && gap(h) * 10_000n > total * BigInt(bandBps));
  if (!late.length) return null;
  return `${usd(late.reduce((a, h) => a + gap(h), 0n))} of this basket is waiting in dollars to go into ${named(late.map((h) => h.id))}.`;
}

/** The markets behind a basket, read live. `vault`: address; `sleeves`: its holdings with value in USDC. */
export async function readRooms(chain: Chain, vault: string, usdc: string, limitBps: number | null,
  sleeves: { asset_id: string; contract_address: string; target_weight_bps: number; value: bigint | null; is_cash: boolean; sleeve_type: number }[]): Promise<Holding[]> {
  const oracle = String((await chain.view(vault, "get_config")).oracle_contract);
  return Promise.all(sleeves.map(async (s): Promise<Holding> => {
    const h = { id: s.asset_id, target: s.target_weight_bps, value: s.value ?? 0n, cash: s.is_cash };
    if (s.is_cash || s.asset_id.startsWith("BLEND")) return { ...h, room: null };
    try {
      const router = String(await chain.view(vault, "get_router", [sv.u32(1)]));
      const pair = String(await chain.view(router, "router_pair_for", [sv.addr(usdc), sv.addr(s.contract_address)]));
      const [r, first, px] = await Promise.all([chain.view(pair, "get_reserves"), chain.view(pair, "token_0"), chain.view(oracle, "asset_price", [sv.addr(s.contract_address)])]);
      const [a, b] = [BigInt(r[0]), BigInt(r[1])], [u, o] = String(first) === usdc ? [a, b] : [b, a];
      return { ...h, room: px ? roomInPool(u, o, BigInt(px.price), limitBps ?? 50) : 0n };
    } catch { return { ...h, room: "unknown" }; }
  }));
}

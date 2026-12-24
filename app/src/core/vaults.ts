/**
 * Vault reads and the numbers the app shows (step 10.3). Valuation mirrors the
 * vault and the keeper planner exactly: the cash sleeve (the vault currency)
 * at face value, any other sleeve at units x oracle `asset_price` / 10^7,
 * rounded down. Nothing is estimated: an unpriced holding is shown as such.
 */
import { scValToNative } from "@stellar/stellar-sdk";
import type { Powers } from "./powers";
import { Chain, sv } from "./chain";
import { ownFactories } from "./stack";

export const DECIMALS = 7;
const ONE = 10n ** BigInt(DECIMALS);

export function formatUnits(u: bigint | number | string, dp = 2): string {
  let n = BigInt(u);
  const neg = n < 0n;
  if (neg) n = -n;
  const step = 10n ** BigInt(DECIMALS - dp);
  let rounded = (n + step / 2n) / step;
  if (rounded === 0n && n > 0n) { // too small for dp: show it exactly
    const frac = (n % ONE).toString().padStart(DECIMALS, "0").replace(/0+$/, "");
    return `${neg ? "-" : ""}${n / ONE}.${frac}`;
  }
  const scale = 10n ** BigInt(dp);
  const whole = (rounded / scale).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const frac = dp > 0 ? "." + (rounded % scale).toString().padStart(dp, "0") : "";
  return `${neg ? "-" : ""}${whole}${frac}`;
}

/** Largest-remainder rounding to exactly 10000 (all zeros if nothing). */
export function toBps(values: bigint[]): number[] {
  const total = values.reduce((a, b) => a + b, 0n);
  if (total <= 0n) return values.map(() => 0);
  const raw = values.map((v) => v * 10000n);
  const out = raw.map((r) => Number(r / total));
  let rest = 10000 - out.reduce((a, b) => a + b, 0);
  const order = raw.map((r, i) => [r % total, i] as const).sort((a, b) => (b[0] > a[0] ? 1 : b[0] < a[0] ? -1 : a[1] - b[1]));
  for (const [, i] of order) { if (rest-- <= 0) break; out[i] += 1; }
  return out;
}

export interface Sleeve { asset_id: string; target_weight_bps: number; current_balance: bigint; contract_address: string; sleeve_type: number; band_bps: number }
export interface SleeveView extends Sleeve { value: bigint | null; weight_bps: number | null; priced: boolean; is_cash: boolean }

export function sleeveView(sleeves: Sleeve[], prices: Record<string, bigint | undefined>, cash: string): SleeveView[] {
  const rows = sleeves.map((s) => {
    const is_cash = s.contract_address === cash;
    const held = BigInt(s.current_balance);
    const p = prices[s.contract_address];
    const priced = is_cash || held === 0n || (p !== undefined && p > 0n);
    const value = is_cash ? held : held === 0n ? 0n : priced ? (held * (p as bigint)) / ONE : null;
    return { ...s, current_balance: held, is_cash, priced, value, weight_bps: null as number | null };
  });
  if (rows.every((r) => r.value !== null)) {
    const w = toBps(rows.map((r) => r.value as bigint));
    rows.forEach((r, i) => (r.weight_bps = w[i]));
  }
  return rows;
}

export interface NavPoint { nav: bigint | number; timestamp: bigint | number }

/** The plain change in value per share between the first and last daily on-chain points, with the days it covers. Never stretched to
 * a year: two days of history once read "-26% a year" (23 Dec 2026), and the contract keeps only 90 daily points. */
export function changeText(history: NavPoint[]): string | null {
  if (history.length < 2) return null;
  const a = history[0], b = history[history.length - 1];
  const days = Math.floor(Number(BigInt(b.timestamp) - BigInt(a.timestamp)) / 86_400);
  if (days < 1 || Number(a.nav) <= 0) return null;
  const over = days === 1 ? "over the last day" : `over the last ${days} days`;
  const pct = ((Number(b.nav) / Number(a.nav) - 1) * 100).toFixed(2);
  if (Number(pct) === 0) return `No change ${over}`;
  return `${Number(pct) > 0 ? "+" : ""}${pct}% ${over}`;
}

// ------------------------------------------------------------------ reads
/** The contract refuses to value a basket while one of its holdings has no valid price (OracleUnavailable, #10). That is an unknown
 * value, not a failed read: the rest of the basket, and every other basket, can still be shown. Any other error is passed on. */
export const orUnpriced = <T,>(read: Promise<T>): Promise<T | null> =>
  read.catch((e) => { if (/Error\(Contract, #10\)/.test(String(e?.message ?? e))) return null; throw e; });

export function basketStatus(v: { paused: boolean; totalAssets: bigint | null; sleeves: SleeveView[] }): { kind: "ok" | "busy" | "warn" | "off"; text: string } {
  if (v.paused) return { kind: "warn", text: "Paused by its admin" };
  if (v.totalAssets === 0n) return { kind: "off", text: "Empty, ready for a deposit" };
  if (v.totalAssets === null || v.sleeves.some((s) => !s.priced)) return { kind: "warn", text: "A price is unavailable" };
  if (v.sleeves.some((s) => s.weight_bps !== null && Math.abs(s.weight_bps - s.target_weight_bps) > s.band_bps)) return { kind: "busy", text: "Rebalancing to its rules" };
  return { kind: "ok", text: "Within its rules" };
}

export interface Basket { address: string; shared: boolean }

/** Constella's shared baskets (the Cash Reserve and, where it exists, the Treasury Reserve) plus the user's own. */
export async function listBaskets(chain: Chain, user: string | null): Promise<Basket[]> {
  const c = chain.cfg.contracts;
  // Step 20: people's own baskets come from stack 1's factory and stack 2's.
  const own: string[] = user
    ? (await Promise.all(ownFactories(chain.cfg).map((f) => chain.view(f, "vaults_of", [sv.addr(user)]).catch(() => [])))).flat().map(String)
    : [];
  const shared = [c.vault, c.vault_treasury, c.s2_vault_world].filter(Boolean);  // step 20: the World Reserve on stack 2
  return [...shared.map((address) => ({ address, shared: true })), ...own.filter((v) => !shared.includes(v)).map((address) => ({ address, shared: false }))];
}

export interface VaultData {
  address: string; name: string; symbol: string; paused: boolean;
  navConservative: bigint | null; navDeposit: bigint | null; /** null: a holding has no valid price right now */ totalAssets: bigint | null; totalSupply: bigint; highWaterMark: bigint;
  sleeves: SleeveView[]; change: string | null; cash: string;
  /** Step 20: who can freeze each holding, by asset id (only for registries that record it; null = not recorded yet). */
  powers: Record<string, Powers | null>;
  feeBps: number; admin: string; policy: string; policyHash: string | null; maxSlippageBps: number | null;
}

export async function readVault(chain: Chain, address: string): Promise<VaultData> {
  const v = (fn: string) => chain.view(address, fn);
  const [name, symbol, paused, cons, dep, total, supply, hwm, sleeves, history, config, hash] = await Promise.all([
    v("name"), v("symbol"), v("is_paused"), v("get_nav_conservative"), v("get_nav_deposit"), orUnpriced(v("total_assets")),
    v("total_supply"), v("get_high_water_mark"), v("get_sleeves"), v("get_nav_history").catch(() => []), v("get_config"),
    v("get_policy_hash").catch(() => null),
  ]);
  const cash = String(config.numeraire);
  const pcfg = await chain.view(String(config.policy_contract), "get_policy_config", [sv.addr(address)]).catch(() => null);
  const oracle = String(config.oracle_contract);
  const prices: Record<string, bigint> = {};
  await Promise.all((sleeves as any[]).map(async (s) => {
    const a = String(s.contract_address);
    if (a === cash) return;
    const p = await chain.view(oracle, "asset_price", [sv.addr(a)]).catch(() => null);
    if (p) prices[a] = BigInt(p.price);
  }));
  // Step 20: a registry from stack 2 records what each issuer can do; an older registry has no such function (left out).
  const registry = String(config.registry_contract);
  const powers: Record<string, Powers | null> = {};
  await Promise.all((sleeves as any[]).map(async (s) => {
    try { powers[String(s.asset_id)] = (await chain.view(registry, "get_issuer_powers", [sv.sym(String(s.asset_id))])) ?? null; } catch { /* older registry */ }
  }));
  const rows: Sleeve[] = (sleeves as any[]).map((s) => ({
    asset_id: String(s.asset_id), target_weight_bps: Number(s.target_weight_bps), current_balance: BigInt(s.current_balance),
    contract_address: String(s.contract_address), sleeve_type: Number(s.sleeve_type), band_bps: Number(s.band_bps),
  }));
  return {
    address, name: String(name), symbol: String(symbol), paused: Boolean(paused),
    navConservative: cons ? BigInt(cons.price) : null, navDeposit: dep ? BigInt(dep.price) : null,
    totalAssets: total === null ? null : BigInt(total), totalSupply: BigInt(supply), highWaterMark: BigInt(hwm),
    sleeves: sleeveView(rows, prices, cash), change: changeText(history as NavPoint[]), cash, powers,
    feeBps: Number(config.performance_fee_bps), admin: String(config.admin), policy: String(config.policy_contract),
    maxSlippageBps: pcfg ? Number(pcfg.max_slippage_bps) : null,
    policyHash: hash ? Array.from(hash as Uint8Array, (b: number) => b.toString(16).padStart(2, "0")).join("") : null,
  };
}

/** `shares` are free to cash out; `locked` back a loan (step 18). `value` counts both: locking a basket doesn't make it vanish.
 * null: worth something, but a holding has no valid price right now. */
export interface Position { shares: bigint; value: bigint | null; locked: bigint; lockedValue: bigint | null }

export async function readPosition(chain: Chain, vault: string, user: string, locked = 0n): Promise<Position> {
  const shares = BigInt(await chain.view(vault, "balance", [sv.addr(user)]).catch(() => 0));
  const worth = async (n: bigint) => (n > 0n ? orUnpriced(chain.view(vault, "convert_to_assets", [sv.i128(n)]).then((x) => BigInt(x))) : 0n);
  const [free, lockedValue] = await Promise.all([worth(shares), worth(locked)]);
  return { shares, value: free === null || lockedValue === null ? null : free + lockedValue, locked, lockedValue };
}

/** What a person typed -> exact units. Positive, at most 7 decimals, commas allowed. */
export function parseUnits(text: string): bigint {
  const s = text.trim().replace(/,/g, "");
  const m = /^(\d*)(?:\.(\d*))?$/.exec(s);
  if (!s || !m || (m[1] === "" && !m[2])) throw new Error("Enter an amount, like 100 or 12.5.");
  const frac = m[2] ?? "";
  if (frac.length > DECIMALS) throw new Error(`At most ${DECIMALS} decimal places.`);
  const units = BigInt(m[1] || "0") * ONE + BigInt((frac + "0".repeat(DECIMALS)).slice(0, DECIMALS));
  if (units <= 0n) throw new Error("Enter an amount above zero.");
  return units;
}

const LABELS: Record<string, string> = {
  REBALANCE_COMPLETE: "Keeper rebalanced", deposit: "Deposit", withdraw: "Withdrawal",
  FROZEN_REDEMPTION: "Redeemed while a price was unavailable", CLAIM_RECORDED: "Claim recorded", CLAIM_SETTLED: "Claim paid",
  FEE_ACCRUAL: "Fee on profit", POLICY_BOUND: "Rules signed", VAULT_PAUSED: "Paused by its admin", VAULT_UNPAUSED: "Resumed",
  CAPS_LOWERED: "Limits lowered", UPGRADE_PROPOSED: "Code change proposed (48 h notice)", UPGRADE: "Code changed",
  UPGRADE_CANCELLED: "Code change cancelled", ROUTER_PROPOSED: "Trading route proposed", SLEEVES_UPDATED: "Holdings updated",
};
/** A person-facing label, or null for internal steps. */
export const eventLabel = (topic: string): string | null => LABELS[topic] ?? null;

export interface Activity { label: string; at: string; tx: string }

/** Recent vault events the RPC still keeps (about a week on testnet). The RPC
 * scans a bounded window per call, so walk back from the newest ledger. */
export async function readActivity(chain: Chain, vault: string, limit = 12, windows = 30): Promise<Activity[]> {
  // ~7 days (the RPC's retention) in 4,000-ledger windows, newest first, 6 requests at a time.
  const latest = (await chain.server.getLatestLedger()).sequence;
  const W = 4_000;
  const page = async (k: number) => {
    const start = latest - k * W, end = start + W;
    if (start < 1) return [];
    try {
      const res: any = await chain.server.getEvents({ startLedger: start, filters: [{ type: "contract", contractIds: [vault] }], limit: 200 } as any);
      return (res.events ?? []).filter((e: any) => e.ledger >= start && e.ledger < end).reverse();
    } catch { return []; } // older than the RPC keeps
  };
  const out: Activity[] = [];
  for (let k = 1; k <= windows && out.length < limit; k += 6) {
    const batch = await Promise.all(Array.from({ length: Math.min(6, windows - k + 1) }, (_, i) => page(k + i)));
    for (const e of batch.flat()) {
      let name: string | null = null;
      try { const t = scValToNative(e.topic[0]); name = typeof t === "string" ? t : null; } catch { /* not a symbol */ }
      const label = name ? eventLabel(name) : null;
      if (label && out.length < limit) out.push({ label, at: e.ledgerClosedAt, tx: e.txHash });
    }
  }
  return out;
}

/** What a basket shows about rebalancing. The keeper checks every 5 minutes;
 * a holding still outside its band 10+ minutes after the last activity means
 * the keeper is refusing to trade (on testnet: a market too thin to trade
 * within the signed slippage limit), not that something is broken. */
export function rebalanceStatus(outOfBand: boolean, lastActivityAt: string | null, now = Date.now()): "ok" | "soon" | "waiting" {
  if (!outOfBand) return "ok";
  if (lastActivityAt && now - Date.parse(lastActivityAt) < 10 * 60_000) return "soon";
  return "waiting";
}

/** Step 12: backing check inputs for a basket - each token's balance held by the
 * basket, and which holdings are lending positions (the oracle knows them). */
export async function readBacking(chain: Chain, vault: string) {
  const { backingRows } = await import("./facts");
  const [sleeves, config] = await Promise.all([chain.view(vault, "get_sleeves"), chain.view(vault, "get_config")]);
  const oracle = String(config.oracle_contract);
  const held: Record<string, bigint> = {};
  const lending = new Set<string>();
  await Promise.all((sleeves as any[]).map(async (s) => {
    const a = String(s.contract_address);
    const pos = await chain.view(oracle, "blend_position", [sv.addr(a)]).catch(() => null);
    if (pos) { lending.add(a); return; }
    held[a] = BigInt(await chain.view(a, "balance", [sv.addr(vault)]));
  }));
  return backingRows((sleeves as any[]).map((s) => ({ asset_id: String(s.asset_id), contract_address: String(s.contract_address),
                                                       current_balance: BigInt(s.current_balance) })), held, lending);
}

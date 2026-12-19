/**
 * Step 18: borrow USDC against a shared basket (docs/plans/STEP-18-BORROWING.md).
 *
 * The market is Blend v2. Everything a person sees is worked out from what the pool itself reports; no setting is
 * copied here. Two safety choices live in this file and nowhere else:
 *   - the app offers at most OFFER_PCT of what the pool would allow, because the pool's limit is also the line where
 *     anyone may sell the basket to repay the loan. At 70% a basket can lose its whole Treasury part (25%) first;
 *   - it locks enough of the basket to keep the loan at COMFORT_PCT of the limit when it can, and leaves the rest free.
 */
import { xdr } from "@stellar/stellar-sdk";
import { Chain, sv } from "./chain";

const ONE = 10_000_000n, RATE = 1_000_000_000_000n;
export const OFFER_PCT = 70n;
export const COMFORT_PCT = 50n;
/** Blend v2 request types (pool/src/pool/actions.rs). */
export const SUPPLY_COLLATERAL = 2, WITHDRAW_COLLATERAL = 3, BORROW = 4, REPAY = 5;
const ALL = 9_223_372_036_854_775_807n; // "everything": the pool stops at what is there

export interface Rate { base: bigint; one: bigint; two: bigint; three: bigint; target: bigint; modifier: bigint }
export interface MarketBasket { index: number; factor: bigint; price: bigint | null; bRate: bigint }
export interface Market {
  pool: string; usdc: string; usdcIndex: number; open: boolean; rate: Rate;
  supplied: bigint; borrowed: bigint; maxUse: bigint; dRate: bigint; liability: bigint; usdcPrice: bigint;
  baskets: Record<string, MarketBasket>;
}
export interface Locked { basket: string; shares: bigint; value: bigint | null; limit: bigint }
export interface Loan { debt: bigint; locked: Locked[]; limit: bigint }
export interface PoolRequest { type: number; asset: string; amount: bigint }

const ceil = (a: bigint, b: bigint) => (a + b - 1n) / b;
const min = (a: bigint, b: bigint) => (a < b ? a : b);

/** USDC the pool would lend against these shares: value x the basket's factor x the factor of what is borrowed. */
function limitOf(m: Market, basket: string, shares: bigint): bigint {
  const b = m.baskets[basket];
  if (!b || b.price === null || m.usdcPrice <= 0n) return 0n;
  const value = (shares * b.bRate) / RATE * b.price / m.usdcPrice;
  return value * b.factor / ONE * m.liability / ONE;
}

/** A person's loan, from the pool's own position record (index -> amount). */
export function loanFrom(m: Market, collateral: Record<number, bigint>, liabilities: Record<number, bigint>): Loan {
  const locked = Object.entries(m.baskets).map(([basket, b]) => {
    const shares = (collateral[b.index] ?? 0n) * b.bRate / RATE;
    return { basket, shares, value: b.price === null ? null : shares * b.price / ONE, limit: limitOf(m, basket, shares) };
  }).filter((l) => l.shares > 0n);
  return { debt: ceil((liabilities[m.usdcIndex] ?? 0n) * m.dRate, RATE), locked, limit: locked.reduce((n, l) => n + l.limit, 0n) };
}

/** What may be locked: a sliver stays out (1%, at least 10 cents). Interest starts at once, so someone who pays back what they
 * borrowed is always a fraction short, and the basket would stay locked over it (live 19 Dec 2026). */
export function usable(m: Market, basket: string, freeShares: bigint): bigint {
  const price = m.baskets[basket]?.price;
  if (!price) return 0n;
  const tenCents = ceil(ONE / 10n * ONE, price), onePct = freeShares / 100n;
  const left = freeShares - (onePct > tenCents ? onePct : tenCents);
  return left > 0n ? left : 0n;
}

/** The most the app offers on top of any loan already open. */
export function maxBorrow(m: Market, basket: string, freeShares: bigint, loan: Loan): bigint {
  if (!m.open || !m.baskets[basket] || m.baskets[basket].price === null) return 0n;
  const safe = (loan.limit + limitOf(m, basket, usable(m, basket, freeShares))) * OFFER_PCT / 100n - loan.debt;
  const available = m.supplied * m.maxUse / ONE - m.borrowed;
  const n = min(safe, available);
  return n > 0n ? n : 0n;
}

/** A round number to start from: at most half of the offer, because the less people borrow the safer they are. */
export function suggest(most: bigint): bigint {
  const half = most / 2n / ONE; // whole dollars
  const step = half >= 1_000n ? 100n : half >= 100n ? 50n : half >= 10n ? 5n : 1n;
  return half / step * step * ONE;
}

/** Shares to lock for this loan: enough to sit at COMFORT_PCT of the limit, or everything if that isn't enough. */
export function lockFor(m: Market, basket: string, amount: bigint, freeShares: bigint, loan: Loan): bigint {
  const perShare = limitOf(m, basket, 1_000_000n * ONE); // for a million shares, to keep the precision
  if (perShare === 0n) return 0n;
  const need = (loan.debt + amount) * 100n / COMFORT_PCT - loan.limit;
  if (need <= 0n) return 0n;
  return min(ceil(need * 1_000_000n * ONE, perShare), usable(m, basket, freeShares));
}

/** Per cent a year, from the pool's rate curve at today's use. */
export function borrowRate(m: Market): number {
  const r = m.rate, use = m.supplied > 0n ? Number(m.borrowed) / Number(m.supplied) : 0, t = Number(r.target) / 1e7, mod = Number(r.modifier) / 1e7;
  const [base, one, two, three] = [r.base, r.one, r.two, r.three].map((x) => Number(x) / 1e7);
  const rate = use <= t ? (base + one * use / t) * mod
    : use <= 0.95 ? (base + one + two * (use - t) / (0.95 - t)) * mod
    : (base + one + two) * mod + three * (use - 0.95) / 0.05;
  return rate * 100;
}

export const monthlyCost = (amount: bigint, ratePct: number) => BigInt(Math.round(Number(amount) * ratePct / 100 / 12));

/** How far the locked baskets can fall, in per cent, before they could be sold to repay the loan. */
export const fallRoom = (l: Loan): number => (l.debt === 0n ? 100 : l.limit === 0n ? 0 : Math.max(0, Math.floor((1 - Number(l.debt) / Number(l.limit)) * 100 + 1e-6)));

/** What the locked baskets would be worth when they could start being sold. Shown instead of any ratio. */
export function saleValue(l: Loan): { now: bigint; at: bigint } | null {
  if (l.debt === 0n || l.limit === 0n || l.locked.some((x) => x.value === null)) return null;
  const now = l.locked.reduce((n, x) => n + (x.value ?? 0n), 0n);
  return { now, at: now * l.debt / l.limit };
}

/** How the loan is doing, by how much of the pool's limit it uses. */
export function loanState(l: Loan): "room" | "watch" | "act" {
  if (l.debt === 0n) return "room";
  const used = l.limit === 0n ? 100 : Number(l.debt * 1000n / l.limit) / 10;
  return used < 60 ? "room" : used <= 85 ? "watch" : "act";
}

/** Interest keeps growing until the payment lands; the pool returns what is left over. */
export const repayAllAmount = (debt: bigint): bigint => debt + debt / 500n + 100_000n; // +0.2% and one cent

export function buildBorrow(m: Market, basket: string, lock: bigint, amount: bigint): PoolRequest[] {
  return [...(lock > 0n ? [{ type: SUPPLY_COLLATERAL, asset: basket, amount: lock }] : []), { type: BORROW, asset: m.usdc, amount }];
}

/** Paying the whole debt also unlocks every basket, in the same signature. The pool takes the full amount asked for before
 * returning the rest, so it can never ask for more than the person has. */
export function buildRepay(m: Market, loan: Loan, amount: bigint, balance: bigint): PoolRequest[] {
  if (amount < loan.debt) return [{ type: REPAY, asset: m.usdc, amount }];
  return [{ type: REPAY, asset: m.usdc, amount: min(repayAllAmount(loan.debt), balance) },
          ...loan.locked.map((l) => ({ type: WITHDRAW_COLLATERAL, asset: l.basket, amount: ALL }))];
}

export type CloseStep = { kind: "unlock" | "cash"; basket: string; shares: bigint } | { kind: "pay" };
/** While part of the basket is taken out to pay, what stays locked must still cover the loan with room to spare. */
const ON_THE_WAY_PCT = 85n;

/** The signatures needed to pay everything and unlock: pay; or cash out a little first; or unlock some, cash it out, pay.
 * `instant` is what each basket can pay out right now: never unlock something that then can't be cashed out.
 * null = this can't be done from the basket, so the person has to add USDC or pay part. */
export function planClose(m: Market, loan: Loan, free: Record<string, bigint>, balance: bigint, instant?: Record<string, bigint>): CloseStep[] | null {
  if (balance >= loan.debt + loan.debt / 50_000n + 10n) return [{ kind: "pay" }]; // room for minutes of interest, not a 0.2% cushion
  const short = repayAllAmount(loan.debt) - balance;
  const sharesFor = (basket: string) => { const p = m.baskets[basket]?.price; return p ? ceil(short * 1_005n * ONE, p * 1_000n) : null; }; // +0.5% for rounding
  const pays = (basket: string, shares: bigint) => !instant || shares * (m.baskets[basket]?.price ?? 0n) / ONE <= (instant[basket] ?? 0n);
  for (const [basket, n] of Object.entries(free)) {
    const shares = sharesFor(basket);
    if (shares !== null && shares <= n && pays(basket, shares)) return [{ kind: "cash", basket, shares }, { kind: "pay" }];
  }
  for (const l of loan.locked) {
    const shares = sharesFor(l.basket);
    if (shares === null) continue;
    const extra = shares - (free[l.basket] ?? 0n);
    if (extra > l.shares || !pays(l.basket, shares)) continue;
    const left = loan.limit - l.limit + limitOf(m, l.basket, l.shares - extra);
    if (loan.debt * 100n <= left * ON_THE_WAY_PCT) return [{ kind: "unlock", basket: l.basket, shares: extra }, { kind: "cash", basket: l.basket, shares }, { kind: "pay" }];
  }
  return null;
}

export interface CloseIO {
  read(): Promise<{ loan: Loan; free: Record<string, bigint>; balance: bigint; instant?: Record<string, bigint> }>;
  unlock(basket: string, shares: bigint): Promise<unknown>;
  cash(basket: string, shares: bigint): Promise<unknown>;
  pay(loan: Loan, balance: bigint): Promise<unknown>;
}
/** Pay everything and unlock. The loan is read again before every step and the plan made afresh, so stopping half way and
 * trying again never repeats a step (review, 19 Dec 2026: an old plan could unlock the basket twice). */
export async function closeLoan(m: Market, io: CloseIO, say: (step: CloseStep["kind"], left: number) => void = () => undefined): Promise<void> {
  for (let i = 0; i < 6; i++) {
    const now = await io.read();
    if (now.loan.debt === 0n && now.loan.locked.length === 0) return;
    const plan = planClose(m, now.loan, now.free, now.balance, now.instant);
    if (!plan) throw new Error("You're short, and your basket can't cover the rest right now. Add USDC, or pay some first.");
    const s = plan[0];
    say(s.kind, plan.length);
    if (s.kind === "unlock") await io.unlock(s.basket, s.shares);
    else if (s.kind === "cash") await io.cash(s.basket, s.shares);
    else { await io.pay(now.loan, now.balance); return; }
  }
  throw new Error("The loan could not be closed. Nothing is lost: your basket is still yours. Try again in a minute.");
}

export function submitArgs(user: string, requests: PoolRequest[]): xdr.ScVal[] {
  const req = (r: PoolRequest) => xdr.ScVal.scvMap([ // struct fields in symbol order
    new xdr.ScMapEntry({ key: sv.sym("address"), val: sv.addr(r.asset) }),
    new xdr.ScMapEntry({ key: sv.sym("amount"), val: sv.i128(r.amount) }),
    new xdr.ScMapEntry({ key: sv.sym("request_type"), val: xdr.ScVal.scvU32(r.type) }),
  ]);
  return [sv.addr(user), sv.addr(user), sv.addr(user), xdr.ScVal.scvVec(requests.map(req))];
}

const POOL_ERRORS: Record<string, string> = {
  "1205": "That is more than this basket can safely cover. Try a smaller amount.",
  "1206": "The lending market is not open for this right now.",
  "1207": "There is not enough USDC in the lending market for that amount. Try a smaller one.",
  "1210": "The basket's price is not available right now, so borrowing is paused. Repaying still works.",
  "1212": "This loan is being closed by a sale right now, so it can't be changed until that ends.",
  "1224": "That loan is too small. The locked part of your basket must be worth at least $1.",
};
export function friendlyPoolError(m: string): string {
  const code = /Error\(Contract, #(12\d\d)\)/.exec(m)?.[1];
  if (code && POOL_ERRORS[code]) return POOL_ERRORS[code];
  if (/NotAllowedError|timed out/i.test(m)) return "The signature prompt was closed. Nothing was sent.";
  return m;
}

// ------------------------------------------------------------------ reads
const big = (x: unknown) => BigInt(x as any);

export async function readMarket(chain: Chain, baskets: string[]): Promise<Market | null> {
  const c = chain.cfg.contracts, pool = c.borrow_pool, usdc = chain.cfg.assets.USDC;
  if (!pool) return null;
  const price = (a: string) => chain.view(c.collateral_oracle, "lastprice", [xdr.ScVal.scvVec([sv.sym("Stellar"), sv.addr(a)])])
    .then((p: any) => (p ? big(p.price) : null)).catch(() => null);
  const [config, list, r, usdcPrice] = await Promise.all([
    chain.view(pool, "get_config"), chain.view(pool, "get_reserve_list"), chain.view(pool, "get_reserve", [sv.addr(usdc)]), price(usdc)]);
  const listed = (list as any[]).map(String);
  const rows = await Promise.all(baskets.filter((b) => listed.includes(b)).map(async (b) => {
    const [x, p] = await Promise.all([chain.view(pool, "get_reserve", [sv.addr(b)]), price(b)]);
    return [b, { index: Number(x.config.index), factor: big(x.config.c_factor), price: p, bRate: big(x.data.b_rate) }] as const;
  }));
  const k = r.config, d = r.data;
  return {
    pool, usdc, usdcIndex: Number(k.index), open: Number(config.status) <= 1, liability: big(k.l_factor), usdcPrice: usdcPrice ?? 0n,
    rate: { base: big(k.r_base), one: big(k.r_one), two: big(k.r_two), three: big(k.r_three), target: big(k.util), modifier: big(d.ir_mod) },
    supplied: big(d.b_supply) * big(d.b_rate) / RATE, borrowed: big(d.d_supply) * big(d.d_rate) / RATE, maxUse: big(k.max_util), dRate: big(d.d_rate),
    baskets: Object.fromEntries(rows),
  };
}

/** The loan of one person. null = there is no market on this network. "unreadable" = there is, but it couldn't be read: the
 * rest of the app still works, and says so, because silence would look like "you have no loan". */
export async function myLoan(chain: Chain, baskets: string[], user: string): Promise<{ market: Market; loan: Loan } | "unreadable" | null> {
  if (!chain.cfg.contracts.borrow_pool) return null;
  try {
    const market = await readMarket(chain, baskets);
    return market ? { market, loan: await readLoan(chain, market, user) } : null;
  } catch { return "unreadable"; }
}

export async function readLoan(chain: Chain, m: Market, user: string): Promise<Loan> {
  const p = await chain.view(m.pool, "get_positions", [sv.addr(user)]);
  const rec = (x: any): Record<number, bigint> => Object.fromEntries((x instanceof Map ? [...x.entries()] : Object.entries(x ?? {})).map(([i, n]: any) => [Number(i), big(n)]));
  return loanFrom(m, rec(p.collateral), rec(p.liabilities));
}

/** What a basket can pay out right now, in USDC. 0 when it can't be read: then nothing is unlocked on the strength of a guess. */
export async function instantOf(chain: Chain, basket: string): Promise<bigint> {
  return chain.view(basket, "get_redemption_capacity").then((c: any) => big(c.instant)).catch(() => 0n);
}

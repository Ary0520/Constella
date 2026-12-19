/** Step 18: borrow USDC against a shared basket, see the loan, pay it back (docs/plans/STEP-18-BORROWING.md).
 * What a first-time borrower needs, in order: what they get, what is locked, what it costs, when to pay, what can go wrong.
 * No jargon: risk is a dollar value, never a ratio. Every number comes from the lending pool (core/borrow.ts). */
import { useEffect, useState } from "react";
import { borrowRate, buildBorrow, buildRepay, friendlyPoolError, loanState, lockFor, maxBorrow, monthlyCost, closeLoan, instantOf, planClose, readLoan, readMarket, suggest,
  saleValue, submitArgs, WITHDRAW_COLLATERAL, type CloseStep, type Loan, type Market } from "../core/borrow";
import { sv } from "../core/chain";
import { friendlyChainError } from "../core/errors";
import { formatUnits, listBaskets, parseUnits } from "../core/vaults";
import { navigate } from "../router";
import { useSession } from "../session";
import { useAction, useAsync } from "../ui/hooks";
import { Icon } from "../ui/kit";
import { Beads, Odo, Skel, Status } from "../ui/v2";
import { userAddress } from "./Portfolio";

/** Dollars. A tiny amount is never shown as $0.00: that would say a loan is paid when it isn't. */
export const money = (u: bigint) => (u > 0n && u < 100_000n ? "less than $0.01" : "$" + formatUnits(u));
const STATE = {
  room: { kind: "ok", text: "Plenty of room" }, watch: { kind: "busy", text: "Keep an eye on it" }, act: { kind: "warn", text: "Pay some back now" },
} as const;
const friendly = (m: string) => { const p = friendlyPoolError(m); return p === m ? friendlyChainError(m) : p; };

interface Holding { address: string; name: string; free: bigint; value: bigint; instant: bigint }

function Line({ q, a, children }: { q: string; a: string; children?: React.ReactNode }) {
  return <div className="c-bl"><span>{q}</span><div><b>{a}</b>{children && <p>{children}</p>}</div></div>;
}

export function Borrow() {
  const { chain, cfg, identity, actor } = useSession();
  const me = userAddress(identity);
  const asked = new URLSearchParams(location.search).get("basket");
  const q = useAsync(async () => {
    const baskets = await listBaskets(chain, me);
    const m = await readMarket(chain, baskets.filter((b) => b.shared).map((b) => b.address));
    if (!m) return { m: null, loan: null, holdings: [] as Holding[], own: 0, usdc: 0n };
    const [loan, usdc, rows] = await Promise.all([readLoan(chain, m, me), chain.view(cfg.assets.USDC, "balance", [sv.addr(me)]).catch(() => 0),
      Promise.all(baskets.map(async (b) => ({ ...b, free: BigInt(await chain.view(b.address, "balance", [sv.addr(me)]).catch(() => 0)), name: String(await chain.view(b.address, "name")), instant: m.baskets[b.address] ? await instantOf(chain, b.address) : 0n })))]);
    const holdings = rows.filter((r) => m.baskets[r.address]).map((r) => ({ address: r.address, name: r.name.replace(/ ?(- Blend )?\(testnet\)/, ""), free: r.free, instant: r.instant,
      value: r.free * (m.baskets[r.address].price ?? 0n) / 10_000_000n }));
    return { m, loan, holdings, own: rows.filter((r) => !m.baskets[r.address] && r.free > 0n).length, usdc: BigInt(usdc as any) };
  }, [me]);
  const [flash, setFlash] = useState<string | null>(null);
  // After a loan changes, the numbers on screen are old until they are read again. Never show them under "Paid in full".
  const [settling, setSettling] = useState(false);
  const done = (m: string) => { setFlash(m); setSettling(true); q.reload(); };
  const failed = () => { setFlash(null); q.reload(); }; // keeps the screen, so the reason stays readable
  useEffect(() => { if (!q.loading) setSettling(false); }, [q.loading]);
  const d = settling && q.loading ? undefined : q.data;
  return (
    <div className="c-page v2">
      <header className="c-hello c-rise">
        <h1>Borrow against your basket</h1>
        <p>Lock it, get dollars, unlock it when you pay back. It keeps earning while it's locked.</p>
      </header>
      {flash && <div className="c-note c-note-ok" role="status" data-flash>{flash}</div>}
      {q.error && <div className="c-note c-note-bad">Could not read the lending market: {q.error}
        <button className="c-btn c-btn-line c-btn-sm" onClick={q.reload}>Retry</button></div>}
      {!d && !q.error && <div className="c-vgrid" aria-busy="true"><div className="c-vmain"><Skel h={330} r={28} /></div><aside className="c-move"><Skel h={110} r={20} /><Skel h={52} r={26} /></aside></div>}
      {d && !d.m && <div className="c-note">Borrowing is not available on this network yet.</div>}
      {d?.m && d.loan && d.loan.debt > 0n && <LoanView m={d.m} loan={d.loan} holdings={d.holdings} usdc={d.usdc} me={me} act={actor} done={done} refresh={failed} sponsored={identity?.kind === "passkey"} />}
      {d?.m && d.loan && <NewLoan key={d.loan.debt > 0n ? "more" : "new"} m={d.m} loan={d.loan} holdings={d.holdings} own={d.own} me={me} act={actor} done={done} start={asked} sponsored={identity?.kind === "passkey"} />}
    </div>
  );
}

type Act = ReturnType<typeof useSession>["actor"];

function NewLoan({ m, loan, holdings, own, me, act, done, start, sponsored }:
  { m: Market; loan: Loan; holdings: Holding[]; own: number; me: string; act: Act; done: (m: string) => void; start: string | null; sponsored: boolean }) {
  const ready = holdings.filter((h) => h.free > 0n);
  const [pick, setPick] = useState(start && ready.some((h) => h.address === start) ? start : ready[0]?.address ?? "");
  const h = ready.find((x) => x.address === pick) ?? null;
  const most = h ? maxBorrow(m, h.address, h.free, loan) : 0n;
  const has = loan.debt > 0n;
  const [text, setText] = useState("");
  useEffect(() => { const first = suggest(most); setText(!has && first > 0n ? String(first / 10_000_000n) : ""); }, [pick]); // eslint-disable-line react-hooks/exhaustive-deps
  const [open, setOpen] = useState(!has);
  const run = useAction();
  if (!h) {
    if (has) return null;
    const noPrice = holdings.some((x) => m.baskets[x.address].price === null);
    return (
      <section className="c-bcard c-rise" data-borrow="no-basket">
        <h3>{noPrice ? "Borrowing is paused right now" : "You need a shared basket to borrow against"}</h3>
        <p className="muted">{noPrice ? "The basket's price isn't available at the moment. Try again in a few minutes."
          : own > 0 ? "Your own baskets can't be borrowed against yet; that's the next thing we're building. Today it works with Constella's shared baskets."
          : "Put some money in one of Constella's shared baskets first. Then come back here."}</p>
        <div className="c-row">{holdings.map((x) => <button key={x.address} className="c-btn c-btn-dark" onClick={() => navigate(`/vault/${x.address}`)}>Open {x.name}</button>)}</div>
      </section>
    );
  }
  if (!open) return most > 0n ? <div className="c-rise"><button className="c-btn c-btn-line" onClick={() => setOpen(true)} data-act="borrow-more">Borrow more</button></div> : null;
  let amount = 0n, bad: string | null = null;
  try { amount = text.trim() ? parseUnits(text) : 0n; } catch (e: any) { bad = String(e.message); }
  if (!bad && amount > most) bad = most > 0n ? `You can borrow up to ${money(most)}${has ? " more" : ""}.` : "There is nothing left to borrow against this basket right now.";
  const ok = amount > 0n && !bad;
  const lock = ok ? lockFor(m, h.address, amount, h.free, loan) : 0n;
  const b = m.baskets[h.address];
  const lockValue = lock * (b.price ?? 0n) / 10_000_000n;
  const rate = borrowRate({ ...m, borrowed: m.borrowed + amount });
  const was = loan.locked.find((l) => l.basket === h.address);
  const added = lock * b.bRate / 1_000_000_000_000n;
  const after: Loan = ok ? (() => {
    const limit = loan.limit + (lockValue * 10_000_000n / m.usdcPrice) * b.factor / 10_000_000n * m.liability / 10_000_000n;
    const row = { basket: h.address, shares: (was?.shares ?? 0n) + added, value: (was?.value ?? 0n) + lockValue, limit: 0n };
    return { debt: loan.debt + amount, limit, locked: [...loan.locked.filter((l) => l.basket !== h.address), row] };
  })() : loan;
  const sale = ok ? saleValue(after) : null;
  return (
    <div className="c-vgrid c-rise c-ask-first" data-borrow="form">
      <div className="c-vmain">
        {has && <div className="c-section-row"><h2>Borrow more</h2></div>}
        {ready.length > 1 && <div className="c-pills" role="tablist" aria-label="Which basket">{ready.map((x) => <button key={x.address} role="tab" aria-selected={x.address === h.address} onClick={() => setPick(x.address)}>{x.name}</button>)}</div>}
        <section className="c-card c-blines">
          <Line q="You get" a={ok ? `${money(amount)} in USDC` : "—"}>Straight to your account, to use however you like.</Line>
          <Line q="We lock" a={ok ? (lock > 0n ? `${money(lockValue)} of your ${money(h.value)}` : "Nothing more") : "—"}>
            It's still yours and keeps earning. You can't cash that part out until you pay back.{ok && lock > 0n && lock < h.free && ` The other ${money(h.value - lockValue)} stays free.`}</Line>
          <Line q="What it costs" a={ok ? `About ${money(monthlyCost(amount, rate))} a month` : "—"}>At today's rate, {rate.toFixed(1)}% a year. The rate can change any time.</Line>
          <Line q="When to pay back" a="No due date">Pay any time, all at once or bit by bit. What you owe grows slowly until you do.</Line>
          <Line q="What can go wrong" a={sale ? `If ${money(sale.now)} falls to about ${money(sale.at)}` : "Your basket can be sold"}>
            {sale ? "That's the locked part of your basket. " : ""}If it loses too much value, some or all of it can be sold to pay back the loan, without any notice. Interest slowly brings that point closer.</Line>
        </section>
        <p className="small muted">Don't plan to pay it back? <button className="c-link" onClick={() => navigate(`/vault/${h.address}`)}>Cash out part of your basket instead.</button> There's no interest.</p>
        <p className="small muted">Lenders see your basket through its <button className="c-link" onClick={() => navigate("/passport")}>Collateral Passport</button>: its price, how fast it turns into cash, and how much is sensible to lend.</p>
      </div>
      <aside className="c-move" aria-label="Borrow">
        <label className="c-amount"><span>How much do you need?</span>
          <input id="borrow-amount" className="num" inputMode="decimal" placeholder="0" value={text} onChange={(e) => setText(e.target.value)} /><em>USDC</em></label>
        <div className="c-amount-meta"><span data-most>You can borrow up to {money(most)}{has ? " more" : ""}</span></div>
        {bad && text && <div className="c-note c-note-bad" role="alert">{bad}</div>}
        {sale && <p className="c-reassure" data-risk>If the {money(sale.now)} we lock falls to about {money(sale.at)}, it can be sold without notice.</p>}
        <button className="c-btn c-btn-iris c-move-go" data-act="borrow" disabled={!ok || !!run.busy} onClick={() => run.run("borrow", async () => {
          try { await act().call(m.pool, "submit", submitArgs(me, buildBorrow(m, h.address, lock, amount))); } catch (e: any) { throw new Error(friendly(String(e?.message ?? e))); }
          const said = `${money(amount)} is in your account. Pay it back any time to unlock your basket.`;
          done(said);
          return said;
        })}>{run.busy ? "Confirm with your passkey…" : ok ? (lock > 0n ? `Lock it and get ${money(amount)}` : `Get ${money(amount)}`) : "Enter an amount"}</button>
        {run.error && <div className="c-note c-note-bad" role="alert">{run.error}</div>}
        <p className="c-reassure">One confirmation does both: it locks the basket and sends you the money.</p>
        <p className="c-fee-line">{sponsored ? "No network fees for you: Constella pays them." : "Your wallet pays the small network fees."}</p>
      </aside>
    </div>
  );
}

function LoanView({ m, loan, holdings, usdc, me, act, done, refresh, sponsored }:
  { m: Market; loan: Loan; holdings: Holding[]; usdc: bigint; me: string; act: Act; done: (m: string) => void; refresh: () => void; sponsored: boolean }) {
  const [side, setSide] = useState<"all" | "some">("all");
  const [text, setText] = useState("");
  const [step, setStep] = useState<string | null>(null);
  const run = useAction();
  const st = STATE[loanState(loan)], sale = saleValue(loan), rate = borrowRate(m);
  const name = (a: string) => holdings.find((h) => h.address === a)?.name ?? "basket";
  const free = Object.fromEntries(holdings.map((h) => [h.address, h.free]));
  const plan = planClose(m, loan, free, usdc, Object.fromEntries(holdings.map((h) => [h.address, h.instant])));
  const used = loan.limit > 0n ? Number(loan.debt * 100n / loan.limit) : 100;
  const submit = (r: Parameters<typeof submitArgs>[1]) => act().call(m.pool, "submit", submitArgs(me, r));

  const { chain } = useSession();
  const balanceOf = async (a: string) => BigInt(await chain.view(a, "balance", [sv.addr(me)]));
  const payAll = () => run.run("all", async () => {
    let n = 0;
    try {
      await closeLoan(m, {
        read: async () => {
          const [now, balance, free, instant] = await Promise.all([readLoan(chain, m, me), balanceOf(m.usdc),
            Promise.all(holdings.map(async (h) => [h.address, await balanceOf(h.address)] as const)),
            Promise.all(holdings.map(async (h) => [h.address, await instantOf(chain, h.address)] as const))]);
          return { loan: now, balance, free: Object.fromEntries(free), instant: Object.fromEntries(instant) };
        },
        unlock: (basket, shares) => submit([{ type: WITHDRAW_COLLATERAL, asset: basket, amount: shares }]),
        cash: (basket, shares) => act().call(basket, "redeem", [sv.i128(shares), sv.addr(me), sv.addr(me), sv.addr(me)]),
        pay: (now, balance) => submit(buildRepay(m, now, now.debt, balance)),
      }, (kind, left) => { n += 1; setStep(n + left - 1 > 1 ? `${n} of ${n + left - 1}: ${SAY[kind]}` : null); });
    } catch (e: any) { refresh(); throw new Error(friendly(String(e?.message ?? e).replace(/^Error:\s*/, ""))); } finally { setStep(null); }
    done("Paid in full. Your basket is unlocked.");
    return "Paid in full.";
  });

  let amount = 0n, bad: string | null = null;
  try { amount = text.trim() ? parseUnits(text) : 0n; } catch (e: any) { bad = String(e.message); }
  if (!bad && amount > usdc) bad = `You have ${money(usdc)}.`;
  if (!bad && amount >= loan.debt && amount > 0n) bad = "That covers everything. Use Pay all, so your basket unlocks too.";
  return (
    <div className="c-vgrid c-rise" data-borrow="loan">
      <div className="c-vmain">
        <section className="c-stats c-vstats">
          <div className="c-stat2"><span>You owe</span><b className="num" data-debt>{loan.debt < 100_000n ? "<$0.01" : <Odo text={money(loan.debt)} />}</b><small>Grows about {money(monthlyCost(loan.debt, rate))} a month at {rate.toFixed(1)}% a year</small></div>
          <div className="c-stat2"><span>Locked</span><b className="num">{sale ? money(sale.now) : "—"}</b><small>{loan.locked.map((l) => name(l.basket)).join(" and ")}, still earning</small></div>
          <div className="c-stat2"><span>Can be sold if it falls to</span><b className="num">{sale ? money(sale.at) : "—"}</b><small>{sale ? "Without notice, to pay back the loan" : "The basket's price isn't available right now"}</small></div>
        </section>
        <section className="c-card c-loanbar">
          <div className="c-section-title"><h3>How your loan is doing</h3><Status kind={st.kind}>{st.text}</Status></div>
          <Beads value={Math.min(used, 100)} max={100} cells={40} warn={loanState(loan) === "act"} label={`${used}% of the limit used`} />
          <small className="muted">You're using {used}% of what your basket can cover. At 100% it can be sold.</small>
        </section>
      </div>
      <aside className="c-move" aria-label="Pay back">
        <div className="c-pills full" role="tablist"><button role="tab" aria-selected={side === "all"} onClick={() => setSide("all")}>Pay all</button>
          <button role="tab" aria-selected={side === "some"} onClick={() => setSide("some")} data-tab="pay-some">Pay some</button></div>
        {side === "all" ? (
          <>
            <div className="c-amount-meta"><span>You owe {money(loan.debt)}</span><span data-usdc>You have {money(usdc)}</span></div>
            {plan && plan.length > 1 && <div className="c-note" data-plan>{loan.debt - usdc < 1_000_000n ? "A little interest was added since you borrowed" : `You're ${money(loan.debt - usdc)} short`}, so this also cashes out {money(cashed(plan, m))} of your basket to cover it. You'll confirm {plan.length} times.</div>}
            {!plan && <div className="c-note" data-plan="none">{loan.debt > usdc ? `You're ${money(loan.debt - usdc)} short` : "You're a fraction short"}, and your basket can't safely cover that right now. Pay some first, or add USDC.</div>}
            <button className="c-btn c-btn-iris c-move-go" data-act="repay-all" disabled={!plan || !!run.busy} onClick={payAll}>{run.busy === "all" ? step ?? "Confirm with your passkey…" : "Pay all and unlock"}</button>
          </>
        ) : (
          <>
            <label className="c-amount"><span>Amount</span><input id="repay-amount" className="num" inputMode="decimal" placeholder="0" value={text} onChange={(e) => setText(e.target.value)} /><em>USDC</em></label>
            <div className="c-amount-meta"><span>You have {money(usdc)}</span></div>
            {bad && text && <div className="c-note c-note-bad" role="alert">{bad}</div>}
            <button className="c-btn c-btn-dark c-move-go" data-act="repay-some" disabled={amount <= 0n || !!bad || !!run.busy} onClick={() => run.run("some", async () => {
              try { await submit(buildRepay(m, loan, amount, usdc)); } catch (e: any) { throw new Error(friendly(String(e?.message ?? e))); }
              setText("");
              done(`Paid ${money(amount)}. Your basket stays locked until the rest is paid.`);
              return "Paid.";
            })}>{run.busy === "some" ? "Confirm with your passkey…" : "Pay back"}</button>
          </>
        )}
        {run.error && <div className="c-note c-note-bad" role="alert">{run.error}</div>}
        <p className="c-fee-line">{sponsored ? "No network fees for you: Constella pays them." : "Your wallet pays the small network fees."}</p>
      </aside>
    </div>
  );
}

const SAY: Record<CloseStep["kind"], string> = { unlock: "unlocking a little…", cash: "cashing it out…", pay: "paying the loan…" };
const cashed = (plan: CloseStep[], m: Market) => plan.reduce((n, s) => n + (s.kind === "cash" ? s.shares * (m.baskets[s.basket]?.price ?? 0n) / 10_000_000n : 0n), 0n);

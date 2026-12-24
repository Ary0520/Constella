/** Home (redesign, 2 Dec): a calm overview. Big light numbers, the basket coin,
 * Stella one sentence away, quick actions, and every basket as a card with its
 * mix and its status against its rules. */
import { useState } from "react";
import { useSession } from "../session";
import { basketStatus, formatUnits, listBaskets, readPosition, readVault, type SleeveView } from "../core/vaults";
import { sv } from "../core/chain";
import { loanState, myLoan } from "../core/borrow";
import { friendlyChainError } from "../core/errors";
import { homeTotals, offerTestMoney, readEach } from "../core/home";
import { assetName, COLORS } from "../core/labels";
import { loadProfile } from "../core/profile";
import { appPath, navigate } from "../router";
import { useAction, useAsync } from "../ui/hooks";
import { Icon } from "../ui/kit";
import { Beads, MixBeads, Odo, Skel, SkelCard, Status } from "../ui/v2";

export function userAddress(id: ReturnType<typeof useSession>["identity"]): string {
  return id?.kind === "passkey" ? id.account.address : id?.signer.address ?? "";
}

const usd = (u: bigint) => "$" + formatUnits(u);
const greeting = () => { const h = new Date().getHours(); return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening"; };

export { basketStatus };

function mix(sleeves: SleeveView[]) {
  const held = sleeves.some((s) => (s.weight_bps ?? 0) > 0);
  return sleeves.map((s, i) => ({ id: s.asset_id, weight: held ? s.weight_bps ?? 0 : s.target_weight_bps, color: COLORS[(i + 1) % COLORS.length] }));
}

export function Portfolio() {
  const { chain, identity, cfg } = useSession();
  const me = userAddress(identity);
  const name = loadProfile(me)?.name?.trim();
  const [ask, setAsk] = useState("");
  const q = useAsync(async () => {
    const baskets = await listBaskets(chain, me);
    const read = await myLoan(chain, baskets.filter((b) => b.shared).map((b) => b.address), me), credit = read === "unreadable" ? null : read;
    const locked = (a: string) => credit?.loan.locked.find((l) => l.basket === a)?.shares ?? 0n;
    const { rows, failed } = await readEach(baskets, async (b) => ({
      ...b, vault: await readVault(chain, b.address), pos: await readPosition(chain, b.address, me, locked(b.address)),
    }));
    const usdc = BigInt(await chain.view(cfg.assets.USDC, "balance", [sv.addr(me)]).catch(() => 0));
    return { rows, failed: failed.length, usdc, loan: credit && credit.loan.debt > 0n ? credit.loan : null, unread: read === "unreadable" };
  }, [me]);

  const act = useAction();
  const testMoney = () => act.run("faucet", async () => {
    try { await chain.relayer("/faucet", { address: me }); } catch (e: any) { throw new Error(friendlyChainError(String(e?.message ?? e))); }
    // The relayer answers once the transfer is sent; wait until the network shows it.
    for (let i = 0; i < 10; i++) {
      if (BigInt(await chain.view(cfg.assets.USDC, "balance", [sv.addr(me)]).catch(() => 0)) > 0n) break;
      await new Promise((done) => setTimeout(done, 1500));
    }
    q.reload();
    return "100 test USDC is in your account. It's test money, not real dollars.";
  });

  const { total, held: mine, unpriced } = homeTotals(q.data?.rows ?? []);
  const usdc = q.data?.usdc ?? 0n;
  const all = total + usdc;
  const open = (to: string) => (e: React.MouseEvent) => { e.preventDefault(); navigate(to); };
  const goAsk = (t: string) => navigate(`/new${t.trim() ? `?q=${encodeURIComponent(t.trim())}` : ""}`);
  return (
    <div className="c-page v2">
      <header className="c-hello c-rise">
        <h1>{greeting()}{name ? `, ${name}` : ""}.</h1>
        <p>Your money, held by rules you signed.</p>
      </header>

      <section className="c-hero">
        <div className="c-stats c-rise">
          <div className="c-stat2">
            <span>In your baskets</span>
            <b className="num" data-total>{q.data ? <Odo text={usd(total)} /> : <Skel w="70%" h={48} r={12} />}</b>
            <Beads value={Number(total)} max={Number(all) || 1} cells={24} small label="Share of your money in baskets" />
            <small>{!q.data ? "Reading the network…" : all > 0n ? `${Math.round((Number(total) / Number(all)) * 100)}% of your money is working by your rules` : unpriced ? "No price for your baskets right now" : "Nothing deposited yet"}</small>
          </div>
          <div className="c-stat2">
            <span>Ready to invest</span>
            <b className="num">{q.data ? <Odo text={usd(usdc)} /> : <Skel w="70%" h={48} r={12} />}</b>
            <Beads value={Number(usdc)} max={Number(all) || 1} cells={24} small label="Share of your money not in a basket" />
            <small>USDC in your account</small>
          </div>
          <div className="c-stat2">
            <span>Baskets you hold</span>
            <b className="num">{q.data ? <Odo text={String(mine)} /> : <Skel w="30%" h={48} r={12} />}</b>
            <Beads value={mine} max={Math.max(q.data?.rows.length ?? 1, 1)} cells={Math.max(q.data?.rows.length ?? 1, 1)} small label="Baskets you hold" />
            <small>{q.data ? `of ${q.data.rows.length} you can use` : ""}</small>
          </div>
        </div>
        <div className="c-coin c-hero-coin c-rise">
          <div className="c-basket-card-head"><span>Ask Stella</span><span className="c-orb" style={{ width: 26, height: 26 }} /></div>
          <p className="c-hero-q">What should your next basket be for?</p>
          <form className="c-mini-ask" onSubmit={(e) => { e.preventDefault(); goAsk(ask); }}>
            <input value={ask} onChange={(e) => setAsk(e.target.value)} placeholder="e.g. keep a quarter ready, let the rest earn" aria-label="Ask Stella" data-home-ask />
            <button type="submit" aria-label="Ask"><Icon name="arrow" /></button>
          </form>
          <div className="c-hero-chips">
            {["A quarter ready, the rest earning", "Savings, no lending"].map((t) => <button key={t} onClick={() => goAsk(t)}>{t}</button>)}
          </div>
        </div>
      </section>

      {unpriced > 0 && <div className="c-note" data-unpriced>{unpriced === 1 ? "One of your baskets has" : `${unpriced} of your baskets have`} no price right now, so the total above leaves {unpriced === 1 ? "it" : "them"} out.
        Your shares are still yours.</div>}
      {!!q.data?.failed && <div className="c-note" data-unread>We couldn't read {q.data.failed === 1 ? "one basket" : `${q.data.failed} baskets`} just now, so {q.data.failed === 1 ? "it's" : "they're"} missing here.
        <button className="c-btn c-btn-line c-btn-sm" onClick={q.reload}>Try again</button></div>}
      {q.data?.unread && <div className="c-note" data-loan-unread>We couldn't check your loan just now. If you have one, it's still there, and locked baskets may be missing from the numbers above.
        <button className="c-btn c-btn-line c-btn-sm" onClick={q.reload}>Try again</button></div>}
      {q.data?.loan && (
        <section className="c-loan-strip c-rise" data-loan>
          <div>
            <p><span>You owe</span><b className="num">{q.data.loan.debt < 100_000n ? "less than $0.01" : usd(q.data.loan.debt)}</b></p>
            <p><span>Locked for it</span><b className="num">{usd(q.data.rows.reduce((n, r) => n + (r.pos.lockedValue ?? 0n), 0n))}</b></p>
            <p><span>Yours after paying back</span><b className="num">{usd(all > q.data.loan.debt ? all - q.data.loan.debt : 0n)}</b></p>
          </div>
          <Status kind={{ room: "ok", watch: "busy", act: "warn" }[loanState(q.data.loan)] as "ok"}>{{ room: "Plenty of room", watch: "Keep an eye on it", act: "Pay some back now" }[loanState(q.data.loan)]}</Status>
          <button className="c-btn c-btn-dark" onClick={() => navigate("/borrow")} data-act="pay-back">Pay back</button>
        </section>
      )}
      {act.error && <div className="c-note c-note-bad" role="alert">{act.error}</div>}
      {act.done && <div className="c-note c-note-ok" role="status">{act.done}</div>}
      <div className="c-actions c-rise">
        {offerTestMoney({ kind: identity?.kind, usdc: q.data?.usdc, network: cfg.network.name ?? "" }) && (
          <button onClick={testMoney} disabled={!!act.busy} data-act="home-faucet"><Icon name="spark" />{act.busy ? "Sending test money…" : "Get 100 test USDC"}</button>
        )}
        <button onClick={() => navigate("/new")}><Icon name="spark" />New basket with Stella</button>
        <button onClick={() => navigate("/bring")} data-act="bring-link"><Icon name="bridge" />Bring USDC from another chain<Icon name="out" /></button>
        <button onClick={() => navigate("/borrow")} data-act="borrow-link"><Icon name="passport" />Borrow against a basket<Icon name="out" /></button>
        <button onClick={() => navigate("/facts")}><Icon name="facts" />Check the facts<Icon name="out" /></button>
      </div>

      {q.error && (
        <div className="c-note c-note-bad">Could not read the network: {friendlyChainError(q.error)}
          <button className="c-btn c-btn-line c-btn-sm" onClick={q.reload}>Retry</button></div>
      )}
      {!q.data && !q.error && (
        <>
          <div className="c-section-row"><h2>Your baskets</h2><Skel w={60} h={12} /></div>
          <div className="c-grid c-grid-2"><SkelCard /><SkelCard /></div>
        </>
      )}
      {q.data && (
        <>
          <div className="c-section-row"><h2>Your baskets</h2><span className="muted small">{q.data.rows.length} total</span></div>
          <div className="c-grid c-grid-2">
            {q.data.rows.map((r) => {
              const st = basketStatus(r.vault);
              const m = mix(r.vault.sleeves);
              return (
                <a key={r.address} href={appPath(`/vault/${r.address}`)} className="c-bcard c-rise" data-basket={r.address} onClick={open(`/vault/${r.address}`)}>
                  <div className="c-bcard-top">
                    <div><h3>{r.vault.name}</h3><span className="muted small">{r.shared ? "Shared basket" : "Your basket"} · {r.vault.symbol}</span></div>
                    <span className="c-arrow"><Icon name="out" /></span>
                  </div>
                  <div className="c-bcard-nums">
                    <div><span>{r.pos.locked > 0n ? "Your position, part locked" : "Your position"}</span><b className="num">{r.pos.value === null ? "No price" : usd(r.pos.value)}</b></div>
                    <div><span>Basket size</span><b className="num sm">{r.vault.totalAssets === null ? "No price" : usd(r.vault.totalAssets)}</b></div>
                  </div>
                  <MixBeads parts={m} label={m.map((x) => `${assetName(x.id)} ${(x.weight / 100).toFixed(1)}%`).join(", ")} />
                  <ul className="c-mini-legend">{m.map((x) => <li key={x.id}><i style={{ background: x.color }} />{assetName(x.id).replace(/ \(.*\)/, "")}<b>{(x.weight / 100).toFixed(0)}%</b></li>)}</ul>
                  <Status kind={st.kind}>{st.text}</Status>
                </a>
              );
            })}
            <a href={appPath("/new")} className="c-bcard c-bcard-new c-rise" onClick={open("/new")}>
              <span className="c-orb" style={{ width: 44, height: 44 }} />
              <h3>Build a basket with Stella</h3>
              <p className="muted small">Tell her what the money is for. She proposes, you confirm every rule, one signature creates it.</p>
            </a>
          </div>
        </>
      )}
    </div>
  );
}

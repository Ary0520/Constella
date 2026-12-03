/** One basket (steps 10.3 + 10.5): what it holds against its signed rules,
 * your position, deposit / redeem, test USDC, open claims, policy. */
import { useState } from "react";
import { sv } from "../core/chain";
import { assetName } from "../core/labels";
import { formatUnits, parseUnits, readActivity, readBacking, readPosition, readVault, rebalanceStatus } from "../core/vaults";
import { BackingTable } from "./Facts";
import { addUsdcTrustline, friendbotFund, walletStatus } from "../core/wallet";
import { navigate } from "../router";
import { useSession } from "../session";
import { useAction, useAsync } from "../ui/hooks";
import { Badge, Icon } from "../ui/kit";
import { Odo, Skel, Status } from "../ui/v2";
import { basketStatus, userAddress } from "./Portfolio";

const usd = (u: bigint) => "$" + formatUnits(u);
const pct = (bps: number) => (bps / 100).toFixed(1) + "%";

/** Vault contract errors (VaultError codes) and service errors, in plain words. */
const VAULT_ERRORS: Record<string, string> = {
  "4": "This basket is paused by its admin, so it cannot take this action right now.",
  "8": "The basket does not have enough cash to pay this out right now. Redeem less, or wait for the keeper to raise cash.",
  "10": "A price is unavailable right now, so a normal redemption cannot value your shares. Use \"Redeem while a price is unavailable\" below.",
  "18": "This basket is full (its total limit).",
  "19": "That is above this basket's per-person limit.",
};
export function friendlyChainError(m: string): string {
  const code = /Error\(Contract, #(\d+)\)/.exec(m)?.[1];
  if (code && VAULT_ERRORS[code]) return VAULT_ERRORS[code];
  if (/RATE_LIMITED|once a day/i.test(m)) return "The test-USDC faucet gives each account one top-up a day. Try again tomorrow.";
  if (/faucet_refused|trustline/i.test(m)) return "This wallet needs to accept USDC first (button above).";
  if (/NotAllowedError|timed out/i.test(m)) return "The signature prompt was closed. Nothing was sent.";
  return m;
}

export function Vault({ id }: { id: string }) {
  const { chain, cfg, identity, actor } = useSession();
  const me = userAddress(identity);
  const q = useAsync(async () => {
    const [vault, pos, usdc, claim, wallet] = await Promise.all([
      readVault(chain, id), readPosition(chain, id, me),
      chain.view(cfg.assets.USDC, "balance", [sv.addr(me)]).catch(() => 0),
      chain.view(id, "get_claim", [sv.addr(me), sv.addr(cfg.assets.EURC)]).catch(() => 0),
      identity?.kind === "wallet" ? walletStatus(chain, me) : Promise.resolve(null),
    ]);
    return { vault, pos, usdc: BigInt(usdc), claim: BigInt(claim), wallet };
  }, [id, me]);
  const act = useAction();
  const activity = useAsync(() => readActivity(chain, id), [id]);
  const backing = useAsync(() => readBacking(chain, id), [id]);
  const [frozenPreview, setFrozenPreview] = useState<{ cash: bigint; claims: [string, bigint][] } | null>(null);
  const [dep, setDep] = useState("");
  const [red, setRed] = useState("");
  const [side, setSide] = useState<"deposit" | "withdraw">("deposit");
  const [tab, setTab] = useState<"holdings" | "rules" | "activity" | "backing">("holdings");
  const [celebrate, setCelebrate] = useState<string | null>(null);

  const run = (label: string, f: () => Promise<string>) => act.run(label, async () => {
    try { const m = await f(); q.reload(); return m; } catch (e: any) { throw new Error(friendlyChainError(String(e?.message ?? e))); }
  });
  const user = (n: bigint) => [sv.i128(n), sv.addr(me), sv.addr(me), sv.addr(me)];

  const d = q.data;
  const v = d?.vault;
  const st = v ? basketStatus(v) : null;
  return (
    <div className="c-page v2">
      <header className="c-vhead c-rise">
        <button className="c-back" onClick={() => navigate("/")}>← Home</button>
        <div className="c-vtitle">
          <h1>{v?.name ?? <Skel w={420} h={44} r={12} style={{ maxWidth: "80vw" }} />}</h1>
          {v && <span className="c-symchip">{v.symbol}</span>}
          {st && <Status kind={st.kind}>{st.text}</Status>}
        </div>
        <span className="addr">{id}</span>
      </header>
      {q.error && <div className="c-note c-note-bad">Could not read this basket: {q.error}</div>}
      {!d && !q.error && (
        <div className="c-vgrid" aria-busy="true">
          <div className="c-vmain">
            <section className="c-stats c-vstats">{[0, 1, 2].map((i) => (
              <div key={i} className="c-stat2"><Skel w={100} h={13} /><Skel w="75%" h={42} r={12} /><Skel w={80} h={12} /></div>))}</section>
            <Skel h={46} r={23} />
            <section className="c-holdings">{[0, 1].map((i) => (
              <div key={i} className="c-hold"><div className="c-hold-top"><div style={{ display: "grid", gap: 6, flex: 1 }}><Skel w="45%" h={16} /><Skel w={70} h={12} /></div><Skel w={90} h={32} /></div><Skel h={14} r={5} /></div>))}</section>
          </div>
          <aside className="c-move"><Skel h={46} r={23} /><Skel h={110} r={20} /><Skel w="60%" h={12} /><Skel h={52} r={26} /></aside>
        </div>
      )}
      {d && v && (
        <div className="c-vgrid">
          <div className="c-vmain">
            <section className="c-stats c-vstats c-rise">
              <div className="c-stat2"><span>Your position</span><b className="num" data-pos>{usd(d.pos.value)}</b>
                <small>{formatUnits(d.pos.shares, 4)} shares</small></div>
              <div className="c-stat2"><span>Value per share</span><b className="num">{v.navConservative !== null ? <Odo text={formatUnits(v.navConservative, 4)} /> : "unpriced"}</b>
                <small>Conservative price</small></div>
              <div className="c-stat2"><span>Basket size</span><b className="num">{usd(v.totalAssets)}</b>
                <small>{v.apr !== null ? `Realised ${v.apr.toFixed(2)}% a year` : "Return: not enough history yet"}</small></div>
            </section>

            {v.paused && <div className="c-note"><Badge kind="warn">Paused</Badge> Its admin paused this basket.</div>}
            {(() => {
              const outOfBand = v.totalAssets > 0n && v.sleeves.some((s) => s.weight_bps !== null && Math.abs(s.weight_bps - s.target_weight_bps) > s.band_bps);
              const rs = rebalanceStatus(outOfBand, activity.data?.[0]?.at ?? null);
              if (rs === "ok" || !activity.data) return null;
              return rs === "soon"
                ? <div className="c-note" data-rebalance="soon">Some holdings are outside their allowed range. The keeper checks every 5 minutes and should rebalance shortly.</div>
                : <div className="c-note" data-rebalance="waiting"><span><b>The keeper is waiting, on purpose.</b> Some holdings are outside their allowed range, but the market
                    for at least one asset is too thin right now to trade within this basket's rule of at most {v.maxSlippageBps !== null ? (v.maxSlippageBps / 100).toFixed(2) + "%" : "its"} slippage per trade.
                    Rather than trade at a bad price, it keeps that part in cash and tries again every 5 minutes. On testnet the euro (EURC) market is tiny, so this is expected for euro baskets above about $1.</span></div>;
            })()}

            <div className="c-pills" role="tablist" aria-label="Basket details">
              {([["holdings", "What it holds"], ["rules", "Its rules"], ["activity", "Activity"], ["backing", "Backing"]] as const).map(([k, l]) => (
                <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} data-tab={k}>{l}</button>
              ))}
            </div>

            {tab === "holdings" && (
              <section className="c-holdings c-rise">
                {v.sleeves.map((s) => {
                  const now = s.weight_bps ?? 0;
                  const lo = Math.max(0, s.target_weight_bps - s.band_bps), hi = Math.min(10000, s.target_weight_bps + s.band_bps);
                  const out = s.weight_bps !== null && Math.abs(now - s.target_weight_bps) > s.band_bps && v.totalAssets > 0n;
                  const cells = 50, cell = 10000 / cells;
                  return (
                    <div key={s.contract_address} className="c-hold">
                      <div className="c-hold-top">
                        <div><b>{assetName(s.asset_id)}</b><small>{s.value === null ? "Value unavailable" : usd(s.value)}</small></div>
                        <div className="c-hold-now"><b className="num">{s.weight_bps === null ? "—" : pct(now)}</b><small>target {pct(s.target_weight_bps)}</small></div>
                      </div>
                      <div className="c-beads sm c-band" role="img" aria-label={`Now ${pct(now)}, allowed ${pct(lo)} to ${pct(hi)}`}>
                        {Array.from({ length: cells }, (_, i) => {
                          const mid = i * cell + cell / 2;
                          const cls = [mid <= now ? (out ? "warn" : "on") : "", mid >= lo && mid <= hi ? "band" : ""].join(" ").trim();
                          return <i key={i} className={cls} style={{ transitionDelay: `${i * 10}ms` }} />;
                        })}
                      </div>
                      <small className="muted">Allowed {pct(lo)} – {pct(hi)}{out ? " · moving back into range" : ""}{s.weight_bps === null ? " · price unavailable" : ""}</small>
                    </div>
                  );
                })}
                {v.totalAssets === 0n && <p className="muted small">Nothing held yet: these are the signed targets. Your first deposit fills them.</p>}
              </section>
            )}

            {tab === "rules" && (
              <section className="c-card c-rise">
                <div className="c-section-title"><h3>Rules engraved on this basket</h3><Badge kind="live">Enforced on chain</Badge></div>
                <table className="c-table">
                  <thead><tr><th>Asset</th><th className="r">Target</th><th className="r hide-sm">Allowed band</th><th className="r">Now</th></tr></thead>
                  <tbody>{v.sleeves.map((s) => (
                    <tr key={s.contract_address}><td>{assetName(s.asset_id)}</td><td className="r num">{pct(s.target_weight_bps)}</td>
                      <td className="r num hide-sm">{pct(Math.max(0, s.target_weight_bps - s.band_bps))} – {pct(Math.min(10000, s.target_weight_bps + s.band_bps))}</td>
                      <td className="r num">{s.weight_bps === null ? <Badge kind="warn">unpriced</Badge> : pct(s.weight_bps)}</td></tr>
                  ))}</tbody>
                </table>
                <p className="muted small" style={{ marginTop: 14 }}>
                  The keeper rebalances only when a holding leaves its band, and only the difference (deposits and withdrawals net out first).
                  {v.maxSlippageBps !== null && ` No trade more than ${(v.maxSlippageBps / 100).toFixed(2)}% below the fair price.`}
                  {" "}Fee: {v.feeBps / 100}% of profit above the high-water mark, never more than 0.20% a year; nothing when there is no profit.
                </p>
                {v.policyHash && <p className="addr" style={{ marginTop: 8 }}>Policy hash {v.policyHash}</p>}
              </section>
            )}

            {tab === "activity" && (
              <section className="c-card c-rise">
                <div className="c-section-title"><h3>Recent activity</h3><span className="muted small">last month, from the network</span></div>
                {activity.error && <p className="small muted">Activity is unavailable right now.</p>}
                {!activity.data && !activity.error && <p className="small muted">Loading…</p>}
                {activity.data?.length === 0 && <p className="small muted">Nothing recent.</p>}
                {activity.data && activity.data.length > 0 && (
                  <ul className="c-feed" data-activity>{activity.data.map((a) => (
                    <li key={a.tx + a.label}><Status kind={/rebalanc/i.test(a.label) ? "busy" : /redeem|withdraw/i.test(a.label) ? "off" : "ok"}>{a.label}</Status>
                      <span className="muted small">{new Date(a.at).toLocaleString()}</span>
                      <a className="addr hide-sm" href={`https://stellar.expert/explorer/testnet/tx/${a.tx}`} target="_blank" rel="noreferrer">{a.tx.slice(0, 10)}…</a></li>
                  ))}</ul>
                )}
              </section>
            )}

            {tab === "backing" && (
              <section className="c-card c-rise">
                <div className="c-section-title"><h3>Is it fully backed?</h3><Badge kind="live">Live from the chain</Badge></div>
                {backing.data ? <BackingTable rows={backing.data} /> : <p className="small muted">{backing.error ? "Could not check right now." : "Checking…"}</p>}
              </section>
            )}
          </div>

          <aside className="c-move c-rise" aria-label="Move money">
            <div className="c-pills full" role="tablist">
              <button role="tab" aria-selected={side === "deposit"} onClick={() => setSide("deposit")} data-tab="deposit">Deposit</button>
              <button role="tab" aria-selected={side === "withdraw"} onClick={() => setSide("withdraw")} data-tab="withdraw">Withdraw</button>
            </div>
            {d.wallet && !d.wallet.exists && (
              <div className="c-note">This wallet account is not on testnet yet.
                <button className="c-btn c-btn-dark c-btn-sm" disabled={!!act.busy}
                  onClick={() => run("fund", async () => { await friendbotFund(chain, me); return "Funded with test XLM."; })}>Fund it</button></div>
            )}
            {d.wallet?.exists && !d.wallet.hasTrustline && (
              <div className="c-note">Your wallet needs to accept USDC first.
                <button className="c-btn c-btn-dark c-btn-sm" disabled={!!act.busy}
                  onClick={() => run("trust", async () => {
                    if (identity?.kind !== "wallet") throw new Error("Connect your wallet again.");
                    await addUsdcTrustline(chain, identity.signer); return "USDC enabled.";
                  })}>Enable USDC</button></div>
            )}
            {side === "deposit" ? (
              <>
                <label className="c-amount"><span>Amount</span>
                  <input id="dep" className="num" inputMode="decimal" placeholder="0" value={dep} onChange={(e) => setDep(e.target.value)} />
                  <em>USDC</em></label>
                <div className="c-amount-meta"><span data-usdc>You have {usd(d.usdc)}</span>
                  <button onClick={() => setDep(formatUnits(d.usdc, 7).replace(/,/g, ""))} disabled={d.usdc === 0n}>Max</button></div>
                <p className="c-reassure">Your deposit buys shares at the conservative price. You can withdraw any time; the instant part pays out straight away.</p>
                <button className="c-btn c-btn-iris c-move-go" disabled={!!act.busy || v.paused} data-act="deposit"
                  onClick={() => run("deposit", async () => {
                    const n = parseUnits(dep);
                    if (n > d.usdc) throw new Error(`You have ${usd(d.usdc)} USDC. Get test USDC below or deposit less.`);
                    await actor().call(id, "deposit", user(n)); setDep("");
                    setCelebrate(usd(n)); setTimeout(() => setCelebrate(null), 3800);
                    return `Deposited ${usd(n)}.`;
                  })}>{act.busy === "deposit" ? "Confirm with your passkey…" : "Deposit"}</button>
              </>
            ) : (
              <>
                <label className="c-amount"><span>Shares</span>
                  <input id="red" className="num" inputMode="decimal" placeholder="0" value={red} onChange={(e) => setRed(e.target.value)} />
                  <em>shares</em></label>
                <div className="c-amount-meta"><span>You hold {formatUnits(d.pos.shares, 4)}</span>
                  <button data-act="redeem-all" disabled={d.pos.shares === 0n} onClick={() => setRed(formatUnits(d.pos.shares, 7).replace(/,/g, ""))}>All</button></div>
                <button className="c-btn c-btn-dark c-move-go" disabled={!!act.busy} data-act="redeem"
                  onClick={() => run("redeem", async () => {
                    const n = parseUnits(red);
                    if (n > d.pos.shares) throw new Error(`You hold ${formatUnits(d.pos.shares, 4)} shares.`);
                    await actor().call(id, "redeem", user(n)); setRed(""); return "Withdrawn. USDC is back in your account.";
                  })}>{act.busy === "redeem" ? "Confirm…" : "Withdraw"}</button>
                {v.sleeves.some((s) => !s.priced) && d.pos.shares > 0n && (
                  <div className="c-note" style={{ flexDirection: "column" }} data-frozen>
                    <span>A holding has no valid price right now. You can still withdraw: you get its cash part now and a claim for the rest, which the keeper pays in USDC once the price is back.</span>
                    {frozenPreview && <span className="small">For {red || "these"} shares: {usd(frozenPreview.cash)} now
                      {frozenPreview.claims.map(([a, n]) => ` + a claim of ${formatUnits(n)} units of ${a === cfg.assets.EURC ? "EURC" : a.slice(0, 6)}`).join("")}.</span>}
                    <div className="c-row">
                      <button className="c-btn c-btn-line c-btn-sm" disabled={!!act.busy} onClick={() => act.run("preview", async () => {
                        const p = await chain.view(id, "preview_redeem_frozen", [sv.i128(parseUnits(red))]);
                        setFrozenPreview({ cash: BigInt(p.cash), claims: (p.claims as any[]).map(([a, n]: any) => [String(a), BigInt(n)]) });
                      })}>Preview</button>
                      <button className="c-btn c-btn-dark c-btn-sm" disabled={!!act.busy} data-act="redeem-frozen" onClick={() => run("frozen", async () => {
                        const n = parseUnits(red);
                        if (n > d.pos.shares) throw new Error(`You hold ${formatUnits(d.pos.shares, 4)} shares.`);
                        await actor().call(id, "redeem_frozen", user(n)); setRed(""); setFrozenPreview(null);
                        return "Withdrawn: cash is in your account; the rest is a claim the keeper pays once the price is back.";
                      })}>Withdraw while a price is unavailable</button>
                    </div>
                  </div>
                )}
              </>
            )}
            {act.error && <div className="c-note c-note-bad" role="alert">{act.error}</div>}
            {act.done && <div className="c-note c-note-ok" role="status">{act.done}</div>}
            {d.claim > 0n && (
              <div className="c-note">You have an open EURC claim of {formatUnits(d.claim)} units. It was set aside
                while the euro price was unavailable; the keeper pays it in USDC once EURC is priced again.</div>
            )}
            <div className="c-move-more">
              <button disabled={!!act.busy} data-act="faucet"
                onClick={() => run("faucet", async () => { await chain.relayer("/faucet", { address: me }); return "100 test USDC is on its way."; })}>
                <Icon name="spark" />Get 100 test USDC <small>once a day</small></button>
              <button onClick={() => navigate(`/bring?basket=${id}`)} data-act="bring-here"><Icon name="bridge" />Bring USDC from Base or Ethereum<Icon name="out" /></button>
            </div>
            <p className="c-fee-line">{identity?.kind === "passkey" ? "No network fees for you: Constella pays them." : "Your wallet pays the small network fees."}</p>
          </aside>
        </div>
      )}
      {celebrate && (
        <div className="c-celebrate" aria-live="polite">
          <span className="c-orb" style={{ width: 34, height: 34 }} />
          <div><b>{celebrate} is in your basket.</b><small>It's now held by the rules you signed.</small></div>
        </div>
      )}
    </div>
  );
}

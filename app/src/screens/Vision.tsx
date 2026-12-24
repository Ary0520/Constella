/** Step 10.7: the founding-doc vision, honestly gated. Assets (the closed
 * universe every basket is built from) and the Collateral Passport (borrow
 * against a basket token). Live parts read the chain / registry; everything
 * else is visible but disabled with the reason (feature availability list). */
import { readEach } from "../core/home";
import { formatUnits, listBaskets, readVault } from "../core/vaults";
import { engineUrl } from "../core/stack";
import { capacityRows, ltvText, readPassport } from "../core/passport";
import { navigate } from "../router";
import { useSession } from "../session";
import { useAsync } from "../ui/hooks";
import { Badge } from "../ui/kit";
import { Beads, Skel, Status } from "../ui/v2";
import { breakableId, sleeveLabel } from "../core/labels";
import { Page } from "../ui/Shell";
import { userAddress } from "./Portfolio";

const TIER = ["Instant", "Within 24 hours", "Within a week", "Longer"];
const GATED = [
  { name: "Franklin OnChain US Government Money Fund", id: "BENJI", kind: "US T-bill fund", note: "Available when the issuer partnership is live (allow-listed token)." },
  { name: "Ondo US Dollar Yield", id: "USDY", kind: "Yield dollar", note: "Available when the issuer partnership is live (allow-listed token)." },
  { name: "Spiko US T-Bills", id: "USTBL", kind: "US T-bill fund", note: "Available when the issuer partnership is live (allow-listed token)." },
  { name: "Spiko Euro T-Bills", id: "EUTBL", kind: "Euro T-bill fund", note: "Available when the issuer partnership is live (allow-listed token)." },
  { name: "Janus Henderson / Centrifuge Nasdaq-100 tracker", id: "JQQQ", kind: "Tokenized equities, professional investors ($100k minimum)", note: "Gated equities, for institutional treasuries through a licensed partner." },
  { name: "DTCC Tokenization Service securities", id: "DTS", kind: "Tokenized equities", note: "Later phase, once DTC-tokenized securities reach Stellar." },
];

export function Assets() {
  const { cfg } = useSession();
  const q = useAsync(async () => (await (await fetch(engineUrl(cfg) + "/registry")).json()).assets as any[], []);
  return (
    <Page title="Assets" sub="The closed universe every basket is built from. The engine never picks anything outside this list.">
      <section className="c-card">
        <div className="c-section-title"><h3>Live on testnet</h3><Badge kind="live">Eligible now</Badge></div>
        {q.error && <div className="c-note c-note-bad">Could not load the registry: {q.error}</div>}
        <table className="c-table">
          <thead><tr><th>Asset</th><th className="hide-sm">Issuer</th><th>Type</th><th className="r">Redeemable</th></tr></thead>
          <tbody>{(q.data ?? []).filter((a) => a.is_active).map((a) => (
            <tr key={a.asset_id}><td>{a.display_name}<span className="addr" style={{ display: "block", wordBreak: "normal" }}>{breakableId(a.asset_id)}</span></td>
              <td className="hide-sm">{a.issuer}</td><td>{sleeveLabel(a.sleeve_type, a.currency)}</td><td className="r">{TIER[a.liquidity_tier] ?? "—"}</td></tr>
          ))}</tbody>
        </table>
      </section>
      <section className="c-card">
        <div className="c-section-title"><h3>Coming with issuer partners</h3><Badge kind="gated">Not available yet</Badge></div>
        <div className="c-grid c-grid-2">
          {GATED.map((g) => (
            <div key={g.id} className="c-card-flat c-gated" aria-disabled="true">
              <div className="c-section-title" style={{ marginBottom: 6 }}><b>{g.name}</b><Badge kind="gated">{g.id}</Badge></div>
              <p className="small muted">{g.kind}. {g.note}</p>
            </div>
          ))}
        </div>
        <p className="small muted" style={{ marginTop: 14 }}>Professional and institutional investor classes and allow-listed (gated) baskets come through a licensed partner.</p>
      </section>
    </Page>
  );
}

function Copy({ text }: { text: string }) {
  return <button className="c-btn c-btn-line c-btn-sm" onClick={() => navigator.clipboard?.writeText(text).catch(() => undefined)}>Copy</button>;
}

export function Passport() {
  const { chain, identity } = useSession();
  const me = userAddress(identity);
  const q = useAsync(async () => {
    const baskets = await listBaskets(chain, me);
    return readEach(baskets, async (b) => {
      const v = await readVault(chain, b.address);
      return { ...b, name: v.name, nav: v.navConservative, total: v.totalAssets, p: await readPassport(chain, b.address) };
    });
  }, [me]);
  const kit = (b: any) => JSON.stringify({
    basket: b.name, share_token: b.p.kit.share_token, network: "stellar-testnet",
    price_feed: { standard: "SEP-40", contract: b.p.feed, asset: { Stellar: b.address }, method: "lastprice", rule: "lowest valid price; none = stop lending" },
    recommended_ltv_bps: b.p.risk.recommended_ltv_bps, haircut_bps: b.p.risk.recommended_haircut_bps,
    liquidation_threshold_bps: b.p.kit.liquidation_threshold_bps,
    exit_capacity_views: ["get_redemption_capacity", "get_risk_sheet", "get_listing_kit"],
    liquidation_route: "redeem(shares) on the basket returns USDC up to the instant capacity; if a price is frozen, redeem_frozen pays cash now + a claim",
  }, null, 2);
  return (
    <div className="c-page v2">
      <header className="c-hello c-rise">
        <h1>Collateral Passport</h1>
        <p>Borrow against a basket without selling it. Lenders read one conservative price, how fast it turns into cash, and a recommended loan-to-value, all from the chain.</p>
      </header>
      {q.error && <div className="c-note c-note-bad">Could not read the network: {q.error}</div>}
      {!q.data && !q.error && (
        <section className="c-pp" aria-busy="true">
          <div className="c-pp-main"><Skel w="55%" h={20} /><Skel w={120} h={13} /><Skel w={180} h={80} r={16} /><Skel w="70%" h={13} /></div>
          <div className="c-pp-cap">{[0, 1, 2, 3].map((i) => <div key={i} style={{ display: "grid", gap: 6 }}><Skel w="40%" h={13} /><Skel h={14} r={5} /></div>)}</div>
        </section>
      )}
      {!!q.data?.failed.length && <div className="c-note" data-unread>{q.data.failed.length === 1 ? "One basket is" : `${q.data.failed.length} baskets are`} missing here: a price is unavailable or the network didn't answer.</div>}
      {(q.data?.rows ?? []).map((b) => {
        const rows = capacityRows(b.p.capacity);
        return (
          <section key={b.address} className="c-pp c-rise" data-passport>
            <div className="c-pp-main">
              <div className="c-pp-head"><h3>{b.name}</h3>
                {b.p.listed ? <Status kind="ok">Listed for lenders</Status> : <Status kind="off">Not listed yet</Status>}</div>
              <div className="c-pp-power">
                <span>Borrowing power</span>
                <b className="num">{b.p.risk.recommended_ltv_bps > 0 ? `${b.p.risk.recommended_ltv_bps / 100}%` : "—"}</b>
                <small data-ltv>{ltvText(b.p.risk)}</small>
              </div>
              <div className="c-pp-kv">
                <div><span>Price lenders see</span><b className="num">{b.p.price !== null ? formatUnits(b.p.price, 4) : b.p.listed ? "none: lending stops" : "—"}</b></div>
                <div><span>Value per share</span><b className="num">{b.nav !== null ? formatUnits(b.nav, 4) : "unpriced"}</b></div>
                <div><span>Basket size</span><b className="num">{b.total === null ? "No price" : `$${formatUnits(b.total)}`}</b></div>
              </div>
            </div>
            <div className="c-pp-cap">
              <b className="small">How fast it turns into cash</b>
              {rows.map((r) => (
                <div key={r.label} className="c-pp-row">
                  <div><span>{r.label}</span><b className="num">{r.pct}%</b></div>
                  <Beads value={r.pct} max={100} cells={30} small label={`${r.label}: ${r.pct}%`} />
                  <small className="muted">${formatUnits(r.cumulative)}</small>
                </div>
              ))}
              <details><summary className="small">Lender listing kit</summary>
                <div style={{ display: "flex", gap: 8, alignItems: "flex-start", marginTop: 8 }}>
                  <pre className="addr" style={{ whiteSpace: "pre-wrap", flex: 1, minWidth: 0 }}>{kit(b)}</pre><Copy text={kit(b)} /></div>
              </details>
            </div>
          </section>
        );
      })}
      <div className="c-grid c-grid-2">
        {chain.cfg.contracts.borrow_pool ? (
          <section className="c-bcard">
            <div className="c-bcard-top"><h3>Borrow USDC against a basket</h3><Badge kind="live">Live on testnet</Badge></div>
            <p className="small">Lock a shared basket and borrow USDC without selling it. Your own baskets come next: a lending market lists each
              basket separately, so today it works with Constella's shared ones.</p>
            <button className="c-btn c-btn-dark" onClick={() => navigate("/borrow")} style={{ alignSelf: "flex-start" }} data-act="borrow">Borrow</button>
          </section>
        ) : (
          <section className="c-bcard c-gated" aria-disabled="true">
            <div className="c-bcard-top"><h3>Borrow USDC against a basket</h3><Badge kind="soon">Not on this network</Badge></div>
            <p className="small">There is no lending market for baskets here yet.</p>
          </section>
        )}
        <section className="c-bcard c-gated" aria-disabled="true">
          <div className="c-bcard-top"><h3>Other lending markets</h3><Badge kind="gated">Partners</Badge></div>
          <p className="small">Any lender can use the listing kit: the same SEP-40 feed, the exit capacity and the recommended loan-to-value, read from the chain.</p>
        </section>
      </div>
    </div>
  );
}

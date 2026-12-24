/** Step 12: "Don't trust it, check it." Public facts page: every contract and its
 * role, the rules and where they are enforced, exactly what admins can and cannot
 * do, live numbers labelled as live, a backing check, and the honest FAQ. */
import { ADMIN_POWERS, CONTRACT_ROLES, EXTERNAL, explorerLink, FAQ, RULES, type BackingRow } from "../core/facts";
import { assetName } from "../core/labels";
import { formatUnits, readBacking, readVault } from "../core/vaults";
import { useSession } from "../session";
import { useAsync } from "../ui/hooks";
import { Badge } from "../ui/kit";
import { Page } from "../ui/Shell";

const Live = () => <Badge kind="live">Live from the chain</Badge>;

export function BackingTable({ rows }: { rows: BackingRow[] }) {
  return (
    <div style={{ overflowX: "auto" }}><table className="c-table" data-backing>
      <thead><tr><th>Holding</th><th className="r">On the basket's books</th><th className="r">Actually held</th><th className="r">Check</th></tr></thead>
      <tbody>{rows.map((r) => (
        <tr key={r.contract_address}><td>{assetName(r.asset_id)}</td><td className="r num">{formatUnits(r.booked, 4)}</td>
          <td className="r num">{r.held === null ? "in the lending pool" : formatUnits(r.held, 4)}</td>
          <td className="r">{r.status === "backed" ? <Badge kind="live">Backed</Badge> : r.status === "short" ? <Badge kind="warn">Short</Badge>
                            : <Badge kind="gated">Lending position</Badge>}</td></tr>
      ))}</tbody>
    </table></div>
  );
}

export function Facts() {
  const { chain, cfg } = useSession();
  const live = useAsync(async () => {
    const [shared, count, backing] = await Promise.all([
      readVault(chain, cfg.contracts.vault), chain.view(cfg.contracts.vault_factory, "vault_count").catch(() => null),
      readBacking(chain, cfg.contracts.vault)]);
    return { shared, count: count === null ? null : Number(count), backing };
  }, []);
  const contracts = Object.entries(cfg.contracts);
  return (
    <Page title="Facts you can check" sub={<>Don't trust it, check it. Every address, rule and power below can be verified on the Stellar testnet explorer.
      Machine-readable copy: <a href="/facts.json">/facts.json</a>.</>}
      actions={<Badge kind="warn">Testnet · test money · not yet audited</Badge>}>
      <section className="c-card">
        <div className="c-section-title"><h3>Right now</h3><Live /></div>
        {live.error && <p className="small muted">Could not read the chain right now.</p>}
        <div className="c-kvs" data-live>
          <div className="c-kv"><span>Baskets created (current factory)</span><b className="num">{live.data ? live.data.count ?? "—" : "…"}</b></div>
          <div className="c-kv"><span>Shared Cash Reserve size</span><b className="num">{live.data ? (live.data.shared.totalAssets === null ? "No price right now" : "$" + formatUnits(live.data.shared.totalAssets)) : "…"}</b></div>
          <div className="c-kv"><span>Its value per share</span><b className="num">{live.data?.shared.navConservative != null ? formatUnits(live.data.shared.navConservative, 4) : "…"}</b></div>
        </div>
        <h3 style={{ margin: "8px 0 10px" }}>Is the shared basket fully backed?</h3>
        {live.data ? <BackingTable rows={live.data.backing} /> : <p className="small muted">…</p>}
        <p className="small muted" style={{ marginTop: 10 }}>Each basket page has the same check for that basket. Lending positions sit inside the lending pool;
          the basket re-measures them after every trade and undoes any trade that breaks its rules.</p>
      </section>

      <section className="c-card">
        <div className="c-section-title"><h3>What admins can and cannot do</h3></div>
        <p className="small">{ADMIN_POWERS.who}</p>
        <div className="c-grid c-grid-2" style={{ marginTop: 12 }}>
          <div><b className="small">Can</b><ul className="c-list" style={{ marginTop: 6 }}>{ADMIN_POWERS.can.map((x) => <li key={x}>{x}</li>)}</ul></div>
          <div><b className="small">Cannot</b><ul className="c-list" style={{ marginTop: 6 }}>{ADMIN_POWERS.cannot.map((x) => <li key={x}>{x}</li>)}</ul></div>
        </div>
      </section>

      <section className="c-card">
        <div className="c-section-title"><h3>The rules</h3></div>
        <div className="c-rules">{RULES.map((r) => (
          <div key={r.topic}><div><b>{r.topic}</b> {r.label === "example" ? <Badge kind="soon">Example</Badge> : <Badge kind="gated">Rule</Badge>}</div>
            <p className="small">{r.value}<span className="muted" style={{ display: "block" }}>Enforced by: {r.where}</span></p></div>
        ))}</div>
      </section>

      <section className="c-card">
        <div className="c-section-title"><h3>Every contract</h3><span className="muted small">{contracts.length + EXTERNAL.length} addresses</span></div>
        <div style={{ overflowX: "auto" }}><table className="c-table" data-contracts><tbody>
          {contracts.map(([k, a]) => (
            <tr key={k}><td style={{ minWidth: 180 }}><b>{CONTRACT_ROLES[k]?.name ?? k}</b><span className="muted small" style={{ display: "block" }}>{CONTRACT_ROLES[k]?.role}</span></td>
              <td><a className="addr" href={explorerLink(a)} target="_blank" rel="noreferrer">{a}</a></td></tr>
          ))}
          {EXTERNAL.map((e) => (
            <tr key={e.address}><td><b>{e.name}</b> <Badge kind="gated">Circle</Badge><span className="muted small" style={{ display: "block" }}>{e.role}</span></td>
              <td><a className="addr" href={explorerLink(e.address)} target="_blank" rel="noreferrer">{e.address}</a></td></tr>
          ))}
        </tbody></table></div>
      </section>

      <section className="c-card" data-faq>
        <div className="c-section-title"><h3>Questions with uncomfortable answers</h3></div>
        {FAQ.map((f) => <div key={f.q} style={{ marginBottom: 14 }}><b>{f.q}</b><p className="small" style={{ marginTop: 4 }}>{f.a}</p></div>)}
      </section>
    </Page>
  );
}

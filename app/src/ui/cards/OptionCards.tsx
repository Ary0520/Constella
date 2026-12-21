/** Stella v2 S2V-4: option cards in the chat. Fixed components filled from engine data (core/cards.ts), never free-form UI.
 * Compact by default (holdings, today's rate, the worst year and the stress at the same size, two actions); details open in place.
 * On every number: its source and time. Nothing here is a forecast. */
import { useState } from "react";
import { compareRows, type OptionCardData } from "../../core/cards";
import { plainReason } from "../../core/stella";
import { Beads } from "../v2";

export interface Chip { id: string; label: string; ok: boolean; why: string | null }

export function OptionCard({ c, onChoose }: { c: OptionCardData; onChoose: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="c-basket-card c-opt" data-option={c.id}>
      <div className="c-basket-card-head"><span>{c.title}</span><small className="muted">Testnet · test money</small></div>
      {c.subtitle && <p className="c-opt-sub">{c.subtitle}</p>}
      {c.holdings.map((h) => (
        <div key={h.asset} className="c-basket-row" data-holding={h.asset}>
          <div><b>{h.name}</b><small>{h.capPct != null ? `Limit ${h.capPct}% of the basket` : "The basket's own cash"}</small></div>
          <span className="num">{h.pct.toFixed(1)}%</span>
          <Beads value={h.pct * 100} max={10000} cells={24} small />
        </div>
      ))}
      <div className="c-opt-facts">
        <div data-fact="instant"><span>Instant cash, at least</span><b>{c.instantFloorPct}%</b></div>
        {c.past?.worst && <div data-fact="worst"><span>Worst 12 months (hypothetical)</span><b>{c.past.worst.replace("Worst 12 months: ", "")}</b></div>}
        {c.risk.pct != null && <div data-fact="stress"><span>Every holding at its worst year</span><b>{c.risk.pct.toFixed(1)}%</b></div>}
        {c.ratesLine && <p className="c-opt-rate" data-fact="rate">{c.ratesLine}</p>}
      </div>
      {c.risk.position != null && (
        <div className="c-opt-risk" aria-label={`${c.risk.label}: ${c.risk.scale}`}>
          <div className="c-opt-risk-bar"><i style={{ left: `${c.risk.position * 100}%` }} /></div>
          <small className="muted">{c.risk.scale} · {c.risk.label}</small>
        </div>
      )}
      {open && (
        <div className="c-opt-details" data-details>
          {c.holdings.map((h) => (
            <div key={h.asset} className="c-opt-holding">
              <b>{h.name}</b><small>{plainReason(h.asset)}</small><small>Rate: {h.rate}</small><small>{h.freeze}</small>
            </div>
          ))}
          {c.foreign.map((f) => <p key={f} className="c-opt-rate">{f}</p>)}
          {c.past && <div className="c-opt-past"><b>{c.past.headline}</b>
            <ul className="c-list">{c.past.best && <li>{c.past.best}</li>}{c.past.worst && <li>{c.past.worst}</li>}
              {c.past.stress && <li>{c.past.stress}</li>}{c.past.missing && <li>{c.past.missing}</li>}</ul>
            <small className="muted">{c.past.note} {c.past.sources}</small></div>}
          {c.differences.length > 0 && <ul className="c-list">{c.differences.map((d) => <li key={d.said}>You asked for <b>{d.said}</b>; this has <b>{d.got}</b>. <span className="muted">{d.why}</span></li>)}</ul>}
          <small className="muted">{c.ratesNote}</small>
          <p className="c-opt-costs"><b>Costs.</b> {c.costs}</p>
        </div>
      )}
      <div className="c-opt-actions">
        <button className="c-btn c-btn-dark" data-choose={c.id} onClick={onChoose}>Choose this</button>
        <button className="c-btn c-btn-line" onClick={() => setOpen((x) => !x)} aria-expanded={open}>{open ? "Fewer details" : "Details"}</button>
      </div>
    </div>
  );
}

export function CompareTable({ a, b }: { a: OptionCardData; b: OptionCardData }) {
  const rows = compareRows(a, b);
  return (
    <div className="c-basket-card c-opt-compare" data-compare>
      <div className="c-basket-card-head"><span>What differs</span></div>
      <table><thead><tr><th /><th>{a.title}</th><th>{b.title}</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.label}><td>{r.label}</td><td className="num">{r.a}</td><td className="num">{r.b}</td></tr>)}</tbody></table>
      <small className="muted">Past figures are hypothetical: nobody held these exact mixes. Not a forecast.</small>
    </div>
  );
}

export function OptionsBlock({ cards, chips, onChoose, onChip }:
  { cards: OptionCardData[]; chips: Chip[]; onChoose: (id: string) => void; onChip: (id: string) => void }) {
  const [compare, setCompare] = useState(false);
  return (
    <div className="c-opts" data-options>
      {cards.map((c) => <OptionCard key={c.id} c={c} onChoose={() => onChoose(c.id)} />)}
      {cards.length === 2 && (compare ? <CompareTable a={cards[0]} b={cards[1]} />
        : <button className="c-btn c-btn-line" data-act="compare" onClick={() => setCompare(true)}>Compare the two</button>)}
      {chips.length > 0 && (
        <div className="c-opt-chips" data-chips>
          <small className="muted">What if:</small>
          {chips.map((ch) => (
            <button key={ch.id} className="c-chip" data-chip={ch.id} disabled={!ch.ok} title={ch.why ?? undefined} onClick={() => onChip(ch.id)}>
              {ch.label}{!ch.ok && ch.why ? <small> · {ch.why}</small> : null}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

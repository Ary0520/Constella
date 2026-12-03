import type React from "react";
/** v2 design components (REDESIGN-BRIEF): bead meter, coin card, odometer number. */
import type { ReactNode } from "react";
import { Logo } from "./kit";

/** Rounded cells that fill: `value` of `max`, optional warning cells. */
export function Beads({ value, max = 100, cells = 28, warn = false, small = false, label }:
  { value: number; max?: number; cells?: number; warn?: boolean; small?: boolean; label?: string }) {
  const on = max > 0 ? Math.round((Math.max(0, Math.min(value, max)) / max) * cells) : 0;
  return (
    <div className={`c-beads${small ? " sm" : ""}`} role="img" aria-label={label ?? `${Math.round((value / (max || 1)) * 100)}%`}>
      {Array.from({ length: cells }, (_, i) => <i key={i} className={i < on ? (warn ? "warn" : "on") : ""} style={{ transitionDelay: `${i * 18}ms` }} />)}
    </div>
  );
}

/** Characters roll in like an odometer (static text for screen readers). */
export function Odo({ text }: { text: string }) {
  return (
    <span className="c-odo" aria-label={text}>
      {Array.from(text).map((ch, i) => <span key={i + ch} aria-hidden="true" style={{ animationDelay: `${i * 35}ms` }}>{ch}</span>)}
    </span>
  );
}

/** The engraved basket coin: the one rich object per screen. */
export function Coin({ children, title }: { children: ReactNode; title?: string }) {
  return (
    <div className="c-coin">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 18 }}>
        <span className="small" style={{ fontWeight: 600 }}>{title ?? "Your basket"}</span><Logo label={false} />
      </div>
      {children}
    </div>
  );
}

/** One segmented bead bar showing a mix: each cell coloured by the part it belongs to. */
export function MixBeads({ parts, cells = 40, label }: { parts: { weight: number; color: string }[]; cells?: number; label: string }) {
  const total = parts.reduce((n, p) => n + Math.max(0, p.weight), 0);
  const out: string[] = [];
  if (total > 0) {
    let acc = 0;
    for (const p of parts) {
      acc += Math.max(0, p.weight);
      const upto = Math.round((acc / total) * cells);
      while (out.length < upto) out.push(p.color);
    }
  }
  return (
    <div className="c-beads sm" role="img" aria-label={label}>
      {Array.from({ length: cells }, (_, i) => <i key={i} style={out[i] ? { background: out[i], transitionDelay: `${i * 12}ms` } : undefined} />)}
    </div>
  );
}

/** Coloured status dot + words. */
export function Status({ kind, children }: { kind: "ok" | "busy" | "warn" | "off"; children: ReactNode }) {
  return <span className={`c-status ${kind}`}><i />{children}</span>;
}

/** A shimmering placeholder shaped like the content that is coming. */
export function Skel({ w = "100%", h = 16, r = 10, style }: { w?: number | string; h?: number | string; r?: number; style?: React.CSSProperties }) {
  return <span className="c-sk" aria-hidden="true" style={{ width: w, height: h, borderRadius: r, ...style }} />;
}

/** A basket card while it loads. */
export function SkelCard() {
  return (
    <div className="c-bcard c-sk-card" aria-hidden="true">
      <div className="c-bcard-top"><div style={{ display: "grid", gap: 8, flex: 1 }}><Skel w="60%" h={20} /><Skel w="35%" h={13} /></div><Skel w={38} h={38} r={19} /></div>
      <div style={{ display: "grid", gap: 8 }}><Skel w={90} h={12} /><Skel w={150} h={40} /></div>
      <Skel h={14} r={5} /><Skel w="55%" h={12} />
    </div>
  );
}

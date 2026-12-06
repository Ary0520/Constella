// The real Constella UI, rebuilt as crisp vector components (never screenshots), so camera zooms stay sharp.
import { Img, interpolate, staticFile } from "remotion";
import { MONO, SANS } from "../fonts";
import { C, clamp, easeIO, easeOut, pop, ramp } from "../theme";

export const INK = "#0E0C16";
export const card: React.CSSProperties = {
  background: "#fff", borderRadius: 22, border: "1px solid rgba(20,18,28,.07)",
  boxShadow: "0 1px 0 rgba(255,255,255,.9) inset, 0 30px 60px -30px rgba(50,38,120,.35), 0 8px 20px -10px rgba(50,38,120,.12)",
};
export const label: React.CSSProperties = { fontFamily: MONO, fontSize: 13, letterSpacing: "0.08em", textTransform: "uppercase", color: C.mute };

export const Orb: React.FC<{ size: number; f: number; pulse?: number }> = ({ size, f, pulse = 0 }) => (
  <div style={{ width: size, height: size, borderRadius: 999, flex: "none",
    transform: `scale(${1 + Math.sin(f / 10) * 0.04 + pulse * 0.18})`,
    background: `radial-gradient(circle at 34% 30%, #fff 0%, #D9D1F7 40%, ${C.iris} 100%)`,
    boxShadow: `0 0 ${size * 0.5 + pulse * 40}px rgba(106,92,224,${0.35 + pulse * 0.4})` }} />
);

export const Dot: React.FC<{ c?: string; s?: number }> = ({ c = "#2BB673", s = 9 }) => (
  <span style={{ display: "inline-block", width: s, height: s, borderRadius: 9, background: c, marginRight: 9, transform: "translateY(-1px)" }} />
);

// Press: scale 1 → 0.96 → 1 over ~8 frames
export const press = (f: number, at: number) => interpolate(f - at, [0, 4, 9], [1, 0.95, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

export const Button: React.FC<{ children: React.ReactNode; f: number; at?: number; dark?: boolean; style?: React.CSSProperties }> = ({ children, f, at = -99, dark, style }) => (
  <div style={{ display: "inline-flex", alignItems: "center", gap: 10, padding: "12px 22px", borderRadius: 999,
    fontFamily: SANS, fontWeight: 500, fontSize: 18, transform: `scale(${press(f, at)})`,
    background: dark ? C.ink : C.iris, color: "#fff", boxShadow: "0 10px 24px -10px rgba(106,92,224,.7)", ...style }}>{children}</div>
);

// The cursor travels on an arc (quadratic bezier, control offset ~15%), eases, settles with a tiny overshoot.
export type CursorKey = { f: number; x: number; y: number; click?: boolean };
export const Cursor: React.FC<{ f: number; keys: CursorKey[]; dark?: boolean }> = ({ f, keys, dark }) => {
  let x = keys[0].x, y = keys[0].y;
  for (let i = 1; i < keys.length; i++) {
    const a = keys[i - 1], b = keys[i];
    if (f >= b.f) { x = b.x; y = b.y; continue; }
    if (f > a.f) {
      const dur = Math.min(42, b.f - a.f);
      const t = clamp((f - (b.f - dur)) / dur);
      const e = easeIO(t);
      const mx = (a.x + b.x) / 2 - (b.y - a.y) * 0.15, my = (a.y + b.y) / 2 + (b.x - a.x) * 0.15;
      x = (1 - e) ** 2 * a.x + 2 * (1 - e) * e * mx + e * e * b.x;
      y = (1 - e) ** 2 * a.y + 2 * (1 - e) * e * my + e * e * b.y;
      const over = t > 0.85 ? Math.sin((t - 0.85) / 0.15 * Math.PI) * 3 : 0;
      x += over; y += over;
    }
    break;
  }
  const clickAt = keys.filter((k) => k.click).map((k) => k.f);
  const s = clickAt.reduce((m, c) => m * press(f, c), 1);
  const ring = clickAt.map((c) => f - c).find((d) => d >= 0 && d < 18);
  return (
    <div style={{ position: "absolute", left: x, top: y, transform: `scale(${s})`, transformOrigin: "0 0", zIndex: 50 }}>
      {ring !== undefined && <div style={{ position: "absolute", left: -18 - ring * 1.2, top: -18 - ring * 1.2, width: 36 + ring * 2.4, height: 36 + ring * 2.4, borderRadius: 99, border: `2px solid ${C.iris}`, opacity: 1 - ring / 18 }} />}
      <svg width={30} height={34} viewBox="0 0 30 34" style={{ filter: "drop-shadow(0 4px 6px rgba(0,0,0,.25))" }}>
        <path d="M3 2 L3 27 L9.5 21 L14 31 L18.5 29 L14 19.5 L23 19.5 Z" fill={dark ? "#fff" : C.ink} stroke={dark ? C.ink : "#fff"} strokeWidth={2} strokeLinejoin="round" />
      </svg>
    </div>
  );
};

// Typing helper: characters appear on a human rhythm
export const typed = (text: string, f: number, start: number, cps = 2.6) => {
  let t = start, n = 0;
  for (let i = 0; i < text.length; i++) {
    const r = Math.abs((Math.sin(i * 12.9898) * 43758.5453) % 1);
    if (f < t) break;
    n = i + 1;
    t += cps + r * 1.6 + (text[i] === "." ? 8 : 0) + (text[i] === " " ? 0.8 : 0);
  }
  return { shown: text.slice(0, n), done: n >= text.length, end: t };
};

export const SLEEVES = [
  { name: "US dollar cash (USDC)", sub: "Digital dollars. You can take them out instantly, any time.", pct: 60, logo: "logos/usdc.svg" },
  { name: "USDC lending on Blend", sub: "Dollars lent out to earn a little interest.", pct: 15, logo: "logos/blend.svg" },
  { name: "US Treasuries (USTRY)", sub: "US government Treasury notes, as a token issued by Etherfuse.", pct: 25, logo: "logos/ustry.png" },
];
export const RULES = [ // word for word from the app's rule cards (app/src/core/stella.ts ruleMessages)
  { k: "Rule 1 of 5 · Instant cash", t: "At least 25% of the basket can always be taken out instantly." },
  { k: "Rule 2 of 5 · Per asset", t: "Apart from your dollar cash, no single asset will ever be more than 25% of it." },
  { k: "Rule 3 of 5 · Per company", t: "Apart from your dollar cash, no single company behind your assets will hold more than 30%." },
  { k: "Rule 4 of 5 · Rebalancing", t: "If a holding drifts more than 2 points from its target, it gets rebalanced." },
  { k: "Rule 5 of 5 · Fair prices", t: "No trade is ever made more than 0.5% below the fair price." },
];

export const BasketCard: React.FC<{ f: number; at: number; focus?: number }> = ({ f, at, focus = 0 }) => (
  <div style={{ width: 620, padding: "26px 30px 18px", borderRadius: 24,
    background: "linear-gradient(160deg, #F1EDFD 0%, #DCD3F8 100%)", border: "1px solid rgba(255,255,255,.9)",
    boxShadow: "0 40px 80px -36px rgba(70,56,160,.55)" }}>
    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
      <span style={{ fontFamily: SANS, fontSize: 17, fontWeight: 500, color: C.ink }}>Your basket</span>
      <span style={{ ...label, fontSize: 12 }}>Proposed by Stella</span>
    </div>
    {SLEEVES.map((s, i) => {
      const v = pop(f, at + 8 + i * 6, 15);
      const hl = i === 2 ? focus : 0;
      return (
        <div key={s.name} style={{ display: "flex", alignItems: "center", gap: 16, padding: "16px 0", borderTop: "1px solid rgba(20,18,28,.08)",
          opacity: clamp(v * 1.3), transform: `translateY(${(1 - v) * 24}px)`,
          background: hl ? `rgba(255,255,255,${hl * 0.6})` : undefined, margin: "0 -14px", paddingLeft: 14, paddingRight: 14, borderRadius: 14 }}>
          <Img src={staticFile(s.logo)} style={{ width: 40, height: 40, borderRadius: 99, background: "#fff", boxShadow: "0 6px 14px -6px rgba(40,30,90,.4)" }} />
          <div style={{ flex: 1 }}>
            <div style={{ fontFamily: SANS, fontSize: 19, fontWeight: 500, color: C.ink }}>{s.name}</div>
            <div style={{ fontFamily: SANS, fontSize: 14, color: C.mute, marginTop: 3 }}>{s.sub}</div>
          </div>
          <div style={{ fontFamily: SANS, fontSize: 30, fontWeight: 300, letterSpacing: "-0.03em", color: C.ink, fontVariantNumeric: "tabular-nums" }}>
            {(s.pct * ramp(f, at + 12 + i * 6, at + 72 + i * 6, easeOut)).toFixed(1)}%
          </div>
        </div>
      );
    })}
  </div>
);

export const RuleCard: React.FC<{ i: number; f: number; confirmAt: number }> = ({ i, f, confirmAt }) => {
  const ok = f >= confirmAt + 4;
  return (
    <div style={{ ...card, width: 800, padding: "22px 26px", display: "flex", alignItems: "center", gap: 20 }}>
      <div style={{ flex: 1 }}>
        <div style={{ ...label, color: C.iris, fontSize: 12 }}>{RULES[i].k}{ok && <span style={{ color: "#2BB673" }}>  ✓ confirmed</span>}</div>
        <div style={{ fontFamily: SANS, fontSize: 21, lineHeight: 1.35, color: C.ink, marginTop: 8 }}>{RULES[i].t}</div>
      </div>
      <Button f={f} at={confirmAt} style={{ background: ok ? "#2BB673" : C.iris, minWidth: 104, justifyContent: "center" }}>{ok ? "✓" : "Confirm"}</Button>
    </div>
  );
};

export const Toast: React.FC<{ f: number; at: number; title: string; sub: string; icon?: string }> = ({ f, at, title, sub }) => {
  const v = pop(f, at, 14);
  return (
    <div style={{ ...card, display: "flex", alignItems: "center", gap: 16, padding: "18px 24px", borderRadius: 18,
      opacity: clamp(v * 1.4), transform: `translateY(${(1 - v) * -30}px) scale(${0.9 + 0.1 * v})` }}>
      <Orb size={34} f={f} />
      <div>
        <div style={{ fontFamily: SANS, fontSize: 20, fontWeight: 500, color: C.ink }}>{title}</div>
        <div style={{ fontFamily: SANS, fontSize: 15, color: C.mute, marginTop: 2 }}>{sub}</div>
      </div>
    </div>
  );
};

// Bead meter, like the app's holdings bars
export const Beads: React.FC<{ n?: number; fill: number; color?: string }> = ({ n = 40, fill, color = C.iris }) => (
  <div style={{ display: "flex", gap: 4 }}>
    {Array.from({ length: n }, (_, i) => (
      <span key={i} style={{ width: 9, height: 9, borderRadius: 3, background: i < fill * n ? color : "rgba(106,92,224,.14)" }} />
    ))}
  </div>
);

export const AppChrome: React.FC<{ crumb: string; children: React.ReactNode; w?: number; h?: number }> = ({ crumb, children, w = 1440, h = 900 }) => (
  <div style={{ width: w, height: h, background: "#FBFAFD", borderRadius: 26, overflow: "hidden", position: "relative",
    boxShadow: "0 60px 120px -40px rgba(30,20,80,.45), 0 0 0 1px rgba(20,18,28,.06)" }}>
    <div style={{ height: 64, display: "flex", alignItems: "center", gap: 14, padding: "0 28px", borderBottom: "1px solid rgba(20,18,28,.06)", background: "#fff" }}>
      <Mark size={22} />
      <span style={{ fontFamily: SANS, fontSize: 16, color: C.mute }}>Constella  /  <span style={{ color: C.ink }}>{crumb}</span></span>
      <div style={{ flex: 1 }} />
      <span style={{ fontFamily: SANS, fontSize: 14, color: C.ink, padding: "7px 14px", borderRadius: 99, border: "1px solid rgba(20,18,28,.1)" }}><Dot />Stellar testnet</span>
    </div>
    <div style={{ position: "absolute", inset: "64px 0 0 0" }}>{children}</div>
  </div>
);

export const Mark: React.FC<{ size: number; color?: string }> = ({ size, color = C.ink }) => (
  <svg width={size} height={size} viewBox="0 0 94 94" fill={color}>
    <path d="M11.75 11.75H57.2812V20.5625H66.0938V27.9062H27.9062V52.875H19.0938V61.6875H11.75V11.75Z" />
    <path d="M61.6875 11.75H82.25V57.2812H73.4375V66.0938H66.0938V32.3125H70.5V16.1562H61.6875V11.75Z" />
    <path d="M82.25 61.6875V82.25H11.75V66.0938H23.5V57.2812H27.9062V66.0938H61.6875V70.5H77.8438V61.6875H82.25Z" />
  </svg>
);

export { easeIO, easeOut };

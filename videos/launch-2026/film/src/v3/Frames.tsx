// v3 styleframes: paper + ink, engraving as the signature device, real UI in pieces. Stills only, for a verdict.
import { useEffect, useState } from "react";
import { AbsoluteFill, Img, continueRender, delayRender, staticFile } from "remotion";
import { MONO, SANS, fontsReady } from "../fonts";

export const P = { paper: "#F6F5F1", ink: "#111014", grey: "#A3A0AA", iris: "#5B4BDB", line: "rgba(17,16,20,.08)" };

// Banknote guilloché: woven bands of fine phase-shifted waves (the lattice on a bank note's border and rosette)
export function rosette(r: number, k = 48, lobes = 14) {
  const paths: string[] = [];
  const bands = [ { R: r * 0.93, a: r * 0.06, n: lobes * 3 }, { R: r * 0.70, a: r * 0.10, n: lobes * 2 }, { R: r * 0.42, a: r * 0.12, n: lobes } ];
  for (const { R, a, n } of bands) {
    for (let j = 0; j < k; j++) {
      let d = "";
      const ph = (j / k) * Math.PI * 2;
      for (let i = 0; i <= 1440; i++) {
        const t = (i / 1440) * Math.PI * 2;
        const rr = R + a * Math.sin(n * t + ph) * Math.cos((n / lobes) * 0.5 * t * 0 + ph * 0.5);
        d += `${i ? "L" : "M"}${(rr * Math.cos(t)).toFixed(1)},${(rr * Math.sin(t)).toFixed(1)}`;
      }
      paths.push(d);
    }
  }
  return paths;
}

export const Rosette: React.FC<{ r: number; x: number; y: number; color?: string; opacity?: number; rot?: number; k?: number; lobes?: number; draw?: number }> =
  ({ r, x, y, color = P.ink, opacity = 0.22, rot = 0, k = 48, lobes = 14, draw = 1 }) => {
  const paths = rosette(r, k, lobes);
  return (
    <svg width={r * 2.4} height={r * 2.4} viewBox={`${-r * 1.2} ${-r * 1.2} ${r * 2.4} ${r * 2.4}`}
      style={{ position: "absolute", left: x - r * 1.2, top: y - r * 1.2, transform: `rotate(${rot}deg)`, opacity, overflow: "visible" }}>
      {paths.map((d, i) => <path key={i} d={d} fill="none" stroke={color} strokeWidth={0.6} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - draw} />)}
    </svg>
  );
};

const Pill: React.FC<{ children: React.ReactNode; tone?: "ok" | "ink" }> = ({ children, tone = "ok" }) => (
  <span style={{ display: "inline-flex", alignItems: "center", gap: 8, padding: "6px 12px", borderRadius: 999, fontFamily: SANS, fontSize: 15, fontWeight: 500,
    background: tone === "ok" ? "#E8F6EE" : P.ink, color: tone === "ok" ? "#1E7A4A" : "#fff" }}>{children}</span>
);
const comp: React.CSSProperties = { background: "#fff", borderRadius: 16, border: `1px solid ${P.line}`, boxShadow: "0 1px 2px rgba(17,16,20,.04), 0 12px 32px -16px rgba(17,16,20,.18)" };

// A · the running sentence + one real UI piece
const ShotA: React.FC = () => (
  <AbsoluteFill style={{ background: P.paper }}>
    <Rosette r={520} x={1760} y={160} rot={8} opacity={0.16} />
    <Rosette r={300} x={120} y={980} rot={-14} opacity={0.12} lobes={11} k={40} />
    <div style={{ position: "absolute", left: 0, right: 0, top: 360, textAlign: "center", fontFamily: SANS, fontWeight: 500, fontSize: 76, letterSpacing: "-0.035em", color: P.ink }}>
      <span style={{ color: P.grey }}>Your money… </span>earns in <span style={{ color: P.iris }}>US Treasuries.</span>
    </div>
    <div style={{ position: "absolute", left: 960 - 300, top: 520, width: 600, ...comp, padding: "18px 22px", display: "flex", alignItems: "center", gap: 16 }}>
      <Img src={staticFile("logos/ustry.png")} style={{ width: 44, height: 44, borderRadius: 99 }} />
      <div style={{ flex: 1 }}>
        <div style={{ fontFamily: SANS, fontSize: 20, fontWeight: 500, color: P.ink }}>US Treasuries (USTRY)</div>
        <div style={{ fontFamily: SANS, fontSize: 14, color: "#77737F", marginTop: 3 }}>Etherfuse · priced from the bond's own value</div>
      </div>
      <div style={{ textAlign: "right" }}>
        <div style={{ fontFamily: SANS, fontSize: 30, fontWeight: 400, letterSpacing: "-0.03em", color: P.ink }}>25.0%</div>
        <Pill>✓ Within its rules</Pill>
      </div>
    </div>
    {/* cursor */}
    <svg width={26} height={30} viewBox="0 0 30 34" style={{ position: "absolute", left: 1186, top: 600, filter: "drop-shadow(0 3px 4px rgba(0,0,0,.2))" }}>
      <path d="M3 2 L3 27 L9.5 21 L14 31 L18.5 29 L14 19.5 L23 19.5 Z" fill={P.ink} stroke="#fff" strokeWidth={2} strokeLinejoin="round" />
    </svg>
  </AbsoluteFill>
);

// B · Stella at work: the input, her working state, rules arriving with ticks
const ShotB: React.FC = () => (
  <AbsoluteFill style={{ background: P.paper }}>
    <Rosette r={700} x={960} y={1400} rot={0} opacity={0.1} k={56} lobes={18} />
    <div style={{ position: "absolute", left: 960 - 430, top: 250, width: 860, ...comp, borderRadius: 999, padding: "20px 24px 20px 32px", display: "flex", alignItems: "center", gap: 14 }}>
      <span style={{ fontFamily: SANS, fontSize: 26, color: P.ink, flex: 1 }}>Keep a quarter ready. Let the rest earn.<span style={{ display: "inline-block", width: 2.5, height: 28, background: P.iris, marginLeft: 3, transform: "translateY(5px)" }} /></span>
      <span style={{ width: 46, height: 46, borderRadius: 99, background: P.ink, color: "#fff", display: "grid", placeItems: "center", fontSize: 22 }}>↑</span>
    </div>
    <div style={{ position: "absolute", left: 960 - 430, top: 380, display: "flex", alignItems: "center", gap: 14, fontFamily: SANS, fontSize: 24, color: P.ink }}>
      <Dots /> Stella is checking the registry
      <span style={{ fontFamily: MONO, fontSize: 14, letterSpacing: "0.06em", color: "#8E8A96", marginLeft: 6 }}>3 OF 9 ASSETS FIT</span>
    </div>
    <div style={{ position: "absolute", left: 960 - 430, top: 450, width: 860, display: "flex", flexWrap: "wrap", gap: 12 }}>
      {[["≥ 25% ready any day", 1], ["≤ 25% per asset", 1], ["≤ 30% per company", 1], ["Rebalance at 2 points", 0.55], ["Fair prices, ≤ 0.5%", 0.2]].map(([t, o]) => (
        <span key={t as string} style={{ ...comp, borderRadius: 999, padding: "12px 18px", fontFamily: SANS, fontSize: 20, color: P.ink, opacity: o as number, display: "inline-flex", gap: 10, alignItems: "center" }}>
          <span style={{ color: "#1E7A4A" }}>✓</span>{t}
        </span>
      ))}
    </div>
    <div style={{ position: "absolute", left: 0, right: 0, top: 760, textAlign: "center", fontFamily: SANS, fontWeight: 500, fontSize: 64, letterSpacing: "-0.035em", color: P.ink }}>
      Your words become <span style={{ color: P.iris }}>rules.</span>
    </div>
  </AbsoluteFill>
);
const Dots: React.FC = () => (
  <svg width={26} height={26} viewBox="-13 -13 26 26">{Array.from({ length: 8 }, (_, i) => { const a = (i / 8) * Math.PI * 2; return <circle key={i} cx={Math.cos(a) * 9} cy={Math.sin(a) * 9} r={2.4} fill={P.ink} opacity={0.25 + (i / 8) * 0.75} />; })}</svg>
);

// C · end card
const ShotC: React.FC = () => (
  <AbsoluteFill style={{ background: P.paper }}>
    <Rosette r={430} x={960} y={540} opacity={0.12} k={60} lobes={16} />
    <div style={{ position: "absolute", left: "50%", top: "50%", transform: "translate(-50%, -60%)", textAlign: "center" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 22, justifyContent: "center" }}>
        <Mark size={84} color={P.ink} />
        <span style={{ fontFamily: SANS, fontWeight: 600, fontSize: 104, letterSpacing: "-0.05em", color: P.ink }}>Constella</span>
      </div>
      <div style={{ fontFamily: SANS, fontSize: 30, color: "#55525C", marginTop: 14 }}>Your money. Your rules.</div>
      <div style={{ marginTop: 34 }}><span style={{ display: "inline-block", padding: "16px 28px", borderRadius: 999, background: P.ink, color: "#fff", fontFamily: SANS, fontSize: 22, fontWeight: 500 }}>Try it on Stellar testnet →</span></div>
    </div>
  </AbsoluteFill>
);

export const Frames: React.FC<{ shot: "A" | "B" | "C" }> = ({ shot }) => {
  const [h] = useState(() => delayRender("fonts"));
  const [ok, setOk] = useState(false);
  useEffect(() => { fontsReady().then(() => { setOk(true); continueRender(h); }); }, [h]);
  if (!ok) return null;
  return shot === "A" ? <ShotA /> : shot === "B" ? <ShotB /> : <ShotC />;
};

// The Constella mark
export const Mark: React.FC<{ size: number; color?: string }> = ({ size, color = P.ink }) => (
  <svg width={size} height={size} viewBox="0 0 94 94" fill={color}>
    <path d="M11.75 11.75H57.2812V20.5625H66.0938V27.9062H27.9062V52.875H19.0938V61.6875H11.75V11.75Z" />
    <path d="M61.6875 11.75H82.25V57.2812H73.4375V66.0938H66.0938V32.3125H70.5V16.1562H61.6875V11.75Z" />
    <path d="M82.25 61.6875V82.25H11.75V66.0938H23.5V57.2812H27.9062V66.0938H61.6875V70.5H77.8438V61.6875H82.25Z" />
  </svg>
);

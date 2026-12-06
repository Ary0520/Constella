// v3: paper + ink launch film. Type carries the story; real UI in pieces; banknote engraving as the signature device.
import { useEffect, useState } from "react";
import { AbsoluteFill, Easing, Img, OffthreadVideo, Sequence, continueRender, delayRender, interpolate, staticFile, useCurrentFrame } from "remotion";
import TRACK from "./deskTrack.json";
import { MONO, SANS, fontsReady } from "../fonts";
import { Mark } from "../v2/ui";
import { P, Rosette } from "./Frames";

export const HAS_DESK = true; // owner's Flow plate: public/plates/desk.mp4, screen tracked by scripts/track_screen.py
const DESK_END = 165; // the screen fills the frame and becomes the paper here
const DESK_RATE = 2; // the plate plays at 2x: a brisk push
const deskRect = (f: number) => { const i = Math.min(TRACK.frames.length - 1, Math.floor((f / 60) * DESK_RATE * TRACK.fps)); return TRACK.frames[i]; };

const ex = Easing.bezier(0.16, 1, 0.3, 1); // expo-ish ease-out: refined, no bounce
const io = Easing.bezier(0.65, 0, 0.35, 1);
const r = (f: number, a: number, b: number, e = ex) => interpolate(f, [a, b], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: e });
const clamp = (x: number) => Math.min(1, Math.max(0, x));

// Focus pull: blur → sharp, tiny scale settle. Exit: blur out, faster.
const focus = (f: number, at: number, out = 1e9, dur = 22) => {
  const i = r(f, at, at + dur), o = r(f, out, out + 12, io);
  return { opacity: i * (1 - o), filter: `blur(${(1 - i) * 14 + o * 12}px)`, transform: `scale(${1.03 - 0.03 * i}) translateY(${(1 - i) * 10}px)` };
};

const comp: React.CSSProperties = { background: "#fff", borderRadius: 18, border: "1px solid rgba(17,16,20,.08)", boxShadow: "0 1px 2px rgba(17,16,20,.04), 0 16px 40px -18px rgba(17,16,20,.22)" };
const sans = (size: number, w = 500): React.CSSProperties => ({ fontFamily: SANS, fontWeight: w, fontSize: size, letterSpacing: "-0.035em", color: P.ink });
// Position (outer, centred on x/y) and animation (inner) live on separate elements so neither overrides the other.
const At: React.FC<{ x: number; y: number; children: React.ReactNode; style?: React.CSSProperties }> = ({ x, y, children, style }) => (
  <div style={{ position: "absolute", left: 960 + x, top: 540 + y, transform: "translate(-50%, -50%)" }}>
    <div style={style}>{children}</div>
  </div>
);

// Word-by-word line with an accent word, each word focus-pulls in
const Line: React.FC<{ f: number; at: number; out?: number; words: [string, ("ink" | "grey" | "accent")?][]; size?: number; step?: number }> = ({ f, at, out, words, size = 76, step = 4 }) => (
  <span style={{ ...sans(size), whiteSpace: "nowrap" }}>
    {words.map(([w, tone = "ink"], i) => {
      const s = focus(f, at + i * step, out);
      return <span key={i} style={{ display: "inline-block", marginRight: "0.24em", color: tone === "grey" ? P.grey : tone === "accent" ? P.iris : P.ink, ...s }}>{w}</span>;
    })}
  </span>
);

const Cursor: React.FC<{ x: number; y: number; press?: number }> = ({ x, y, press = 1 }) => (
  <svg width={28} height={32} viewBox="0 0 30 34" style={{ position: "absolute", left: x, top: y, transform: `scale(${press})`, transformOrigin: "0 0", filter: "drop-shadow(0 3px 4px rgba(0,0,0,.22))", zIndex: 9 }}>
    <path d="M3 2 L3 27 L9.5 21 L14 31 L18.5 29 L14 19.5 L23 19.5 Z" fill={P.ink} stroke="#fff" strokeWidth={2} strokeLinejoin="round" />
  </svg>
);
const pressAt = (f: number, at: number) => interpolate(f - at, [0, 4, 10], [1, 0.94, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
// arc travel between two points
const arc = (f: number, a: number, b: number, from: [number, number], to: [number, number]) => {
  const e = r(f, a, b, io);
  const mx = (from[0] + to[0]) / 2 - (to[1] - from[1]) * 0.15, my = (from[1] + to[1]) / 2 + (to[0] - from[0]) * 0.15;
  return [(1 - e) ** 2 * from[0] + 2 * (1 - e) * e * mx + e * e * to[0], (1 - e) ** 2 * from[1] + 2 * (1 - e) * e * my + e * e * to[1]] as [number, number];
};

const Dots: React.FC<{ f: number }> = ({ f }) => (
  <svg width={28} height={28} viewBox="-14 -14 28 28">{Array.from({ length: 8 }, (_, i) => { const a = (i / 8) * Math.PI * 2 + f * 0.12; return <circle key={i} cx={Math.cos(a) * 9.5} cy={Math.sin(a) * 9.5} r={2.5} fill={P.ink} opacity={0.2 + (i / 8) * 0.8} />; })}</svg>
);
const Tick: React.FC<{ on: number }> = ({ on }) => (
  <span style={{ display: "inline-grid", placeItems: "center", width: 22, height: 22, borderRadius: 99, background: `rgba(30,122,74,${0.12 * on})`, color: "#1E7A4A", fontSize: 14, transform: `scale(${0.6 + 0.4 * on})`, opacity: on }}>✓</span>
);
const Pill: React.FC<{ children: React.ReactNode; style?: React.CSSProperties }> = ({ children, style }) => (
  <span style={{ display: "inline-flex", alignItems: "center", gap: 8, padding: "6px 12px", borderRadius: 999, fontFamily: SANS, fontSize: 15, fontWeight: 500, background: "#E8F6EE", color: "#1E7A4A", ...style }}>{children}</span>
);

// ---------------- the Stella input (shared by the desk screen and shot 2) ----------------
const PROMPT = "Keep a quarter ready. Let the rest earn.";
function typed(f: number, start: number) {
  let t = start, n = 0;
  for (let i = 0; i < PROMPT.length; i++) {
    if (f < t) break;
    n = i + 1;
    const j = Math.abs((Math.sin(i * 12.9898) * 43758.5453) % 1);
    t += 2.4 + j * 1.8 + (PROMPT[i] === "." ? 9 : 0) + (PROMPT[i] === " " ? 0.8 : 0);
  }
  return PROMPT.slice(0, n);
}
const Input: React.FC<{ f: number; text: string; caret: boolean; sendAt?: number }> = ({ f, text, caret, sendAt = 1e9 }) => (
  <div style={{ width: 980, ...comp, borderRadius: 999, padding: "24px 26px 24px 38px", display: "flex", alignItems: "center", gap: 14 }}>
    <span style={{ ...sans(30, 400), letterSpacing: "-0.02em", flex: 1, color: text ? P.ink : "#A8A4AE" }}>
      {text || "Tell Stella what your money is for…"}
      {caret && <span style={{ display: "inline-block", width: 3, height: 32, background: P.iris, marginLeft: 3, transform: "translateY(6px)", opacity: Math.floor(f / 16) % 2 ? 1 : 0.15 }} />}
    </span>
    <span style={{ width: 54, height: 54, borderRadius: 99, background: P.ink, color: "#fff", display: "grid", placeItems: "center", fontSize: 24, transform: `scale(${pressAt(f, sendAt)})` }}>↑</span>
  </div>
);

// ---------------- shots ----------------
const Desk: React.FC<{ f: number }> = ({ f }) => {
  const [x, y, w, h] = deskRect(f);
  const cx = x + w / 2, cy = y + h / 2;
  const e = r(f, 92, DESK_END, Easing.bezier(0.55, 0, 0.25, 1));
  const S = 1.3 + e * ((1920 / w) * 1.05 - 1.3); // start slightly in (keeps the corner sparkle out of frame), end with the screen filling the width
  const dx = cx + (960 - cx) * e, dy = cy + (540 - cy) * e;
  const inner = 1920 / (w / h); // content stays at frame scale after the 5% overscan below // the screen's own canvas: 1920 wide at the screen's aspect
  return (
    <AbsoluteFill style={{ background: P.paper, overflow: "hidden" }}>
      <div style={{ position: "absolute", left: 0, top: 0, width: 1920, height: 1080, transformOrigin: "0 0", transform: `translate(${dx - cx * S}px, ${dy - cy * S}px) scale(${S})` }}>
        <OffthreadVideo src={staticFile("plates/desk.mp4")} playbackRate={DESK_RATE} muted style={{ width: 1920, height: 1080 }} />
        <div style={{ position: "absolute", left: x, top: y, width: w, height: h, background: P.paper, overflow: "hidden", borderRadius: 3 }}>
          <div style={{ position: "absolute", left: 0, top: 0, width: 1920, height: inner, transformOrigin: "0 0", transform: `scale(${w / 1920 / (1 + 0.05 * e)})` }}>
            <div style={{ position: "absolute", left: 960, top: inner / 2, transform: "translate(-50%, -50%)" }}><Input f={f} text="" caret /></div>
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};

const Ask: React.FC<{ f: number }> = ({ f }) => {
  const typeAt = 182, sendAt = 390; // on the beat (120 bpm = 30 frames)
  const t = typed(f, typeAt);
  const [cx, cy] = f < 340 ? arc(f, 160, 200, [1500, 900], [1290, 620]) : arc(f, 350, sendAt, [1290, 620], [1438, 548]);
  const lift = r(f, 392, 432, io);
  return (
    <>
      <At x={0} y={-lift * 300} style={{ transform: `scale(${1 - lift * 0.18})`, opacity: 1 - r(f, 400, 430, io) }}>
        <Input f={f} text={t} caret={f < sendAt} sendAt={sendAt} />
      </At>
      {f < 420 && <Cursor x={cx} y={cy} press={pressAt(f, sendAt)} />}
    </>
  );
};

const RULES = ["≥ 25% ready any day", "≤ 25% per asset", "≤ 30% per company", "Rebalance at 2 points", "Fair prices, within 0.5%"];
const RULE_AT = [465, 480, 495, 510, 525]; // eighth notes
const Works: React.FC<{ f: number }> = ({ f }) => {
  const reading = f < 452;
  return (
    <>
      <At x={-300} y={-150} style={{ ...focus(f, 418, 630), display: "flex", alignItems: "center", gap: 14, ...sans(28, 400), letterSpacing: "-0.01em" }}>
        <Dots f={f} />{reading ? "Reading your words" : "Checking the registry"}
        {!reading && <span style={{ fontFamily: MONO, fontSize: 15, letterSpacing: "0.07em", color: "#8E8A96", marginLeft: 6 }}>3 OF 9 ASSETS FIT</span>}
      </At>
      <At x={0} y={-50} style={{ width: 980, display: "flex", flexWrap: "wrap", gap: 12 }}>
        {RULES.map((t, i) => {
          const s = focus(f, RULE_AT[i] - 8, 630, 18);
          return (
            <span key={t} style={{ ...comp, borderRadius: 999, padding: "13px 20px", display: "inline-flex", gap: 10, alignItems: "center", ...sans(22, 400), letterSpacing: "-0.01em", ...s }}>
              <Tick on={r(f, RULE_AT[i], RULE_AT[i] + 10)} />{t}
            </span>
          );
        })}
      </At>
      <At x={0} y={190}><Line f={f} at={560} out={628} words={[["Your"], ["words"], ["become"], ["rules.", "accent"]]} size={84} /></At>
    </>
  );
};

const Wipe: React.FC<{ f: number }> = ({ f }) => {
  if (f < 618 || f > 712) return null;
  const draw = r(f, 618, 662, io), clear = r(f, 666, 706, io);
  return (
    <AbsoluteFill style={{ opacity: 1 - clear }}>
      <AbsoluteFill style={{ background: P.paper, opacity: r(f, 640, 664) * (1 - clear) }} />
      <Rosette r={1150} x={960} y={540} opacity={0.5} draw={draw} k={36} lobes={12} rot={(f - 618) * 0.08} />
    </AbsoluteFill>
  );
};

type W = [string, ("ink" | "grey" | "accent")?][];
const SLEEVES: { end: W; at: number; logo: string; name: string; sub: string; pct: string; pill: string }[] = [
  { end: [["stays"], ["a"], ["quarter"], ["ready.", "accent"]], at: 720, logo: "logos/usdc.svg", name: "US dollar cash (USDC)", sub: "Ready any day", pct: "60.0%", pill: "Instant" },
  { end: [["earns"], ["in"], ["US", "accent"], ["Treasuries.", "accent"]], at: 840, logo: "logos/ustry.png", name: "US Treasuries (USTRY)", sub: "Etherfuse · priced from the bond's own value", pct: "25.0%", pill: "✓ Within its rules" },
  { end: [["lends"], ["a"], ["little"], ["on"], ["Blend.", "accent"]], at: 960, logo: "logos/blend.svg", name: "USDC lending on Blend", sub: "Lent out, back within a day", pct: "15.0%", pill: "✓ Within its rules" },
];
const Running: React.FC<{ f: number }> = ({ f }) => {
  if (f < 690 || f > 1100) return null;
  return (
    <>
      <div style={{ position: "absolute", right: 960 + 160, top: 540 - 80, transform: "translateY(-50%)" }}>
        <div style={{ ...focus(f, 692, 1076) }}><span style={{ ...sans(76), color: P.grey, whiteSpace: "nowrap" }}>Your money…</span></div>
      </div>
      {SLEEVES.map((s, i) => {
        const out = (SLEEVES[i + 1]?.at ?? 1088) - 14;
        if (f < s.at - 2 || f > out + 14) return null;
        return (
          <div key={i}>
            <div style={{ position: "absolute", left: 960 - 140, top: 540 - 80, transform: "translateY(-50%)" }}><Line f={f} at={s.at} out={out} words={s.end} step={4} /></div>
            <At x={0} y={90} style={{ ...focus(f, s.at + 16, out), width: 720, ...comp, padding: "20px 24px", display: "flex", alignItems: "center", gap: 18 }}>
              <Img src={staticFile(s.logo)} style={{ width: 50, height: 50, borderRadius: 99 }} />
              <div style={{ flex: 1 }}>
                <div style={{ ...sans(22, 500), letterSpacing: "-0.015em" }}>{s.name}</div>
                <div style={{ fontFamily: SANS, fontSize: 15, color: "#77737F", marginTop: 4 }}>{s.sub}</div>
              </div>
              <div style={{ textAlign: "right" }}>
                <div style={{ ...sans(34, 400), fontVariantNumeric: "tabular-nums" }}>{s.pct}</div>
                <span style={{ opacity: r(f, s.at + 36, s.at + 46) }}><Pill style={i === 0 ? { background: "#EEEBFC", color: P.iris } : undefined}>{s.pill}</Pill></span>
              </div>
            </At>
          </div>
        );
      })}
    </>
  );
};

const Signed: React.FC<{ f: number }> = ({ f }) => {
  if (f < 1080 || f > 1245) return null;
  const ok = f >= 1140;
  const seal = r(f, 1138, 1190, io);
  return (
    <>
      <Rosette r={330} x={960} y={500} opacity={0.35 * seal * (1 - r(f, 1222, 1236, io))} draw={seal} k={40} lobes={13} rot={(f - 1138) * 0.05} />
      <At x={0} y={-40} style={{ ...focus(f, 1092, 1226), ...comp, padding: "22px 30px", display: "flex", alignItems: "center", gap: 18, minWidth: 520 }}>
        {ok ? <span style={{ width: 52, height: 52, borderRadius: 99, background: "#1E7A4A", color: "#fff", display: "grid", placeItems: "center", fontSize: 26, transform: `scale(${0.7 + 0.3 * r(f, 1140, 1156)})` }}>✓</span>
          : <svg width={52} height={52} viewBox="0 0 24 24" fill="none" stroke={P.iris} strokeWidth={1.4} strokeLinecap="round"><path d="M12 11c0 3.5-1 6.5-2.6 9M8.3 7.7A5 5 0 0 1 17 11c0 1.6-.1 3.1-.4 4.5M7 11a5 5 0 0 1 .3-1.7M5 15.5c.6-1.4 1-2.9 1-4.5a6 6 0 0 1 1.6-4.1M19 15c.4-1.3.5-2.6.5-4a7.5 7.5 0 0 0-12-6M12 11c0 2.3-.4 4.4-1.2 6.4M14.6 13c-.2 2.6-.8 5-1.8 7" /></svg>}
        <div>
          <div style={{ ...sans(26, 500), letterSpacing: "-0.015em" }}>{ok ? "Signed. Your rules are engraved." : "Confirm with your passkey"}</div>
          <div style={{ fontFamily: SANS, fontSize: 16, color: "#77737F", marginTop: 4 }}>{ok ? "Sealed on Stellar" : "Face ID, Touch ID or Windows Hello · no seed phrase"}</div>
        </div>
      </At>
      <At x={0} y={190}><Line f={f} at={1156} out={1228} words={[["Signed"], ["once."], ["Enforced", "accent"], ["by", "accent"], ["code.", "accent"]]} size={72} /></At>
    </>
  );
};

// Proof: a grid of checks every 5 minutes, one drift, one rebalance
const COLS = 36, ROWS = 6;
const Proof: React.FC<{ f: number }> = ({ f }) => {
  if (f < 1228 || f > 1510) return null;
  const fill = interpolate(f, [1262, 1420], [0, COLS * ROWS], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const drift = COLS * 3 + 22; // the cell where USTRY drifts to 27.4%
  const fixedAt = 1380;
  return (
    <>
      <At x={0} y={-250}><Line f={f} at={1236} out={1490} words={[["Checked"], ["every"], ["5", "accent"], ["minutes.", "accent"]]} size={72} /></At>
      <At x={0} y={10} style={{ ...focus(f, 1250, 1490), display: "grid", gridTemplateColumns: `repeat(${COLS}, 22px)`, gap: 7 }}>
        {Array.from({ length: COLS * ROWS }, (_, i) => {
          const idx = (i % COLS) * ROWS + Math.floor(i / COLS); // fill column by column, like time
          const on = clamp(fill - idx);
          const isDrift = idx === drift;
          const amber = isDrift && f < fixedAt + 6;
          return <span key={i} style={{ width: 22, height: 22, borderRadius: 6, background: on ? (amber ? "#F2B441" : "#1E7A4A") : "rgba(17,16,20,.06)", opacity: on ? 0.35 + 0.65 * on : 1, transform: isDrift && on ? `scale(${1 + 0.25 * Math.sin(clamp((f - fixedAt) / 14) * Math.PI)})` : undefined }} />;
        })}
      </At>
      <At x={0} y={230} style={{ ...focus(f, 1362, 1490), ...comp, padding: "16px 24px", display: "flex", alignItems: "center", gap: 14 }}>
        <span style={{ width: 12, height: 12, borderRadius: 9, background: "#1E7A4A" }} />
        <span style={{ ...sans(22, 500), letterSpacing: "-0.01em" }}>Rebalanced · back inside your rules</span>
        <span style={{ fontFamily: MONO, fontSize: 15, letterSpacing: "0.06em", color: "#8E8A96" }}>USTRY 27.4% → 25.0%</span>
      </At>
    </>
  );
};

const Return: React.FC<{ f: number }> = ({ f }) => {
  if (f < 1496 || f > 1640) return null;
  return <At x={0} y={0}><Line f={f} at={1500} out={1624} words={[["Your", "grey"], ["money…", "grey"], ["keeps"], ["to"], ["your", "accent"], ["rules.", "accent"]]} size={88} step={6} /></At>;
};

const End: React.FC<{ f: number }> = ({ f }) => {
  if (f < 1610) return null;
  const draw = r(f, 1612, 1700, io);
  return (
    <>
      <Rosette r={430} x={960} y={540} opacity={0.14} draw={draw} k={60} lobes={16} rot={(f - 1612) * 0.03} />
      <At x={0} y={-60} style={{ ...focus(f, 1640), display: "flex", alignItems: "center", gap: 22 }}>
        <Mark size={84} color={P.ink} /><span style={{ ...sans(104, 600), letterSpacing: "-0.05em" }}>Constella</span>
      </At>
      <At x={0} y={30} style={{ ...focus(f, 1652) }}><span style={{ fontFamily: SANS, fontSize: 30, color: "#55525C" }}>Your money. Your rules.</span></At>
      <At x={0} y={118} style={{ ...focus(f, 1664) }}><span style={{ display: "inline-block", padding: "16px 28px", borderRadius: 999, background: P.ink, color: "#fff", fontFamily: SANS, fontSize: 22, fontWeight: 500 }}>Try it on Stellar testnet →</span></At>
      <At x={0} y={470} style={{ ...focus(f, 1680) }}><span style={{ fontFamily: MONO, fontSize: 14, letterSpacing: "0.08em", textTransform: "uppercase", color: "#8E8A96" }}>constella-app-rho.vercel.app · testnet · not audited yet · not financial advice</span></At>
    </>
  );
};

export const FilmV3: React.FC = () => {
  const [h] = useState(() => delayRender("fonts"));
  const [ok, setOk] = useState(false);
  useEffect(() => { fontsReady().then(() => { setOk(true); continueRender(h); }); }, [h]);
  const f = useCurrentFrame();
  if (!ok) return null;
  const push = 1 + f * 0.000025; // nothing is ever fully still
  return (
    <AbsoluteFill style={{ background: P.paper }}>
      {HAS_DESK && f < DESK_END ? <Desk f={f} /> : (
        <AbsoluteFill style={{ transform: `scale(${push})` }}>
          {f < 440 && <Ask f={f} />}
          {f >= 410 && f < 650 && <Works f={f} />}
          <Running f={f} />
          <Signed f={f} />
          <Proof f={f} />
          <Return f={f} />
          <End f={f} />
        </AbsoluteFill>
      )}
      <Wipe f={f} />
      <AbsoluteFill style={{ pointerEvents: "none", mixBlendMode: "multiply", opacity: 0.05 }}>
        <svg width="100%" height="100%"><filter id="gr"><feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves={2} seed={f % 61} /><feColorMatrix type="saturate" values="0" /></filter><rect width="100%" height="100%" filter="url(#gr)" /></svg>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

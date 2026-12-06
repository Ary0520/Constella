// Scenes 1–2: one sentence typed by a person, Stella listening, phrases lifting into rule chips that form a ring.
import { interpolate, useCurrentFrame } from "remotion";
import { SANS, MONO } from "../fonts";
import { C, COPY, STRIKE_F, clamp, drift, easeIn, easeIO, easeOut, pop, ramp } from "../theme";

// Human typing rhythm: deterministic jitter, longer pauses after punctuation, a beat between the lines.
function schedule() {
  const out: number[] = [];
  let t = 26;
  const rnd = (i: number) => (Math.sin(i * 12.9898) * 43758.5453) % 1;
  const all = COPY.line1 + "|" + COPY.line2;
  [...all].forEach((ch, i) => {
    if (ch === "|") { t += 26; out.push(t); return; }
    out.push(t);
    t += 2.6 + Math.abs(rnd(i)) * 2.2 + (ch === " " ? 1.2 : 0) + (ch === "." ? 10 : 0);
  });
  return out;
}
const T = schedule();
const L1 = COPY.line1.length;
export const TYPE_END = T[T.length - 1];

const caretOn = (f: number) => (f < TYPE_END + 8 || Math.floor(f / 30) % 2 === 0) && f < 300;
const lastTyped = (f: number) => T.reduce((n, t, i) => (t <= f ? i : n), -1);
const CaretMark: React.FC<{ f: number }> = ({ f }) => (
  <span style={{ position: "relative", display: "inline-block", width: 0 }}>
    <span style={{ position: "absolute", left: 4, bottom: "-0.16em", width: 4, height: "0.95em", background: C.iris, borderRadius: 2, opacity: caretOn(f) ? 1 : 0 }} />
  </span>
);
const Line: React.FC<{ text: string; offset: number; f: number; hi?: [number, number, number][] }> = ({ text, offset, f, hi = [] }) => (
  <span>
    {[...text].map((ch, i) => {
      const v = clamp((f - T[offset + i]) / 4);
      const lit = hi.find(([x, y]) => i >= x && i < y);
      const litV = lit ? ramp(f, lit[2], lit[2] + 18, easeOut) : 0;
      return (
        <span key={i} style={{ display: "inline-block", whiteSpace: "pre" }}>
          <span style={{
            opacity: v, display: "inline-block", whiteSpace: "pre",
            transform: `translateY(${(1 - easeOut(v)) * 10}px)`,
            color: litV > 0 ? `color-mix(in oklab, ${C.ink}, ${C.iris} ${litV * 100}%)` : C.ink,
          }}>{ch}</span>
          {lastTyped(f) === offset + i && <CaretMark f={f} />}
        </span>
      );
    })}
  </span>
);

// The one deliberate style break: a hand-drawn circle, animated "on twelves".
const HandCircle: React.FC<{ f: number; start: number }> = ({ f, start }) => {
  const step = Math.floor(Math.max(0, f - start) / 5); // 12 fps
  const prog = clamp(step / 6);
  const j = (n: number) => Math.sin(step * 7.1 + n) * 3;
  const d = `M ${20 + j(1)} ${60 + j(2)} C ${10 + j(3)} ${10 + j(4)}, ${210 + j(5)} ${-6 + j(6)}, ${300 + j(7)} ${30 + j(8)} S ${280 + j(9)} ${112 + j(10)}, ${140 + j(11)} ${108 + j(12)} S ${4 + j(13)} ${70 + j(14)}, ${46 + j(15)} ${30 + j(16)}`;
  if (f < start) return null;
  return (
    <svg viewBox="-10 -16 330 140" preserveAspectRatio="none" style={{ position: "absolute", left: "-9%", top: "-14%", width: "118%", height: "128%", overflow: "visible", opacity: 1 - ramp(f, 400, 430) }}>
      <path d={d} fill="none" stroke={C.iris} strokeWidth={4} strokeLinecap="round" pathLength={1} strokeDasharray={1} strokeDashoffset={1 - prog} />
    </svg>
  );
};

const Stella: React.FC<{ f: number }> = ({ f }) => {
  const v = pop(f, 246, 18) * (1 - ramp(f, 520, 560, easeIn));
  if (v <= 0.001) return null;
  const breathe = 1 + Math.sin(f / 9) * 0.06;
  return (
    <div style={{ position: "absolute", left: "50%", top: "50%", transform: `translate(-50%, -50%) translate(0px, -420px) scale(${v})`, display: "flex", alignItems: "center", gap: 14 }}>
      <div style={{ width: 30, height: 30, borderRadius: 99, transform: `scale(${breathe})`,
        background: `radial-gradient(circle at 35% 30%, #fff 0%, ${C.lav2} 45%, ${C.iris} 100%)`,
        boxShadow: `0 0 ${24 + Math.sin(f / 9) * 8}px rgba(106,92,224,.55)` }} />
      <span style={{ fontFamily: MONO, fontSize: 18, letterSpacing: "0.08em", textTransform: "uppercase", color: C.mute }}>Stella is listening</span>
    </div>
  );
};

// Chip geometry: where each rule lives in each phase (px from canvas centre).
const CHIP_W = COPY.rules.map((r) => r.length * 15.5 + 96);
const GAP = 28;
const ROW_X = (() => { const total = CHIP_W.reduce((a, b) => a + b, 0) + GAP * (CHIP_W.length - 1); let x = -total / 2;
  return CHIP_W.map((w) => { const c = x + w / 2; x += w + GAP; return c; }); })();
const N = COPY.rules.length;
function chipPose(i: number, f: number) {
  const born = 318 + i * 7;
  const vIn = pop(f, born, 13);
  const row = { x: ROW_X[i], y: 120 };
  const ringP = ramp(f, 440 + i * 4, 510 + i * 4, easeIO);
  const spin = Math.max(0, f - 440) * 0.004;
  const a = -Math.PI / 2 + (i / N) * Math.PI * 2 + spin * ringP;
  const ring = { x: Math.cos(a) * 330, y: Math.sin(a) * 330 };
  const x = row.x + (ring.x - row.x) * ringP;
  const y = row.y + (ring.y - row.y) * ringP + (1 - vIn) * -120;
  return { x, y, v: vIn };
}

export const Words: React.FC = () => {
  const f = useCurrentFrame();
  if (f > STRIKE_F + 4) return null;
  // the sentence lifts out of the way once Stella starts listening
  const lift = ramp(f, 252, 312, easeIO);
  const gone = ramp(f, 418, 456, easeIn);
  const sentenceY = -20 - lift * 230 + drift(f, 5, 3);
  const sentenceS = 1 - lift * 0.36;
  // ring descends onto the coin and flattens into its rim
  const descend = ramp(f, 585, STRIKE_F, Easing2);
  const ringScale = 1 - descend * 0.38;
  const tilt = descend * 58;
  const ringOp = 1 - ramp(f, STRIKE_F - 2, STRIKE_F + 2);
  const push = 1 + f * 0.00012; // micro push-in, never fully still
  return (
    <div style={{ position: "absolute", inset: 0, transform: `scale(${push})` }}>
      <Stella f={f} />
      <div style={{
        position: "absolute", left: "50%", top: "50%", width: 1600, textAlign: "center",
        transform: `translate(-50%, -50%) translateY(${sentenceY}px) scale(${sentenceS})`,
        fontFamily: SANS, fontWeight: 300, fontSize: 112, letterSpacing: "-0.035em", lineHeight: 1.08, color: C.ink,
        opacity: 1 - gone, filter: gone > 0 ? `blur(${gone * 10}px)` : undefined,
      }}>
        <div style={{ position: "relative", display: "inline-block" }}>
          {f < T[0] && <CaretMark f={f} />}
          <Line text={COPY.line1.slice(0, 5)} offset={0} f={f} />
          <span style={{ position: "relative", display: "inline-block" }}>
            <Line text={COPY.line1.slice(5, 14)} offset={5} f={f} hi={[[0, 9, 282]]} />
            <HandCircle f={f} start={276} />
          </span>
          <Line text={COPY.line1.slice(14)} offset={14} f={f} />
        </div>
        <br />
        <div style={{ display: "inline-block" }}>
          <Line text={COPY.line2} offset={L1 + 1} f={f} hi={[[4, 17, 300]]} />
        </div>
      </div>
      {/* rule chips → ring → onto the coin */}
      <div style={{ position: "absolute", left: "50%", top: "50%", transform: `translateY(${descend * 40}px) perspective(1400px) rotateX(${tilt}deg) scale(${ringScale})`, opacity: ringOp }}>
        {COPY.rules.map((r, i) => {
          const p = chipPose(i, f);
          if (p.v <= 0.001) return null;
          const lockPulse = interpolate(f - (500 + i * 3), [0, 6, 16], [1, 1.06, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          return (
            <div key={r} style={{
              position: "absolute", left: 0, top: 0, whiteSpace: "nowrap",
              transform: `translate(-50%, -50%) translate(${p.x}px, ${p.y}px) scale(${p.v * lockPulse})`,
              opacity: clamp(p.v * 1.4), filter: p.v < 0.6 ? `blur(${(0.6 - p.v) * 14}px)` : undefined,
              padding: "18px 30px", borderRadius: 999, fontFamily: SANS, fontWeight: 500, fontSize: 31, letterSpacing: "-0.01em",
              color: C.ink, background: "rgba(255,255,255,.62)", backdropFilter: "blur(14px)",
              border: "1px solid rgba(255,255,255,.9)",
              boxShadow: "0 1px 0 rgba(255,255,255,.9) inset, 0 18px 40px -12px rgba(70,56,160,.28), 0 2px 6px rgba(70,56,160,.08)",
            }}>
              <span style={{ display: "inline-block", width: 10, height: 10, borderRadius: 9, background: C.iris, marginRight: 16, transform: "translateY(-3px)" }} />
              {r}
            </div>
          );
        })}
      </div>
    </div>
  );
};

// slow-in, fast-out descent: the die gathers speed into the strike
function Easing2(t: number) { return t * t * t; }

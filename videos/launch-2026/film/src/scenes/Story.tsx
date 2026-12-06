// Scenes 3–6 overlays: passkey + strike line, inside the token, from anywhere, payoff + logo.
import { Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { MONO, SANS } from "../fonts";
import { C, COPY, STRIKE_F, clamp, drift, easeIn, easeIO, easeOut, pop, ramp } from "../theme";

const center = (x: number, y: number): React.CSSProperties => ({
  position: "absolute", left: "50%", top: "50%", transform: `translate(-50%, -50%) translate(${x}px, ${y}px)`,
});
const mono: React.CSSProperties = { fontFamily: MONO, fontSize: 18, letterSpacing: "0.08em", textTransform: "uppercase", color: C.mute };

// words rise in one by one; exit faster than entrance
const Kinetic: React.FC<{ text: string; f: number; at: number; out: number; size?: number; weight?: number; stagger?: number; color?: string }> = ({ text, f, at, out, size = 56, weight = 400, stagger = 5, color = C.ink }) => {
  const words = text.split(" ");
  const ex = ramp(f, out, out + 14, easeIn);
  return (
    <span style={{ fontFamily: SANS, fontWeight: weight, fontSize: size, letterSpacing: "-0.03em", color, whiteSpace: "nowrap" }}>
      {words.map((w, i) => {
        const v = pop(f, at + i * stagger, 16);
        return (
          <span key={i} style={{ display: "inline-block", marginRight: "0.26em", opacity: clamp(v * 1.3) * (1 - ex),
            transform: `translateY(${(1 - v) * 28 - ex * 14}px)`, filter: v < 0.7 ? `blur(${(0.7 - v) * 10}px)` : undefined }}>{w}</span>
        );
      })}
    </span>
  );
};

const Fingerprint: React.FC<{ glow: number }> = ({ glow }) => (
  <svg width={34} height={34} viewBox="0 0 24 24" fill="none" stroke={C.iris} strokeWidth={1.6} strokeLinecap="round" style={{ filter: `drop-shadow(0 0 ${glow * 10}px rgba(106,92,224,.8))` }}>
    <path d="M12 11c0 3.5-1 6.5-2.6 9M8.3 7.7A5 5 0 0 1 17 11c0 1.6-.1 3.1-.4 4.5M7 11a5 5 0 0 1 .3-1.7M5 15.5c.6-1.4 1-2.9 1-4.5a6 6 0 0 1 1.6-4.1M19 15c.4-1.3.5-2.6.5-4a7.5 7.5 0 0 0-12-6M12 11c0 2.3-.4 4.4-1.2 6.4M14.6 13c-.2 2.6-.8 5-1.8 7" />
  </svg>
);

const Strike: React.FC<{ f: number }> = ({ f }) => {
  if (f < 590 || f > 905) return null;
  const sign = pop(f, 596, 16) * (1 - ramp(f, STRIKE_F - 4, STRIKE_F + 6, easeIn));
  const press = interpolate(f, [654, 660, 668], [1, 0.95, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <>
      {sign > 0.001 && (
        <div style={{ ...center(0, 410), opacity: sign }}>
          <div style={{ display: "flex", alignItems: "center", gap: 16, padding: "14px 26px 14px 18px", borderRadius: 999,
            background: "rgba(255,255,255,.7)", backdropFilter: "blur(12px)", border: "1px solid #fff",
            boxShadow: "0 16px 36px -14px rgba(70,56,160,.35)", transform: `scale(${sign * press})` }}>
            <Fingerprint glow={ramp(f, 640, 662)} />
            <span style={{ fontFamily: SANS, fontSize: 26, fontWeight: 500, color: C.ink }}>Sign once with your passkey</span>
          </div>
        </div>
      )}
      <div style={center(0, 420)}><Kinetic text={COPY.strike} f={f} at={STRIKE_F + 58} out={878} size={60} weight={400} /></div>
    </>
  );
};

// count-up ~1 s, ease-out, never a one-frame jump
const Count: React.FC<{ f: number; at: number; to: number; suffix?: string; dec?: number }> = ({ f, at, to, suffix = "%", dec = 0 }) => {
  const v = to * ramp(f, at, at + 60, easeOut);
  return <span style={{ fontVariantNumeric: "tabular-nums" }}>{v.toFixed(dec)}{suffix}</span>;
};

const Inside: React.FC<{ f: number }> = ({ f }) => {
  if (f < 930 || f > 1275) return null;
  const ex = ramp(f, 1248, 1270, easeIn);
  // the Treasury sleeve drifts out of its band, the keeper eases it back
  const driftOut = ramp(f, 1105, 1140, easeIO) * (1 - ramp(f, 1170, 1215, easeOut));
  const keeper = ramp(f, 1165, 1180, easeOut) * (1 - ramp(f, 1235, 1250));
  return (
    <div style={{ ...center(330, 10), width: 760, opacity: 1 - ex, transform: `translate(-50%, -50%) translate(330px, ${10 - ex * 20}px)` }}>
      <div style={{ ...mono, marginBottom: 26, opacity: pop(f, 940) }}>Inside one token</div>
      {COPY.sleeves.map((s, i) => {
        const v = pop(f, 952 + i * 8, 15);
        const pct = i === 1 ? 25 + 2.4 * driftOut : i === 0 ? 60 - 2.4 * driftOut : 15;
        const shown = f < 1105 ? null : pct;
        return (
          <div key={s.name} style={{ display: "flex", alignItems: "center", gap: 26, padding: "22px 0", borderTop: "1px solid rgba(20,18,28,.09)",
            opacity: clamp(v * 1.3), transform: `translateX(${(1 - v) * 60}px)` }}>
            <Img src={staticFile(s.logo)} style={{ width: 64, height: 64, borderRadius: 99, boxShadow: "0 8px 20px -8px rgba(40,30,90,.35)", background: "#fff" }} />
            <div style={{ flex: 1 }}>
              <div style={{ fontFamily: SANS, fontWeight: 500, fontSize: 38, letterSpacing: "-0.02em", color: C.ink }}>{s.name}</div>
              <div style={{ ...mono, fontSize: 16, marginTop: 4 }}>{s.sub}</div>
            </div>
            <div style={{ fontFamily: SANS, fontWeight: 300, fontSize: 64, letterSpacing: "-0.04em", color: i === 1 && driftOut > 0.05 ? C.iris : C.ink }}>
              {shown === null ? <Count f={f} at={958 + i * 8} to={s.pct} /> : <span style={{ fontVariantNumeric: "tabular-nums" }}>{shown.toFixed(1).replace(/\.0$/, "")}%</span>}
            </div>
          </div>
        );
      })}
      <div style={{ display: "flex", gap: 34, marginTop: 22, ...mono, fontSize: 17, whiteSpace: "nowrap" }}>
        <span style={{ opacity: pop(f, 1040) }}><Dot />Price check · 2 of 2 sources agree</span>
        <span style={{ opacity: keeper, color: C.iris }}><Dot c={C.iris} />Keeper · back inside your rules</span>
      </div>
    </div>
  );
};
const Dot: React.FC<{ c?: string }> = ({ c = "#2BB673" }) => <span style={{ display: "inline-block", width: 9, height: 9, borderRadius: 9, background: c, marginRight: 10, transform: "translateY(-1px)" }} />;

// Scene 5: dollars travel Base → Circle → the coin as a light streak.
const Bridge: React.FC<{ f: number }> = ({ f }) => {
  if (f < 1290 || f > 1515) return null;
  const ex = ramp(f, 1494, 1512, easeIn);
  const A = { x: -720, y: 0 }, B = { x: -80, y: -60 }, Z = { x: 567, y: -14 };
  const t = ramp(f, 1348, 1420, easeIO);
  const qx = (u: number) => (1 - u) * (1 - u) * A.x + 2 * (1 - u) * u * B.x + u * u * Z.x;
  const qy = (u: number) => (1 - u) * (1 - u) * A.y + 2 * (1 - u) * u * (B.y - 160) + u * u * Z.y;
  const tail = Math.max(0, t - 0.28);
  const pts = Array.from({ length: 28 }, (_, i) => { const u = tail + (t - tail) * (i / 27); return `${qx(u) + 960},${qy(u) + 540}`; }).join(" ");
  const node = (x: number, y: number, label: string, sub: string, at: number, logo?: string) => {
    const v = pop(f, at, 14);
    return (
      <div style={{ ...center(x, y), opacity: clamp(v * 1.3) * (1 - ex), transform: `translate(-50%, -50%) translate(${x}px, ${y}px) scale(${v})`, textAlign: "center" }}>
        <div style={{ width: 92, height: 92, borderRadius: 99, margin: "0 auto", background: "rgba(255,255,255,.75)", border: "1px solid #fff",
          boxShadow: "0 18px 40px -14px rgba(70,56,160,.35)", display: "grid", placeItems: "center", fontFamily: SANS, fontWeight: 600, fontSize: 26, color: C.ink }}>
          {logo ? <Img src={staticFile(logo)} style={{ width: 54, height: 54 }} /> : <span style={{ width: 14, height: 14, borderRadius: 9, background: C.iris, boxShadow: "0 0 18px rgba(106,92,224,.8)" }} />}
        </div>
        <div style={{ fontFamily: SANS, fontWeight: 500, fontSize: 28, marginTop: 16, color: C.ink }}>{label}</div>
        <div style={{ ...mono, fontSize: 15, marginTop: 4 }}>{sub}</div>
      </div>
    );
  };
  return (
    <>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity: 1 - ex, overflow: "visible" }}>
        <defs>
          <linearGradient id="streak" x1="0" x2="1"><stop offset="0" stopColor={C.iris} stopOpacity="0" /><stop offset="1" stopColor={C.iris} stopOpacity="1" /></linearGradient>
          <filter id="glow"><feGaussianBlur stdDeviation="6" /></filter>
        </defs>
        <path d={`M ${A.x + 960} ${A.y + 540} Q ${B.x + 960} ${B.y - 160 + 540} ${Z.x + 960} ${Z.y + 540}`} stroke="rgba(20,18,28,.12)" strokeWidth={2} strokeDasharray="3 10" fill="none" opacity={ramp(f, 1320, 1350)} />
        {t > 0 && t < 1 && <polyline points={pts} fill="none" stroke="url(#streak)" strokeWidth={10} strokeLinecap="round" filter="url(#glow)" />}
        {t > 0 && t < 1 && <polyline points={pts} fill="none" stroke="#fff" strokeWidth={3} strokeLinecap="round" />}
        {t > 0 && t < 1 && <circle cx={qx(t) + 960} cy={qy(t) + 540} r={9} fill="#fff" style={{ filter: "drop-shadow(0 0 12px #6A5CE0)" }} />}
        {f >= 1420 && <circle cx={Z.x + 960} cy={Z.y + 540} r={150 + (f - 1420) * 6} fill="none" stroke={C.iris} strokeWidth={3} opacity={Math.max(0, 1 - (f - 1420) / 26)} />}
      </svg>
      {node(A.x, A.y, "Base", "USDC", 1300, "logos/usdc.svg")}
      {node(B.x, B.y - 120, "Circle", "moves it to Stellar", 1316)}
      <div style={{ ...center(0, 400), opacity: 1 - ex }}><Kinetic text={COPY.bridge} f={f} at={1426} out={1492} size={50} /></div>
    </>
  );
};

const MarkSvg: React.FC<{ size: number; color?: string }> = ({ size, color = C.ink }) => (
  <svg width={size} height={size} viewBox="0 0 94 94" fill={color}>
    <path d="M11.75 11.75H57.2812V20.5625H66.0938V27.9062H27.9062V52.875H19.0938V61.6875H11.75V11.75Z" />
    <path d="M61.6875 11.75H82.25V57.2812H73.4375V66.0938H66.0938V32.3125H70.5V16.1562H61.6875V11.75Z" />
    <path d="M82.25 61.6875V82.25H11.75V66.0938H23.5V57.2812H27.9062V66.0938H61.6875V70.5H77.8438V61.6875H82.25Z" />
  </svg>
);

const Payoff: React.FC<{ f: number }> = ({ f }) => {
  if (f < 1545) return null;
  const words = COPY.payoff;
  const ats = [1560, 1590, 1620]; // last word lands on the music hit
  const wordsOut = ramp(f, 1688, 1704, easeIn);
  const logo = pop(f, 1708, 15);
  return (
    <>
      <div style={{ ...center(0, 330), display: "flex", gap: 26, opacity: 1 - wordsOut, filter: wordsOut > 0 ? `blur(${wordsOut * 8}px)` : undefined }}>
        {words.map((w, i) => {
          const v = pop(f, ats[i], i === 2 ? 11 : 16);
          return <span key={w} style={{ whiteSpace: "nowrap", fontFamily: SANS, fontWeight: i === 2 ? 500 : 300, fontSize: 78, letterSpacing: "-0.04em",
            color: i === 2 ? C.iris : C.ink, opacity: clamp(v * 1.3), display: "inline-block", transform: `translateY(${(1 - v) * 30}px) scale(${i === 2 ? 0.9 + 0.1 * v : 1})` }}>{w}</span>;
        })}
      </div>
      {logo > 0.001 && (
        <div style={{ ...center(0, -10 + drift(f, 9, 2)), textAlign: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 26, transform: `scale(${0.92 + 0.08 * logo})`, opacity: clamp(logo * 1.2) }}>
            <MarkSvg size={96} />
            <span style={{ fontFamily: SANS, fontWeight: 500, fontSize: 104, letterSpacing: "-0.045em", color: C.ink }}>Constella</span>
          </div>
          <div style={{ marginTop: 34, opacity: pop(f, 1720) }}>
            <span style={{ fontFamily: SANS, fontWeight: 400, fontSize: 30, color: C.ink }}><span style={{ display: "inline-block", width: 10, height: 10, borderRadius: 9, background: "#2BB673", marginRight: 12, transform: "translateY(-3px)" }} />{COPY.cta}</span>
            <span style={{ ...mono, fontSize: 20, marginLeft: 22 }}>{COPY.url}</span>
          </div>
          <div style={{ ...mono, fontSize: 14, marginTop: 26, opacity: 0.8 * pop(f, 1728) }}>{COPY.fine}</div>
        </div>
      )}
    </>
  );
};

export const Story: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <>
      <Strike f={f} />
      <Inside f={f} />
      <Bridge f={f} />
      <Payoff f={f} />
    </>
  );
};

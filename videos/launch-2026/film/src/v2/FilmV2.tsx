// v2: UI-led launch film. Bright product beats (real UI, huge, cursor, zooms) cut against dark beats (hook, strike, end).
import { ThreeCanvas } from "@remotion/three";
import { useEffect, useState } from "react";
import { AbsoluteFill, Img, Sequence, continueRender, delayRender, interpolate, staticFile, useCurrentFrame } from "remotion";
import { Coin } from "../Coin";
import { MONO, SANS, fontsReady } from "../fonts";
import { Grain } from "../fx/Atmos";
import { C, COPY, clamp, drift, easeIn, easeIO, easeOut, pop, ramp } from "../theme";
import { AppChrome, BasketCard, Beads, Button, Cursor, Dot, INK, Mark, Orb, RuleCard, RULES, Toast, card, label, typed } from "./ui";

// Photo plates arrive from the owner (PLATES.md). Until then each has a code-built fallback.
export const HAS_PLATE = { desk: false, phone: false };
export const V2 = { strike: 1020, hit: 1620 };

const kf = (f: number, keys: [number, number][], ease = easeIO) =>
  interpolate(f, keys.map((k) => k[0]), keys.map((k) => k[1]), { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: ease });

// One camera per scene: scale around a focus point (px from the 1920x1080 centre)
const Camera: React.FC<{ s: number; x: number; y: number; children: React.ReactNode; rot?: string }> = ({ s, x, y, children, rot = "" }) => (
  <AbsoluteFill style={{ transform: `scale(${s}) translate(${-x}px, ${-y}px) ${rot}`, transformOrigin: "50% 50%" }}>{children}</AbsoluteFill>
);
const Center: React.FC<{ children: React.ReactNode; style?: React.CSSProperties }> = ({ children, style }) => (
  <div style={{ position: "absolute", left: "50%", top: "50%", transform: "translate(-50%, -50%)", ...style }}>{children}</div>
);

const DarkBg: React.FC<{ f: number; leak?: number }> = ({ f, leak = 0 }) => (
  <AbsoluteFill style={{ background: INK }}>
    <AbsoluteFill style={{ background: `radial-gradient(60% 50% at ${30 + drift(f, 1, 8)}% ${20 + drift(f, 2, 6)}%, rgba(106,92,224,.28), rgba(106,92,224,0) 70%),
      radial-gradient(50% 50% at 80% 90%, rgba(150,120,255,.14), rgba(0,0,0,0) 70%)` }} />
    {leak > 0 && <AbsoluteFill style={{ background: `linear-gradient(115deg, rgba(0,0,0,0) ${-40 + leak * 120}%, rgba(190,170,255,.55) ${-25 + leak * 120}%, rgba(0,0,0,0) ${-5 + leak * 120}%)`, mixBlendMode: "screen" }} />}
  </AbsoluteFill>
);
const LightBg: React.FC<{ f: number }> = ({ f }) => (
  <AbsoluteFill style={{ background: `radial-gradient(70% 60% at ${40 + drift(f, 3, 6)}% 30%, #FFFFFF 0%, #F1EDFD 45%, #DCD3F8 100%)` }} />
);

// Full-screen kinetic type: one word group per beat, key word glows iris
const Kinetic: React.FC<{ f: number; parts: { t: string; at: number; key?: boolean }[]; size?: number; dark?: boolean; out?: number }> = ({ f, parts, size = 150, dark = true, out = 9999 }) => {
  const ex = ramp(f, out, out + 10, easeIn);
  return (
    <Center style={{ whiteSpace: "nowrap", fontFamily: SANS, fontWeight: 500, fontSize: size, letterSpacing: "-0.05em", lineHeight: 1 }}>
      {parts.map((p, i) => {
        const v = pop(f, p.at, 13);
        return (
          <span key={i} style={{ display: "inline-block", marginRight: "0.22em", opacity: clamp(v * 1.5) * (1 - ex),
            transform: `translateY(${(1 - v) * 60 - ex * 30}px) scale(${0.94 + 0.06 * v})`, filter: v < 0.6 ? `blur(${(0.6 - v) * 18}px)` : undefined,
            color: p.key ? (dark ? "#B7A9FF" : C.iris) : dark ? "#fff" : C.ink,
            textShadow: p.key && dark ? "0 0 40px rgba(150,130,255,.8)" : undefined }}>{p.t}</span>
        );
      })}
    </Center>
  );
};

// ---------- 1 · Hook (dark) ----------
const Hook: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill>
      <DarkBg f={f} leak={ramp(f, 140, 178)} />
      {f < 84 && <Kinetic f={f} parts={[{ t: "Say what", at: 8 }, { t: "your money", at: 22, key: true }, { t: "is for.", at: 36 }]} size={120} />}
      {f >= 84 && f < 132 && <Kinetic f={f} parts={[{ t: "We", at: 84 }, { t: "build it.", at: 90, key: true }]} size={170} />}
      {f >= 132 && <Kinetic f={f} parts={[{ t: "We", at: 132 }, { t: "lock it.", at: 138, key: true }]} size={170} />}
    </AbsoluteFill>
  );
};

// ---------- the Stella screen, shared by the laptop and the full-frame shot ----------
const PROMPT = "Keep a quarter ready. Let the rest earn.";
const StellaScreen: React.FC<{ f: number; typeAt: number; sendAt: number; focus?: number }> = ({ f, typeAt, sendAt, focus = 0 }) => {
  const t = typed(PROMPT, f, typeAt);
  const sent = f >= sendAt + 4;
  const replyV = pop(f, sendAt + 22, 16);
  return (
    <AppChrome crumb="Stella">
      <div style={{ position: "absolute", left: 120, top: 34, display: "flex", alignItems: "center", gap: 16 }}>
        <Orb size={48} f={f} pulse={sent ? Math.max(0, 1 - (f - sendAt) / 24) : 0} />
        <div>
          <div style={{ fontFamily: SANS, fontSize: 22, fontWeight: 500, color: C.ink }}>Stella</div>
          <div style={{ fontFamily: SANS, fontSize: 14, color: C.mute }}><Dot />Proposes and explains. Never moves your money.</div>
        </div>
      </div>
      {/* user message bubble */}
      {sent && (
        <div style={{ position: "absolute", right: 120, top: 130, padding: "16px 22px", borderRadius: "22px 22px 6px 22px", background: C.ink, color: "#fff",
          fontFamily: SANS, fontSize: 20, transform: `translateY(${(1 - pop(f, sendAt, 15)) * 40}px)`, opacity: clamp(pop(f, sendAt, 15) * 1.4) }}>{PROMPT}</div>
      )}
      {/* Stella's reply + basket */}
      {replyV > 0.001 && (
        <div style={{ position: "absolute", left: 120, top: 210, opacity: clamp(replyV * 1.4), transform: `translateY(${(1 - replyV) * 40}px)` }}>
          <div style={{ ...card, padding: "16px 22px", fontFamily: SANS, fontSize: 19, color: C.ink, width: 620, marginBottom: 18, borderRadius: "22px 22px 22px 6px" }}>
            Here's what I'd build. A quarter stays ready any day; the rest earns in Treasuries and a little lending.
          </div>
          <BasketCard f={f} at={sendAt + 34} focus={focus} />
        </div>
      )}
      {/* composer */}
      <div style={{ position: "absolute", left: 120, right: 120, bottom: 40, height: 74, ...card, borderRadius: 999, display: "flex", alignItems: "center", padding: "0 14px 0 30px" }}>
        <span style={{ fontFamily: SANS, fontSize: 22, color: !sent && t.shown ? C.ink : "#A8A3B8", flex: 1 }}>
          {!sent && t.shown ? t.shown : "Ask Stella, or tell her what your money is for…"}
          {!sent && f >= typeAt && f < sendAt && <span style={{ display: "inline-block", width: 2.5, height: 24, background: C.iris, marginLeft: 3, transform: "translateY(4px)", opacity: Math.floor(f / 15) % 2 || !t.done ? 1 : 0 }} />}
        </span>
        <Button f={f} at={sendAt} style={{ width: 48, height: 48, padding: 0, justifyContent: "center", fontSize: 22 }}>→</Button>
      </div>
    </AppChrome>
  );
};

// ---------- 2 · The desk (plate A, or a code-built laptop until it arrives) ----------
const Desk: React.FC = () => {
  const f = useCurrentFrame(); // 0..150 local
  const s = kf(f, [[0, 0.62], [150, 2.6]], Easing3);
  return (
    <AbsoluteFill>
      <LightBg f={f + 180} />
      {HAS_PLATE.desk ? <Img src={staticFile("plates/desk.png")} style={{ position: "absolute", width: "100%", height: "100%", objectFit: "cover", transform: `scale(${s})` }} /> : (
        <Camera s={s} x={0} y={-60} rot="">
          <Center style={{ perspective: 2400 }}>
            <div style={{ transform: `rotateX(${kf(f, [[0, 14], [110, 0]])}deg)`, transformStyle: "preserve-3d" }}>
              <div style={{ padding: 22, background: "#1B1A22", borderRadius: 34, boxShadow: "0 80px 120px -50px rgba(40,30,90,.6)" }}>
                <div style={{ width: 1200, height: 750, overflow: "hidden", borderRadius: 14, position: "relative" }}>
                  <div style={{ transform: "scale(0.8333)", transformOrigin: "0 0" }}><StellaScreen f={f + 330} typeAt={99999} sendAt={99999} /></div>
                </div>
              </div>
              <div style={{ width: 1500, height: 36, margin: "0 auto", marginLeft: -128, background: "linear-gradient(#D9D8E0, #A9A7B5)", borderRadius: "0 0 30px 30px" }} />
            </div>
          </Center>
        </Camera>
      )}
    </AbsoluteFill>
  );
};
function Easing3(t: number) { return t * t * (3 - 2 * t) * t; }

// ---------- 3 · Stella (bright UI, huge) ----------
const StellaShot: React.FC = () => {
  const f = useCurrentFrame() + 330; // global frame
  const typeAt = 352, sendAt = 476;
  // camera: start on the composer, pull out for the reply, push into the Treasuries row
  const s = kf(f, [[330, 1.75], [470, 1.75], [500, 1.25], [585, 1.25], [630, 1.95], [660, 2.05]]);
  const x = kf(f, [[330, -330], [400, -240], [470, 40], [500, 0], [585, 0], [630, -270], [660, -280]]);
  const y = kf(f, [[330, 380], [470, 380], [500, 80], [585, 80], [630, 150], [660, 150]]);
  const focus = ramp(f, 600, 625);
  // cursor in screen space of the AppChrome (1440x900 centred)
  const cx = 960 - 720, cy = 540 - 450;
  return (
    <AbsoluteFill>
      <LightBg f={f} />
      <Camera s={s} x={x} y={y}>
        <div style={{ position: "absolute", left: cx, top: cy }}>
          <StellaScreen f={f} typeAt={typeAt} sendAt={sendAt} focus={focus} />
          <Cursor f={f} keys={[{ f: 330, x: 700, y: 900 }, { f: 348, x: 500, y: 818, click: true }, { f: 470, x: 1300, y: 816 }, { f: 476, x: 1296, y: 812, click: true }, { f: 560, x: 1100, y: 600 }, { f: 615, x: 720, y: 690 }]} />
        </div>
      </Camera>
    </AbsoluteFill>
  );
};

// ---------- 4 · Rules (iris wipe, stacked tilted cards, confirm on the beat) ----------
const RULE_CLICKS = [744, 774, 804, 834, 864];
const Rules: React.FC = () => {
  const f = useCurrentFrame() + 660;
  const wipe = ramp(f, 660, 688, easeIO);
  const done = RULE_CLICKS.filter((c) => f >= c + 4).length;
  const camY = kf(f, [[690, -90], [880, 110]]);
  const out = ramp(f, 905, 930, easeIn);
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{ background: `linear-gradient(140deg, ${C.iris} 0%, #8E7FF0 55%, #C9BEF5 100%)` }} />
      <Camera s={1.22 + out * 0.4} x={0} y={camY}>
        <div style={{ position: "absolute", left: 960 - 470, top: 120, width: 940 }}>
          <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", marginBottom: 22, opacity: pop(f, 690) }}>
            <span style={{ fontFamily: SANS, fontSize: 64, fontWeight: 500, letterSpacing: "-0.04em", color: "#fff" }}>Your rules</span>
            <span style={{ fontFamily: MONO, fontSize: 22, color: "rgba(255,255,255,.85)", letterSpacing: "0.06em" }}>{done} OF 5 CONFIRMED</span>
          </div>
          <div style={{ display: "flex", gap: 8, marginBottom: 34 }}>
            {RULES.map((_, i) => <div key={i} style={{ flex: 1, height: 8, borderRadius: 9, background: i < done ? "#fff" : "rgba(255,255,255,.28)" }} />)}
          </div>
          <div style={{ perspective: 2000 }}>
            <div style={{ transform: "rotateX(10deg) rotateY(-10deg)", transformStyle: "preserve-3d" }}>
              {RULES.map((_, i) => {
                const v = pop(f, 694 + i * 6, 15);
                const pulse = RULE_CLICKS[i] <= f && f < RULE_CLICKS[i] + 12 ? Math.sin(((f - RULE_CLICKS[i]) / 12) * Math.PI) * 0.025 : 0;
                return (
                  <div key={i} style={{ marginBottom: 18, marginLeft: i * 34, opacity: clamp(v * 1.4), transform: `translateY(${(1 - v) * 80}px) translateZ(${i * -6}px) scale(${1 + pulse})` }}>
                    <RuleCard i={i} f={f} confirmAt={RULE_CLICKS[i]} />
                  </div>
                );
              })}
            </div>
          </div>
          <Cursor f={f} keys={[{ f: 700, x: 980, y: 1000 }, ...RULE_CLICKS.map((c, i) => ({ f: c, x: 740 + i * 34, y: 205 + i * 128, click: true }))]} />
        </div>
      </Camera>
      {/* the iris wipe expands from the Treasuries row the camera ended on */}
      <AbsoluteFill style={{ background: "#FBFAFD", clipPath: `circle(${(1 - wipe) * 130}% at 40% 60%)` }} />
    </AbsoluteFill>
  );
};

// ---------- 5 · Sign + strike (dark) ----------
const Strike: React.FC = () => {
  const f = useCurrentFrame() + 930;
  const S = V2.strike, k = f - S;
  const appear = ramp(f, 934, 990, easeOut);
  const shake = k >= 0 && k < 12 ? Math.exp(-k / 3.5) * 8 : 0;
  const sign = pop(f, 950, 15) * (1 - ramp(f, S - 6, S + 2, easeIn));
  const scale = kf(f, [[934, 1.2], [1016, 2.5], [S + 30, 2.15], [1140, 2.25]]) * appear * (k >= 0 ? 1 - Math.exp(-k / 10) * Math.cos(k / 2.2) * 0.1 : 1);
  return (
    <AbsoluteFill style={{ transform: `translate(${shake * Math.sin(k * 5)}px, ${shake * Math.cos(k * 4)}px)` }}>
      <DarkBg f={f} leak={ramp(f, S + 10, S + 70)} />
      <AbsoluteFill style={{ background: "radial-gradient(30% 35% at 50% 46%, rgba(150,130,255,.32), rgba(0,0,0,0) 70%)" }} />
      <ThreeCanvas width={1920} height={1080} camera={{ fov: 28, position: [0, 0, 16] }} gl={{ antialias: true, alpha: true, preserveDrawingBuffer: true }}>
        <Coin rim={COPY.rim} reveal={ramp(f, S, S + 30, easeOut)} blank={1 - ramp(f, S, S + 5)} pos={[0, 0.35 + (1 - appear) * -2, 0]}
          rot={[-0.18 + drift(f, 1, 0.04), (1 - appear) * 0.9 + drift(f, 2, 0.1) + (k > 0 ? Math.sin(clamp(k / 110) * Math.PI) * 0.3 : 0), 0]}
          scale={scale} sweep={k < 0 ? -1.4 : kf(f, [[S + 12, -1.2], [S + 100, 1.2]])} glow={k >= 0 ? Math.exp(-k / 7) : 0} open={0} nudge={0} />
      </ThreeCanvas>
      {sign > 0.001 && (
        <Center style={{ top: "86%", opacity: sign }}>
          <div style={{ display: "flex", alignItems: "center", gap: 14, padding: "14px 26px", borderRadius: 999, background: "rgba(255,255,255,.08)", border: "1px solid rgba(255,255,255,.18)", backdropFilter: "blur(10px)" }}>
            <span style={{ width: 12, height: 12, borderRadius: 9, background: "#B7A9FF", boxShadow: `0 0 ${10 + ramp(f, 990, S) * 20}px #B7A9FF` }} />
            <span style={{ fontFamily: SANS, fontSize: 26, color: "#fff" }}>Confirm with your passkey…</span>
          </div>
        </Center>
      )}
      {f >= S + 40 && <div style={{ position: "absolute", left: 0, right: 0, top: "84%" }}><Kinetic f={f} parts={[{ t: "Signed once.", at: S + 40 }, { t: "Enforced by code.", at: S + 58, key: true }]} size={64} /></div>}
      <AbsoluteFill style={{ background: "#fff", opacity: k < 0 ? 0 : k < 2 ? 0.9 : Math.exp(-(k - 2) / 5) * 0.9 }} />
    </AbsoluteFill>
  );
};

// ---------- 6 · It's live: phone with the basket page, then fast tiles ----------
const BasketPage: React.FC<{ f: number; depAt: number }> = ({ f, depAt }) => {
  const funded = ramp(f, depAt + 6, depAt + 60, easeOut);
  return (
    <div style={{ width: 390, height: 844, background: "#FBFAFD", padding: "70px 24px 24px", fontFamily: SANS }}>
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}><Mark size={20} /><span style={{ fontSize: 15, color: C.mute }}>Basket</span></div>
      <div style={{ fontSize: 40, fontWeight: 500, letterSpacing: "-0.04em", color: C.ink, marginTop: 16 }}>cRESERVE</div>
      <div style={{ fontSize: 15, color: C.ink, marginTop: 6 }}><Dot />Within its rules</div>
      <div style={{ ...card, marginTop: 20, padding: 18, borderRadius: 18 }}>
        <div style={{ ...label, fontSize: 11 }}>Your position</div>
        <div style={{ fontSize: 42, fontWeight: 300, letterSpacing: "-0.04em", color: C.ink, fontVariantNumeric: "tabular-nums" }}>${(500 * funded).toFixed(2)}</div>
      </div>
      {[["US dollar cash", 0.6], ["US Treasuries · USTRY", 0.25], ["Lending · Blend", 0.15]].map(([n, w], i) => (
        <div key={i} style={{ marginTop: 18 }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 15, color: C.ink, marginBottom: 8 }}><span>{n}</span><span style={{ fontVariantNumeric: "tabular-nums" }}>{((w as number) * 100 * funded).toFixed(1)}%</span></div>
          <Beads n={24} fill={(w as number) * funded / 0.6} />
        </div>
      ))}
      <div style={{ marginTop: 26 }}><Button f={f} at={depAt} style={{ width: "100%", justifyContent: "center", fontSize: 18, padding: "16px 0" }}>Deposit</Button></div>
    </div>
  );
};

const Live: React.FC = () => {
  const f = useCurrentFrame() + 1140;
  const depAt = 1196;
  const phoneOut = ramp(f, 1282, 1296, easeIn);
  const tiles = [
    { at: 1296, el: <Toast f={f} at={1300} title="Rebalanced" sub="Back inside your rules · USTRY 27.4% → 25.0%" /> },
    { at: 1366, el: (
      <div style={{ ...card, padding: "28px 34px", width: 560 }}>
        <div style={{ ...label }}>Withdraw</div>
        <div style={{ fontFamily: SANS, fontSize: 46, fontWeight: 500, letterSpacing: "-0.04em", color: C.ink, marginTop: 8 }}>Any day.</div>
        <div style={{ fontFamily: SANS, fontSize: 19, color: C.mute, marginTop: 6 }}>The instant part pays out straight away.</div>
      </div>) },
    { at: 1430, el: (
      <div style={{ ...card, padding: "28px 34px", width: 560 }}>
        <div style={{ ...label }}>Bring USDC</div>
        <div style={{ fontFamily: SANS, fontSize: 40, fontWeight: 500, letterSpacing: "-0.04em", color: C.ink, marginTop: 8 }}>From Base or Ethereum.</div>
        <div style={{ fontFamily: SANS, fontSize: 19, color: C.mute, marginTop: 6 }}>No network fees for you. Constella pays them.</div>
      </div>) },
  ];
  return (
    <AbsoluteFill>
      <LightBg f={f} />
      {f < 1296 && (
        <Camera s={kf(f, [[1140, 0.98], [1280, 1.12]]) * (1 + phoneOut * 0.6)} x={0} y={0}>
          <Center style={{ opacity: 1 - phoneOut, perspective: 2000 }}>
            {HAS_PLATE.phone ? <Img src={staticFile("plates/phone.png")} /> : (
              <div style={{ transform: `rotateY(${kf(f, [[1140, -18], [1260, -6]])}deg) rotateX(6deg)`, padding: 14, background: "#16151C", borderRadius: 64, boxShadow: "0 80px 120px -40px rgba(40,30,90,.55)" }}>
                <div style={{ borderRadius: 52, overflow: "hidden", position: "relative" }}>
                  <BasketPage f={f} depAt={depAt} />
                  <div style={{ position: "absolute", left: "50%", top: 14, width: 120, height: 34, borderRadius: 20, background: "#000", transform: "translateX(-50%)" }} />
                </div>
              </div>
            )}
          </Center>
          <Cursor f={f} keys={[{ f: 1150, x: 1250, y: 980 }, { f: depAt, x: 960, y: 880, click: true }, { f: 1290, x: 1100, y: 1000 }]} />
        </Camera>
      )}
      {tiles.map((t, i) => {
        const end = tiles[i + 1]?.at ?? 1500;
        if (f < t.at || f >= end) return null;
        const p = (f - t.at) / (end - t.at);
        return (
          <Camera key={i} s={1.6 + p * 0.25} x={0} y={0}>
            <Center style={{ transform: `translate(-50%, -50%) perspective(1600px) rotateX(${8 - p * 6}deg) rotateY(${(i % 2 ? 1 : -1) * (12 - p * 8)}deg)`, opacity: pop(f, t.at, 14) }}>{t.el}</Center>
          </Camera>
        );
      })}
    </AbsoluteFill>
  );
};

// ---------- 7 · End: two-tone kinetic type on ink, iris flood, lockup ----------
const End: React.FC = () => {
  const f = useCurrentFrame() + 1500;
  const flood = ramp(f, 1668, 1700, easeIO);
  const logo = pop(f, 1700, 15);
  return (
    <AbsoluteFill>
      <DarkBg f={f} />
      {f < 1690 && <Kinetic f={f} parts={[{ t: "Your money.", at: 1512 }, { t: "Your rules.", at: 1560 }, { t: "Enforced.", at: V2.hit, key: true }]} size={110} out={1676} />}
      <AbsoluteFill style={{ background: `radial-gradient(120% 120% at 50% 110%, #C9BEF5 0%, ${C.iris} 45%, #2A2160 100%)`, clipPath: `circle(${flood * 120}% at 50% 50%)` }} />
      {logo > 0.001 && (
        <Center style={{ textAlign: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 26, transform: `scale(${0.9 + 0.1 * logo})`, opacity: clamp(logo * 1.3) }}>
            <Mark size={100} color="#fff" />
            <span style={{ fontFamily: SANS, fontWeight: 500, fontSize: 112, letterSpacing: "-0.045em", color: "#fff" }}>Constella</span>
          </div>
          <div style={{ marginTop: 36, opacity: pop(f, 1716), fontFamily: SANS, fontSize: 30, color: "#fff" }}>
            <Dot c="#7CF0B4" s={11} />{COPY.cta}<span style={{ fontFamily: MONO, fontSize: 21, marginLeft: 22, opacity: 0.85 }}>{COPY.url}</span>
          </div>
          <div style={{ fontFamily: MONO, fontSize: 15, letterSpacing: "0.08em", textTransform: "uppercase", color: "rgba(255,255,255,.7)", marginTop: 24, opacity: pop(f, 1726) }}>{COPY.fine}</div>
        </Center>
      )}
    </AbsoluteFill>
  );
};

export const FilmV2: React.FC = () => {
  const [handle] = useState(() => delayRender("fonts"));
  const [ready, setReady] = useState(false);
  useEffect(() => { fontsReady().then(() => { setReady(true); continueRender(handle); }); }, [handle]);
  if (!ready) return null;
  return (
    <AbsoluteFill style={{ background: INK }}>
      <Sequence durationInFrames={180}><Hook /></Sequence>
      <Sequence from={180} durationInFrames={150}><Desk /></Sequence>
      <Sequence from={330} durationInFrames={330}><StellaShot /></Sequence>
      <Sequence from={660} durationInFrames={270}><Rules /></Sequence>
      <Sequence from={930} durationInFrames={210}><Strike /></Sequence>
      <Sequence from={1140} durationInFrames={360}><Live /></Sequence>
      <Sequence from={1500} durationInFrames={300}><End /></Sequence>
      <Grain amount={0.05} />
    </AbsoluteFill>
  );
};

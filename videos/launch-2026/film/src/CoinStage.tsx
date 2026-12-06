// One continuous 3D stage across the film. The coin's state is a pure function of the global frame.
import { ThreeCanvas } from "@remotion/three";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { Coin } from "./Coin";
import { COPY, STRIKE_F, clamp, drift, easeIO, easeOut, ramp } from "./theme";

const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const seg = (f: number, keys: [number, number][], ease = easeIO) =>
  interpolate(f, keys.map((k) => k[0]), keys.map((k) => k[1]), { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: ease });

const PX = 1080 / (2 * 16 * Math.tan((14 * Math.PI) / 180));

export function coinState(f: number) {
  const appear = ramp(f, 520, 610, easeOut);
  const toInside = ramp(f, 900, 980);
  const toBridge = ramp(f, 1260, 1320);
  const toPay = ramp(f, 1500, 1560);
  const toLogo = ramp(f, 1688, 1722, easeIO);
  // position
  let x = lerp(0, -3.4, toInside);
  x = lerp(x, 4.2, toBridge);
  x = lerp(x, 0, toPay);
  let y = lerp(-3.2, 0.15, appear);
  y = lerp(y, 0.2, toInside);
  y = lerp(y, 0.1, toBridge);
  y = lerp(y, 0.55, toPay);
  // landing bounce when the dollars arrive (scene 5)
  const land = f > 1420 ? Math.exp(-(f - 1420) / 14) * Math.sin((f - 1420) / 3) * 0.08 : 0;
  // strike recoil + shake
  const k = f - STRIKE_F;
  const shake = k >= 0 && k < 14 ? Math.exp(-k / 4) : 0;
  const recoil = k >= 0 ? Math.exp(-k / 10) * Math.cos(k / 2.2) * 0.12 : 0;
  // scale: macro push before the hit, settle after
  let s = seg(f, [[520, 1.6], [668, 2.75], [STRIKE_F + 40, 2.35], [900, 2.4]]);
  s = lerp(s, 1.55, toInside);
  s = lerp(s, 1.05 + land, toBridge);
  s = lerp(s, 1.85, toPay);
  s = s * (1 - recoil) * (1 - toLogo * 0.92);
  // rotation
  const turn = k > 0 ? Math.sin(clamp((f - STRIKE_F) / 200) * Math.PI) * 0.32 : 0;
  let rx = -0.22 + drift(f, 1, 0.04) + shake * 0.05 * Math.sin(k * 3.1);
  let ry = drift(f, 2, 0.08) + turn + (1 - appear) * 0.45;
  rx = lerp(rx, -0.55, toInside * (1 - toBridge));
  ry = lerp(ry, 0.62, toInside * (1 - toBridge));
  ry = lerp(ry, -0.4, toBridge * (1 - toPay));
  return {
    rim: COPY.rim,
    reveal: ramp(f, STRIKE_F, STRIKE_F + 34, easeOut),
    blank: 1 - ramp(f, STRIKE_F, STRIKE_F + 5, easeOut),
    pos: [x + shake * 0.06 * Math.sin(k * 5.3), y + shake * 0.06 * Math.cos(k * 4.7), 0] as [number, number, number],
    rot: [rx, ry, drift(f, 3, 0.02)] as [number, number, number],
    scale: s * appear,
    sweep: k < 0 ? -1.4 : f < 1560 ? seg(f, [[STRIKE_F + 16, -1.2], [STRIKE_F + 120, 1.2]], easeIO) : seg(f, [[1566, -1.2], [1650, 1.2]]),
    glow: k >= 0 ? Math.exp(-k / 7) : 0,
    open: seg(f, [[930, 0], [1010, 1], [1260, 1], [1300, 0]], easeOut),
    nudge: ramp(f, 1105, 1140, easeIO) * (1 - ramp(f, 1170, 1215, easeOut)),
    focus: seg(f, [[520, 9], [620, 0]]), // rack focus in px of blur
    visible: f >= 520 && toLogo < 1,
  };
}

export const CoinStage: React.FC = () => {
  const f = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const st = coinState(f);
  if (!st.visible) return null;
  return (
    <div style={{ position: "absolute", inset: 0, filter: st.focus > 0.2 ? `blur(${st.focus}px)` : undefined }}>
      <div style={{ position: "absolute", left: 960 + st.pos[0] * PX, top: 540 - st.pos[1] * PX + st.scale * PX * 1.12,
        width: st.scale * PX * 1.9, height: st.scale * PX * 0.26, transform: "translate(-50%, -50%)", borderRadius: "50%",
        background: "radial-gradient(closest-side, rgba(40,28,110,.32), rgba(40,28,110,0))", filter: "blur(10px)", opacity: Math.min(1, st.scale) }} />
      <ThreeCanvas width={width} height={height} camera={{ fov: 28, position: [0, 0, 16], near: 0.1, far: 100 }} gl={{ antialias: true, alpha: true, preserveDrawingBuffer: true }}>
        <Coin {...st} />
      </ThreeCanvas>
    </div>
  );
};

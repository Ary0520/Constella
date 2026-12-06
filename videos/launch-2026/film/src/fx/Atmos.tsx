// Atmosphere: lavender light pools that drift, film grain that changes every frame, soft vignette.
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { C, drift } from "../theme";

export const Backdrop: React.FC<{ warm?: number }> = ({ warm = 0 }) => {
  const f = useCurrentFrame();
  const a = drift(f, 0, 60), b = drift(f, 4, 80);
  return (
    <AbsoluteFill style={{ background: C.paper }}>
      <AbsoluteFill style={{
        background: `radial-gradient(60% 70% at ${30 + a / 20}% ${35 + b / 30}%, ${C.lav} 0%, rgba(237,233,251,0) 70%),
          radial-gradient(55% 60% at ${75 - b / 25}% ${70 + a / 30}%, ${C.lav2} 0%, rgba(217,209,247,0) 70%),
          radial-gradient(40% 40% at 50% 50%, rgba(255,255,255,${0.7 + warm * 0.3}) 0%, rgba(255,255,255,0) 100%),
          radial-gradient(120% 95% at 50% 42%, rgba(255,255,255,0) 55%, rgba(150,132,226,.34) 100%)`,
      }} />
    </AbsoluteFill>
  );
};

export const Grain: React.FC<{ amount?: number }> = ({ amount = 0.07 }) => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{ pointerEvents: "none", mixBlendMode: "multiply", opacity: amount }}>
      <svg width="100%" height="100%">
        <filter id="g">
          <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves={2} seed={f % 97} stitchTiles="stitch" />
          <feColorMatrix type="saturate" values="0" />
        </filter>
        <rect width="100%" height="100%" filter="url(#g)" />
      </svg>
    </AbsoluteFill>
  );
};

export const Vignette: React.FC = () => (
  <AbsoluteFill style={{ pointerEvents: "none", background: "radial-gradient(75% 75% at 50% 50%, rgba(0,0,0,0) 60%, rgba(40,30,90,.2) 100%)" }} />
);

export const Flash: React.FC<{ at: number }> = ({ at }) => {
  const f = useCurrentFrame();
  const k = f - at;
  const v = k < 0 ? 0 : k < 2 ? 1 : Math.exp(-(k - 2) / 5);
  return <AbsoluteFill style={{ background: "#fff", opacity: v * 0.85, pointerEvents: "none" }} />;
};

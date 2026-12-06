import { useEffect, useState } from "react";
import { AbsoluteFill, continueRender, delayRender, useCurrentFrame, useVideoConfig } from "remotion";
import { CoinStage } from "./CoinStage";
import { fontsReady } from "./fonts";
import { Backdrop, Flash, Grain, Vignette } from "./fx/Atmos";
import { Story } from "./scenes/Story";
import { Words } from "./scenes/Words";
import { STRIKE_F, W, H } from "./theme";

// Everything is laid out on a 1920x1080 stage positioned from the centre; cutdowns scale that stage to cover.
export const Film: React.FC = () => {
  const [handle] = useState(() => delayRender("fonts"));
  const [ready, setReady] = useState(false);
  useEffect(() => { fontsReady().then(() => { setReady(true); continueRender(handle); }); }, [handle]);
  const f = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const fit = Math.max(width / W, height / H) * (width < height ? 0.62 : width === height ? 0.78 : 1);
  const k = f - STRIKE_F;
  const shake = k >= 0 && k < 12 ? Math.exp(-k / 3.5) * 6 : 0;
  if (!ready) return null;
  return (
    <AbsoluteFill>
      <Backdrop warm={k >= 0 ? Math.exp(-k / 30) : 0} />
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
        <div style={{ width: W, height: H, position: "relative", flex: "none", transform: `scale(${fit}) translate(${shake * Math.sin(k * 5)}px, ${shake * Math.cos(k * 4)}px)` }}>
          <CoinStage />
          <Words />
          <Story />
        </div>
      </AbsoluteFill>
      <Flash at={STRIKE_F} />
      <Vignette />
      <Grain />
    </AbsoluteFill>
  );
};

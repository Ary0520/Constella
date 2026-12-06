import { Composition } from "remotion";
import { Film } from "./Film";
import { FilmV2 } from "./v2/FilmV2";
import { Frames } from "./v3/Frames";
import { FilmV3 } from "./v3/FilmV3";
import { FPS } from "./theme";
export const Root: React.FC = () => (
  <>
    <Composition id="FilmV3" component={FilmV3} durationInFrames={1800} fps={FPS} width={1920} height={1080} />
    {(["A", "B", "C"] as const).map((k) => <Composition key={k} id={`V3${k}`} component={Frames} defaultProps={{ shot: k }} durationInFrames={1} fps={FPS} width={1920} height={1080} />)}
    <Composition id="FilmV2" component={FilmV2} durationInFrames={1800} fps={FPS} width={1920} height={1080} />
    <Composition id="Film" component={Film} durationInFrames={1800} fps={FPS} width={1920} height={1080} />
    <Composition id="Film916" component={Film} durationInFrames={1800} fps={FPS} width={1080} height={1920} />
    <Composition id="Film11" component={Film} durationInFrames={1800} fps={FPS} width={1080} height={1080} />
  </>
);

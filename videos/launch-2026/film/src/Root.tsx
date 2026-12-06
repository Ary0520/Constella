import { Composition } from "remotion";
import { Film } from "./Film";
import { FilmV2 } from "./v2/FilmV2";
import { FPS } from "./theme";
export const Root: React.FC = () => (
  <>
    <Composition id="FilmV2" component={FilmV2} durationInFrames={1800} fps={FPS} width={1920} height={1080} />
    <Composition id="Film" component={Film} durationInFrames={1800} fps={FPS} width={1920} height={1080} />
    <Composition id="Film916" component={Film} durationInFrames={1800} fps={FPS} width={1080} height={1920} />
    <Composition id="Film11" component={Film} durationInFrames={1800} fps={FPS} width={1080} height={1080} />
  </>
);

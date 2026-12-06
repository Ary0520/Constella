import { Composition } from "remotion";
import { FilmV3 } from "./v3/FilmV3";

// The launch film: 24 s, 1920x1080, 60 fps. Render: npx remotion render src/index.ts FilmV3 out/picture.mp4
export const Root: React.FC = () => (
  <Composition id="FilmV3" component={FilmV3} durationInFrames={1440} fps={60} width={1920} height={1080} />
);

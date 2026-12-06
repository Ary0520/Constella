// Render many styleframes from one bundle: node scripts/stills.mjs [comp] frame frame ...
import { bundle } from "@remotion/bundler";
import { renderStill, selectComposition } from "@remotion/renderer";
import path from "node:path";
const args = process.argv.slice(2);
const id = isNaN(+args[0]) ? args.shift() : "Film";
const serveUrl = await bundle({ entryPoint: path.resolve("src/index.ts") });
const composition = await selectComposition({ serveUrl, id, chromiumOptions: { gl: "swangle" } });
for (const f of args.map(Number)) {
  const output = `out/frames/${id}-${String(f).padStart(4, "0")}.png`;
  await renderStill({ serveUrl, composition, frame: f, output, chromiumOptions: { gl: "swangle" }, overwrite: true });
  console.log(output);
}

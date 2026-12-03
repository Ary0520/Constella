/** Screenshot helper for visual checks: node e2e/shot.cjs URL OUT.png WIDTH HEIGHT [localStorageJSON]
 * (CDP capture: Playwright's own screenshot can wait forever on web-font loads). */
const { chromium } = require("playwright");
(async () => {
  const [url, out, w, h, ls] = process.argv.slice(2);
  const b = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
  const ctx = await b.newContext({ viewport: { width: +w, height: +h } });
  const p = await ctx.newPage(); const errs = []; p.on("pageerror", (e) => errs.push(e.message));
  if (ls) { await p.goto(new URL(url).origin + "/"); await p.evaluate((kv) => { for (const [k, v] of Object.entries(JSON.parse(kv))) localStorage.setItem(k, v); }, ls); }
  await p.goto(url, { waitUntil: "networkidle" }); await p.waitForTimeout(3000);
  const { data } = await (await ctx.newCDPSession(p)).send("Page.captureScreenshot", { format: "png" });
  require("fs").writeFileSync(out, Buffer.from(data, "base64"));
  console.log("errors:", errs.length ? errs : "none"); await b.close();
})().catch((e) => { console.error(e.message); process.exit(1); });

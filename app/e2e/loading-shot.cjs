/** Capture the home screen mid-load: node e2e/loading-shot.cjs OUT.png */
const fs = require("fs");
const { APP, launch, signedIn } = require("./lib.cjs");
(async () => {
  const { b, page } = await launch();
  await page.setViewportSize({ width: 1440, height: 900 });
  await signedIn(page);
  await page.goto(new URL("/app", APP).href); await page.waitForSelector(".c-sk", { timeout: 30000 }); await page.waitForTimeout(350);
  const { data } = await (await page.context().newCDPSession(page)).send("Page.captureScreenshot", { format: "png" });
  fs.writeFileSync(process.argv[2], Buffer.from(data, "base64")); console.log("ok"); await b.close();
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });

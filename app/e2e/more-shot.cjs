/** Screenshots: welcome (signed out), bring, account, assets, facts. node e2e/more-shot.cjs OUT_PREFIX */
const fs = require("fs");
const { APP, launch, signedIn } = require("./lib.cjs");
(async () => {
  const out = process.argv[2];
  const { b, page } = await launch();
  await page.setViewportSize({ width: 1440, height: 900 });
  const cdp = await page.context().newCDPSession(page);
  const shot = async (n, wait = 2500) => { await page.waitForTimeout(wait); const { data } = await cdp.send("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(`${out}-${n}.png`, Buffer.from(data, "base64")); };
  await page.goto(new URL("/app", APP).href); await page.waitForSelector("[data-way]"); await shot("welcome", 10000);
  await signedIn(page);
  for (const [path, n, sel] of [["/app/bring", "bring", ".c-journey"], ["/app/account", "account", ".c-head2"], ["/app/assets", "assets", ".c-table tbody tr"], ["/app/facts", "facts", ".c-head2"]]) {
    await page.goto(new URL(path, APP).href); await page.waitForSelector(sel, { timeout: 60000 }); await shot(n);
  }
  console.log("shots ok"); await b.close();
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });

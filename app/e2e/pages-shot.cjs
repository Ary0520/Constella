/** Screenshots of the redesigned pages: node e2e/pages-shot.cjs OUT_PREFIX [phone] */
const fs = require("fs");
const { APP, launch, signedIn } = require("./lib.cjs");
(async () => {
  const out = process.argv[2], phone = process.argv[3] === "phone";
  const { b, page } = await launch();
  await page.setViewportSize(phone ? { width: 390, height: 844 } : { width: 1440, height: 900 });
  const cdp = await page.context().newCDPSession(page);
  const shot = async (n) => { await page.waitForTimeout(2500); const { data } = await cdp.send("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(`${out}-${n}.png`, Buffer.from(data, "base64")); };
  await signedIn(page);
  const cfg = await (await fetch(new URL("/config.json", APP))).json();
  await page.goto(new URL("/app", APP).href); await page.waitForSelector("[data-basket]", { timeout: 90000 }); await shot("home");
  await page.goto(new URL(`/app/vault/${cfg.contracts.vault}`, APP).href); await page.waitForSelector("[data-pos]", { timeout: 90000 }); await shot("vault");
  await page.goto(new URL("/app/passport", APP).href); await page.waitForSelector("[data-passport]", { timeout: 90000 }); await shot("passport");
  console.log("shots ok"); await b.close();
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });

/** First-run onboarding e2e: three cards after the first sign-in, then Stella; shown once. */
process.env.KEEP_ONBOARDING = "1";
const { APP, launch, signedIn, text } = require("./lib.cjs");
(async () => {
  const { b, page, errs } = await launch();
  await signedIn(page);
  await page.waitForSelector('[data-act="next"]', { timeout: 30000 });
  const titles = [await text(page, ".c-onboard-card h1")];
  await page.click('[data-act="next"]'); titles.push(await text(page, ".c-onboard-card h1"));
  await page.click('[data-act="next"]'); titles.push(await text(page, ".c-onboard-card h1"));
  console.log("CARDS:", titles.join(" | "));
  await page.click('[data-act="meet-stella"]');
  await page.waitForURL(/\/new$/); await page.waitForSelector(".c-msg.stella", { timeout: 30000 });
  console.log("STELLA SAYS:", (await text(page, ".c-msg.stella")).slice(0, 80));
  await page.reload(); await page.waitForSelector(".c-msg.stella", { timeout: 30000 });
  if (await page.$(".c-onboard")) throw new Error("onboarding shown twice");
  if (errs.length) throw new Error("page errors: " + errs.join(" | "));
  console.log("ONBOARDING PASS"); await b.close();
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });

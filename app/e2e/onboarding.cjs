/** Onboarding e2e (owner, 2 Dec): a new account answers a few questions, Stella is
 * prepared with real checks (asset list for the country, AI online), then greets them by name. */
process.env.KEEP_ONBOARDING = "1";
const { APP, launch, signedIn, text } = require("./lib.cjs");
(async () => {
  const { b, page, errs } = await launch();
  await signedIn(page);
  await page.waitForSelector('[data-field="name"]', { timeout: 30000 });
  await page.fill('[data-field="name"]', "Asha");
  await page.click('[data-act="next"]');
  await page.click('.c-ob-choice:has-text("My company")');
  await page.waitForSelector('[data-field="country"]'); await page.selectOption('[data-field="country"]', "DE"); await page.click('[data-act="next"]');
  await page.click('.c-ob-choice:has-text("New to it")');
  await page.click('.c-ob-choice:has-text("Keep runway safe")');
  await page.waitForSelector('[data-act="meet-stella"]:not([disabled])', { timeout: 60000 });
  console.log("PREPARED:", (await text(page, ".c-ob-checks")).replace(/\s+/g, " ").slice(0, 300));
  await page.click('[data-act="meet-stella"]');
  await page.waitForURL(/\/new$/); await page.waitForSelector(".c-bubble.stella:not(.c-typing)", { timeout: 30000 });
  const hi = await text(page, ".c-bubble.stella:not(.c-typing)");
  if (!/Asha/.test(hi)) throw new Error("Stella did not greet by name: " + hi);
  console.log("STELLA:", hi);
  await page.reload(); await page.waitForSelector(".c-bubble.stella", { timeout: 30000 });
  if (await page.$(".c-onboard")) throw new Error("onboarding shown twice");
  if (errs.length) throw new Error("page errors: " + errs.join(" | "));
  console.log("ONBOARDING PASS"); await b.close();
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });

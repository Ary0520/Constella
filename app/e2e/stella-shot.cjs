/** Screenshots of onboarding + Stella chat: node e2e/stella-shot.cjs OUT_PREFIX [phone] */
process.env.KEEP_ONBOARDING = "1";
const fs = require("fs");
const { APP, launch, signedIn } = require("./lib.cjs");
(async () => {
  const out = process.argv[2], phone = process.argv[3] === "phone";
  const { b, page } = await launch();
  if (phone) await page.setViewportSize({ width: 390, height: 844 }); else await page.setViewportSize({ width: 1440, height: 900 });
  const cdp = await page.context().newCDPSession(page);
  const shot = async (n) => { await page.waitForTimeout(900); const { data } = await cdp.send("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(`${out}-${n}.png`, Buffer.from(data, "base64")); };
  await signedIn(page);
  await page.waitForSelector('[data-field="name"]', { timeout: 30000 }); await page.fill('[data-field="name"]', "Asha"); await shot("1-name");
  await page.click('[data-act="next"]'); await page.waitForSelector(".c-ob-choice"); await shot("2-who");
  await page.click('.c-ob-choice:has-text("My company")');
  await page.waitForSelector('[data-field="country"]'); await page.selectOption('[data-field="country"]', "DE"); await page.click('[data-act="next"]');
  await page.click('.c-ob-choice:has-text("New to it")'); await page.click('.c-ob-choice:has-text("Keep runway safe")');
  await page.waitForTimeout(1500); await shot("3-preparing");
  await page.waitForSelector('[data-act="meet-stella"]:not([disabled])', { timeout: 60000 }); await shot("4-ready");
  await page.click('[data-act="meet-stella"]'); await page.waitForSelector(".c-suggest button", { timeout: 30000 }); await shot("5-chat-start");
  await page.fill("[data-composer]", "We're a 6-person startup in Berlin with about 18 months of runway. I want it safe, maybe some euros for payroll.");
  await page.click("[data-send]"); await page.waitForSelector(".c-suggest button", { timeout: 90000 }); await shot("6-chat-reply");
  await page.click(".c-suggest button >> nth=0"); await page.waitForSelector(".c-suggest button", { timeout: 90000 });
  for (let i = 0; i < 4 && !(await page.$(".c-basket-card")); i++) {
    const btn = (await page.$('[data-replies] button:text-is("Build it with what I\'ve said")')) ?? (await page.$(".c-suggest button"));
    await btn.click();
    await Promise.race([page.waitForSelector(".c-basket-card", { timeout: 120000 }), page.waitForSelector(".c-suggest button", { timeout: 120000 })]);
  }
  await page.waitForSelector('[data-replies] button:text-is("Confirm")', { timeout: 120000 }); await shot("7-basket");
  await page.click('[data-replies] button:text-is("Confirm")'); await page.waitForSelector('[data-replies] button:text-is("Confirm")'); await page.click('[data-replies] button:text-is("Confirm")');
  await page.waitForSelector('[data-replies] button:text-is("Confirm")'); await shot("8-rules");
  console.log("shots ok"); await b.close();
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });

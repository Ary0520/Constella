// Step 19: what a person is told before putting money in and taking it out, and that it is true. Small amounts: test Treasuries are scarce.
// APP_URL, PW_CHROMIUM, SHOTS, LOCAL_APP like borrow.cjs.
const { APP, virtualPasskey, text: textOf } = require("./lib.cjs");
const { chromium } = require("playwright"); const fs = require("node:fs"), path = require("node:path");
const shots = process.env.SHOTS;
const cfg = JSON.parse(fs.readFileSync(path.join(__dirname, "../config.testnet.json")));
(async () => {
  const b = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined, args: process.env.LOCAL_APP ? ["--disable-web-security"] : [] });
  const page = await (await b.newContext({ viewport: { width: 1280, height: 900 } })).newPage(); const errs = []; page.on("pageerror", (e) => errs.push(e.message));
  let n = 0; const t0 = Date.now(), log = (...a) => console.log(`${((Date.now() - t0) / 1000).toFixed(0)}s`, ...a);
  const text = (s) => textOf(page, s);
  const shot = async (l) => { if (shots) { await page.waitForTimeout(900); await page.screenshot({ path: `${shots}/${String(++n).padStart(2, "0")}-${l}.png`, fullPage: true }); } };
  const go = (p) => page.goto(new URL("/app" + p, APP).href);
  await go(""); await page.waitForSelector('[data-way="platform"]', { timeout: 60000 }); await virtualPasskey(page, null);
  await page.click('[data-way="platform"]'); await page.waitForSelector('[data-act="skip-onboarding"]', { timeout: 120000 }); await page.click('[data-act="skip-onboarding"]');
  await go(""); await page.waitForSelector('[data-act="home-faucet"]', { timeout: 60000 }); await page.click('[data-act="home-faucet"]'); await page.waitForSelector(".c-note-ok", { timeout: 90000 });
  await go("/vault/" + cfg.contracts.vault_treasury); await page.waitForSelector("#dep", { timeout: 60000 });
  await page.fill("#dep", "5000"); await page.waitForSelector("[data-outlook]", { timeout: 60000 }); const big = await text("[data-outlook]"); log("a large deposit:", big); await shot("large");
  if (!/wait/.test(big) || /any time/.test(big)) throw new Error("a large deposit must say what waits");
  await page.fill("#dep", "20"); await page.waitForTimeout(400); log("a small one:", (await page.$("[data-outlook]")) ? await text("[data-outlook]") : "no warning");
  await page.click('[data-act="deposit"]'); await page.waitForSelector(".c-note-ok", { timeout: 120000 }); log("deposited $20");
  await page.click('[data-tab="withdraw"]'); await page.waitForSelector("[data-exit]", { timeout: 60000 }); const said = await text("[data-exit]"); log("told:", said); if (!/\$20\.00/.test(said)) throw new Error("wrong amount right after depositing: " + said); await shot("withdraw");
  if (/any time/.test(said)) throw new Error("never promise any time");
  const before = await page.textContent("[data-usdc]").catch(() => ""); await page.click('[data-act="redeem-all"]'); await page.click('[data-act="redeem"]');
  await page.waitForFunction(() => /Withdrawn|basket|more than/i.test(document.querySelector(".c-note-ok, .c-note-bad")?.textContent || ""), null, { timeout: 120000 });
  const out = await text(".c-note-ok, .c-note-bad"); log("took out what it said:", out); await shot("after"); if (!/Withdrawn/.test(out)) throw new Error("the amount we named could not leave: " + out);
  await page.setViewportSize({ width: 390, height: 844 }); await page.waitForTimeout(600); if (await page.evaluate(() => document.documentElement.scrollWidth > 391)) throw new Error("overflows on a phone"); await shot("phone");
  if (errs.length) throw new Error("page errors: " + errs.join(" | ")); console.log("MONEY OUT PASS"); await b.close();
})().catch((e) => { console.error("FAIL:", e.message.slice(0, 400)); process.exit(1); });

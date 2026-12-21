/** Step 18 e2e: a new passkey user borrows against the shared Treasury Reserve and pays it back, in the real app on testnet.
 * The last part is the trap found on 19 Dec 2026: someone with only the money they borrowed is short by a fraction of a cent. */
const { APP, virtualPasskey, text } = require("./lib.cjs");
const { chromium } = require("playwright");
const fs = require("node:fs"), path = require("node:path");
const cfg = JSON.parse(fs.readFileSync(path.resolve(__dirname, "../config.testnet.json"), "utf8"));
const shots = process.env.SHOTS;
// 21 Dec 2026: two failed runs left test money nobody could take out, because the test account's key died with the run.
// KEY_OUT=<file> keeps the new account's passkey (testnet only) so a failed run can be cleaned up afterwards.
const keyOut = process.env.KEY_OUT;
let PAGE = null;
(async () => {
  const b = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined, args: process.env.LOCAL_APP ? ["--disable-web-security"] : [] });
  const page = await (await b.newContext({ viewport: { width: 1280, height: 900 } })).newPage(); PAGE = page;
  const errs = []; page.on("pageerror", (e) => errs.push(e.message));
  let n = 0; const t0 = Date.now();
  const log = (...a) => console.log(`${((Date.now() - t0) / 1000).toFixed(0)}s`, ...a);
  const shot = async (l) => { if (shots) { await page.waitForTimeout(900); await page.screenshot({ path: `${shots}/${String(++n).padStart(2, "0")}-${l}.png`, fullPage: true }); } };
  const go = async (p) => { await page.goto(new URL("/app" + p, APP).href); };
  await go(""); await page.waitForSelector('[data-way="platform"]', { timeout: 60000 }); const vp = await virtualPasskey(page, null);
  await page.click('[data-way="platform"]'); await page.waitForSelector('[data-act="skip-onboarding"]', { timeout: 120000 }); await page.click('[data-act="skip-onboarding"]');
  if (keyOut) {
    const { credentials } = await vp.cdp.send("WebAuthn.getCredentials", { authenticatorId: vp.authenticatorId });
    const account = await page.evaluate(() => Object.keys(localStorage).map((k) => k.match(/C[A-Z2-7]{55}/)?.[0]).find(Boolean) || "");
    fs.writeFileSync(keyOut, JSON.stringify({ network: "testnet", account, privateKey: credentials[0]?.privateKey, at: new Date().toISOString() }));
    log("kept the test account's passkey in", keyOut, "for", account);
  }
  await go("/borrow"); await page.waitForSelector('[data-borrow="no-basket"]', { timeout: 60000 }); log("no basket:", await text(page, '[data-borrow="no-basket"]')); await shot("no-basket");
  await go(""); await page.waitForSelector('[data-act="home-faucet"]', { timeout: 60000 }); await page.click('[data-act="home-faucet"]'); await page.waitForSelector(".c-note-ok", { timeout: 90000 });
  await go("/vault/" + cfg.contracts.vault_treasury); await page.waitForSelector("#dep", { timeout: 60000 }); await page.waitForTimeout(2500);
  await page.fill("#dep", "100"); await page.click('[data-act="deposit"]'); await page.waitForSelector(".c-note-ok", { timeout: 120000 }); log("deposited $100");
  await page.waitForSelector('[data-act="borrow-here"]', { timeout: 60000 }); await page.click('[data-act="borrow-here"]');
  await page.waitForSelector("#borrow-amount", { timeout: 60000 }); await page.waitForTimeout(1200);
  const half = await page.inputValue("#borrow-amount"); log("offer:", await text(page, "[data-most]"), "| preselected", half); log("lines:", await text(page, ".c-blines"), "| by the button:", await text(page, "[data-risk]")); await shot("offer");
  await page.fill("#borrow-amount", "99"); if (!(await page.isDisabled('[data-act="borrow"]'))) throw new Error("over the limit was allowed");
  await page.fill("#borrow-amount", half); await page.click('[data-act="borrow"]'); await page.waitForSelector('[data-borrow="loan"]', { timeout: 120000 });
  log("borrowed:", await text(page, "[data-flash]")); log("loan:", await text(page, '[data-borrow="loan"] .c-stats')); await shot("loan");
  await go(""); await page.waitForSelector("[data-loan]", { timeout: 60000 }); log("home:", await text(page, "[data-loan]"), "| baskets", await page.getAttribute("[data-total] .c-odo", "aria-label")); await shot("home");
  await page.click('[data-act="pay-back"]'); await page.waitForSelector('[data-tab="pay-some"]', { timeout: 60000 }); await page.click('[data-tab="pay-some"]');
  await page.fill("#repay-amount", "10"); await page.click('[data-act="repay-some"]'); await page.waitForFunction(() => /Paid \$10/.test(document.querySelector("[data-flash]")?.textContent || ""), null, { timeout: 120000 });
  await page.waitForTimeout(2500); await page.click('.c-move [role="tab"]:first-child'); await page.waitForSelector("[data-plan]", { timeout: 30000 }); log("short:", await text(page, "[data-plan]")); await shot("short");
  page.on("console", (m) => { if (m.type() === "error") errs.push("console: " + m.text().slice(0, 300)); });
  await page.click('[data-act="repay-all"]');
  try { await page.waitForFunction(() => /Paid in full/.test(document.querySelector("[data-flash]")?.textContent || ""), null, { timeout: 180000 }); }
  catch (e) {  // 21 Dec 2026: a repay-all that never reached the relayer; say what the screen showed
    const seen = await page.evaluate(() => [...document.querySelectorAll("[data-flash], .c-note-err, .c-note, [data-plan], [data-act=repay-all]")].map((x) => x.textContent.trim().slice(0, 200)));
    log("screen at timeout:", JSON.stringify(seen)); log("errors:", JSON.stringify(errs)); await shot("repay-timeout"); throw e;
  }
  log("closed:", await text(page, "[data-flash]")); 
  // the success message and the old loan must never be on screen together (seen live for 4.5 s on 19 Dec 2026)
  if (await page.$('[data-borrow="loan"]')) throw new Error("the old loan is still shown under \"Paid in full\"");
  await page.waitForSelector("#borrow-amount", { timeout: 90000 }); if (await page.$('[data-borrow="loan"]')) throw new Error("the loan is still open"); await shot("closed");
  await go(""); await page.waitForSelector("[data-total] .c-odo", { timeout: 60000 }); if (await page.$("[data-loan]")) throw new Error("Home still shows a loan"); log("home after:", await page.getAttribute("[data-total] .c-odo", "aria-label"));
  await page.setViewportSize({ width: 390, height: 844 }); await go("/borrow"); await page.waitForSelector("#borrow-amount", { timeout: 60000 }); await page.waitForTimeout(800);
  if (await page.evaluate(() => document.documentElement.scrollWidth > 391)) throw new Error("overflows on a phone"); await shot("phone");
  if (errs.length) throw new Error("page errors: " + errs.join(" | "));
  // Take the money back out: test Treasuries are scarce, and money left behind is what jammed this basket on 19 Dec 2026.
  await page.setViewportSize({ width: 1280, height: 900 }); await go("/vault/" + cfg.contracts.vault_treasury); await page.waitForSelector('[data-tab="withdraw"]', { timeout: 60000 }); await page.click('[data-tab="withdraw"]');
  await page.waitForSelector("[data-exit]", { timeout: 60000 }); log("can leave:", await text(page, "[data-exit]")); await page.click('[data-act="redeem-all"]'); await page.click('[data-act="redeem"]');
  await page.waitForFunction(() => /Withdrawn/.test(document.querySelector(".c-note-ok")?.textContent || ""), null, { timeout: 120000 }); log("took the money back out");
  console.log("BORROW PASS"); await b.close();
})().catch(async (e) => {
  console.error("FAIL:", e.message);
  if (PAGE && shots) await PAGE.screenshot({ path: `${shots}/zz-failed.png`, fullPage: true }).catch(() => {});
  process.exit(1);
});

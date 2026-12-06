/** Stella chat e2e on the real AI, engine and contracts: type in your own words,
 * reply to Stella, build, confirm every rule card, check Rule 10, sign with a real
 * passkey, engrave, land on the new basket. */
const { APP, launch, signedIn, text } = require("./lib.cjs");
const RULE10 = "This simulation uses historical data. Past performance does not predict future returns. This is not financial advice.";
(async () => {
  const { b, page, errs } = await launch();
  const account = await signedIn(page);
  console.log("ACCOUNT:", account);
  await page.goto(new URL("/app/new", APP).href);
  await page.waitForSelector(".c-bubble.stella", { timeout: 30000 });
  const type = async (t) => { await page.fill("[data-composer]", t); await page.click("[data-send]"); console.log("ME:", t); };
  await type("I run a small startup. Keep our 18 months of runway safe in dollars, at least 10% instantly available, and a little lending is fine. Please build it.");
  // Stella may ask one more thing; answer with the build shortcut until the basket appears.
  for (let i = 0; i < 4; i++) {
    const got = await Promise.race([
      page.waitForSelector(".c-basket-card", { timeout: 150000 }).then(() => "basket"),
      page.waitForSelector('[data-replies] button:text-is("Build it with what I\'ve said")', { timeout: 150000 }).then(() => "ask"),
    ]);
    if (got === "basket") break;
    console.log("STELLA ASKED:", (await page.$$eval(".c-bubble.stella", (n) => n[n.length - 1].innerText)));
    await page.click('[data-replies] button:text-is("Build it with what I\'ve said")');
  }
  for (let k = 0; k < 5; k++) {
    await page.waitForSelector('[data-replies] button:text-is("Confirm")', { timeout: 120000 });
    await page.click('[data-replies] button:text-is("Confirm")');
  }
  await page.waitForSelector('[data-replies] button:text-is("Sign and create my basket")', { timeout: 120000 });
  const disc = await text(page, "[data-disclaimer]");
  if (disc !== RULE10) throw new Error(`disclaimer differs: ${disc}`);
  const chips = await page.$$eval(".c-rule-chip.ok", (n) => n.length);
  if (chips !== 5) throw new Error(`expected 5 confirmed rules, saw ${chips}`);
  console.log("STELLA SAID:", (await page.$$eval(".c-bubble.stella", (n) => n.slice(0, 3).map((x) => x.innerText).join(" / "))).slice(0, 400));
  await page.click('[data-replies] button:text-is("Sign and create my basket")');
  await page.waitForURL(/\/vault\/C[A-Z2-7]{55}$/, { timeout: 240000 });
  await page.waitForSelector("[data-pos]", { timeout: 90000 });
  console.log("CREATED:", page.url());
  if (errs.length) throw new Error("page errors: " + errs.join(" | "));
  console.log("STELLA PASS"); await b.close();
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });

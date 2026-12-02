/** Stella e2e (redesign): a conversation that becomes a contract, on the real
 * engine and contracts - tap answers, Build it, confirm all five rules, check the
 * Rule 10 disclaimer, sign once (real passkey), engrave, land on the new basket. */
const { APP, launch, signedIn, text } = require("./lib.cjs");
const RULE10 = "This simulation uses historical data. Past performance does not predict future returns. This is not financial advice.";
(async () => {
  const { b, page, errs } = await launch();
  const account = await signedIn(page);
  console.log("ACCOUNT:", account);
  await page.goto(new URL("/new", APP).href);
  const reply = async (label) => {
    await page.waitForSelector(`[data-replies] button:text-is("${label}")`, { timeout: 180000 });
    await page.click(`[data-replies] button:text-is("${label}")`);
  };
  for (const a of ["Runway for my company", "Dollars only", "At least 10%", "Yes, a little", "Build it"]) await reply(a);
  for (let i = 0; i < 5; i++) await reply("Confirm");
  await page.waitForSelector('[data-replies] button:text-is("Sign and create my basket")', { timeout: 120000 });
  const disc = await text(page, "[data-disclaimer]");
  if (disc !== RULE10) throw new Error(`disclaimer differs: ${disc}`);
  const chips = await page.$$eval(".c-rule-chip.ok", (n) => n.length);
  if (chips !== 5) throw new Error(`expected 5 confirmed rules, saw ${chips}`);
  console.log("CONVERSATION:", (await text(page, ".c-thread")).slice(0, 220));
  await reply("Sign and create my basket");
  await page.waitForURL(/\/vault\/C[A-Z2-7]{55}$/, { timeout: 240000 });
  await page.waitForSelector("[data-pos]", { timeout: 90000 });
  console.log("CREATED:", page.url(), "|", await text(page, "h1"));
  if (errs.length) throw new Error("page errors: " + errs.join(" | "));
  console.log("STELLA PASS"); await b.close();
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });

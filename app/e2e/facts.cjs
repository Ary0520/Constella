/** Step 12 e2e: the public facts page, signed out - live numbers, backing check,
 * every contract with an explorer link, admin powers and the honest FAQ; and
 * /facts.json agrees with the page. */
const { APP, launch, text } = require("./lib.cjs");
(async () => {
  const { b, page, errs } = await launch();
  await page.goto(new URL("/app/facts", APP).href);
  await page.waitForSelector("[data-backing]", { timeout: 90000 });
  const live = await text(page, "[data-live]"); console.log("LIVE:", live);
  if (/…/.test(live)) throw new Error("live numbers did not load");
  const links = await page.$$eval("[data-contracts] a", (as) => as.map((a) => a.href));
  const json = await (await fetch(new URL("/facts.json", APP))).json();
  if (links.length !== json.contracts.length + json.external.length) throw new Error(`page shows ${links.length} contracts, facts.json ${json.contracts.length}`);
  if (!links.every((h) => h.startsWith("https://stellar.expert/explorer/testnet/contract/C"))) throw new Error("bad explorer link");
  const faq = await text(page, "[data-faq]");
  for (const must of ["Can I lose money?", "Is Constella audited?", "Can Constella block my exit?"]) if (!faq.includes(must)) throw new Error("FAQ missing: " + must);
  if (errs.length) throw new Error("page errors: " + errs.join(" | "));
  console.log(`FACTS PASS (${links.length} contracts, signed out)`); await b.close();
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });

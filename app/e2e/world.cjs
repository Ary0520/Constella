/** Step 20 proof on the hosted app, real everything, on stack 2: Stella chat -> a world basket (dollars, test gold, test
 * bitcoin) -> the past range and stress shown before signing -> passkey signature -> created on stack 2's factory -> test USDC
 * -> deposit $10 -> the keeper buys test gold within the basket's rules. */
const { APP, launch, signedIn, text } = require("./lib.cjs");
let P = null;
(async () => {
  const { b, page, errs } = await launch(); P = page;
  const account = await signedIn(page);
  console.log("ACCOUNT:", account);
  await page.goto(new URL("/app/new", APP).href);
  await page.waitForSelector(".c-bubble.stella:not(.c-typing)", { timeout: 30000 });
  await page.fill("[data-composer]", "Savings for the long run. Mostly dollars, 20% in gold and 10% in bitcoin, at least 20% instantly available. Please build it.");
  await page.click("[data-send]");
  for (let i = 0; i < 4; i++) {
    const got = await Promise.race([
      page.waitForSelector(".c-basket-card", { timeout: 150000 }).then(() => "basket"),
      page.waitForSelector('[data-replies] button:text-is("Build it with what I\'ve said")', { timeout: 150000 }).then(() => "ask"),
    ]);
    if (got === "basket") break;
    await page.click('[data-replies] button:text-is("Build it with what I\'ve said")');
  }
  const card = await text(page, ".c-basket-card");
  console.log("BASKET:", card.replace(/\s+/g, " ").slice(0, 300));
  if (!/Test gold/.test(card) || !/Test bitcoin/.test(card)) throw new Error("no test gold or bitcoin in the proposed basket");
  for (let k = 0; k < 5; k++) { await page.waitForSelector('[data-replies] button:text-is("Confirm")', { timeout: 120000 }); await page.click('[data-replies] button:text-is("Confirm")'); }
  await page.waitForSelector("[data-past]", { timeout: 120000 });
  console.log("PAST:", (await text(page, "[data-past]")).slice(0, 400));
  await page.waitForSelector('[data-replies] button:text-is("Sign and create my basket")', { timeout: 120000 });
  await page.click('[data-replies] button:text-is("Sign and create my basket")');
  await page.waitForURL(/\/vault\/C[A-Z2-7]{55}$/, { timeout: 240000 });
  const vault = page.url().split("/").pop();
  console.log("CREATED:", vault);
  await page.waitForSelector('[data-act="faucet"]', { timeout: 90000 });
  await page.click('[data-act="faucet"]');
  for (let i = 0; i < 40; i++) {
    await page.waitForTimeout(5000); await page.reload(); await page.waitForSelector("[data-usdc]", { timeout: 60000 });
    if ((await text(page, "[data-usdc]")) !== "You have $0.00") break;
  }
  await page.fill("#dep", "10"); await page.click('[data-act="deposit"]');
  await page.waitForSelector('[role="status"],[role="alert"]', { timeout: 180000 });
  const res = await text(page, '[role="status"],[role="alert"]');
  console.log("DEPOSIT:", res);
  if (await page.$('[role="alert"]')) throw new Error(res);
  const cfg = await (await fetch(new URL("/config.json", APP))).json();
  console.log("STACK:", cfg.new_basket_stack, "factory 2:", cfg.contracts.s2_vault_factory);
  // The keeper runs every 2 minutes; wait for it to buy test gold.
  for (let i = 0; i < 60; i++) {
    // Wait for real data: the loading skeleton reuses .c-hold (3 Dec: the first run read empty skeleton rows).
    await page.reload(); await page.waitForSelector("[data-pos]", { timeout: 60000 }); await page.waitForTimeout(1500);
    const rows = await page.$$eval(".c-hold", (n) => n.map((x) => x.innerText.replace(/\s+/g, " ")));
    const t = rows.find((r) => /Test gold/.test(r)) || "";
    if (/\$[1-9]|\$0\.[1-9]/.test(t.split("target")[0])) { console.log("HOLDINGS:", rows.join(" || ")); console.log("WORLD PASS", vault); await b.close(); return; }
    await page.waitForTimeout(20000);
  }
  throw new Error("the keeper did not buy test gold within 20 minutes");
})().catch(async (e) => {
  console.error("FAIL:", e.message.split("\n")[0]);
  if (P) console.error("LAST BUBBLES:", JSON.stringify(await P.$$eval(".c-bubble", (n) => n.slice(-4).map((x) => x.innerText.slice(0, 300))).catch(() => [])));
  process.exit(1);
});

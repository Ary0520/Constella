/** Visual check of Stella mid-conversation: node e2e/stella-shot.cjs OUT_PREFIX */
const { APP, launch, signedIn } = require("./lib.cjs");
(async () => {
  const out = process.argv[2];
  const { b, page } = await launch();
  await signedIn(page);
  for (const [w, h, tag] of [[1440, 960, "desk"], [390, 860, "phone"]]) {
    await page.setViewportSize({ width: w, height: h });
    await page.goto(new URL("/new", APP).href);
    const reply = async (l) => { await page.waitForSelector(`[data-replies] button:text-is("${l}")`, { timeout: 180000 }); await page.click(`[data-replies] button:text-is("${l}")`); };
    for (const a of ["Runway for my company", "A third in euro", "At least 10%", "Yes, a little", "Build it", "Confirm", "Confirm"]) await reply(a);
    await page.waitForTimeout(2500);
    const cdp = await page.context().newCDPSession(page);
    const { data } = await cdp.send("Page.captureScreenshot", { format: "png" });
    require("fs").writeFileSync(`${out}-${tag}.png`, Buffer.from(data, "base64"));
  }
  console.log("shots ok"); await b.close();
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });

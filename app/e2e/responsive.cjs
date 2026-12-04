/** Responsive audit of every app screen: node e2e/responsive.cjs [OUT_PREFIX]
 * Signs in once with a virtual passkey, then for each width lists elements that stick out past the screen. */
process.env.KEEP_ONBOARDING = "";
const fs = require("fs");
const { APP, launch, signedIn } = require("./lib.cjs");
(async () => {
  const out = process.argv[2];
  const { b, page } = await launch();
  await signedIn(page);
  const cfg = await (await fetch(new URL("/config.json", APP))).json();
  const routes = [["home", "/app", "[data-basket]"], ["stella", "/app/new", ".c-bubble.stella"], ["vault", `/app/vault/${cfg.contracts.vault}`, "[data-pos]"],
    ["passport", "/app/passport", "[data-passport]"], ["bring", "/app/bring", ".c-journey"], ["assets", "/app/assets", ".c-table tbody tr"],
    ["facts", "/app/facts", ".c-head2"], ["account", "/app/account", ".c-head2"]];
  let bad = 0;
  for (const w of [360, 390, 768]) {
    await page.setViewportSize({ width: w, height: w < 600 ? 844 : 1024 });
    for (const [n, path, sel] of routes) {
      await page.goto(new URL(path, APP).href); await page.waitForSelector(sel, { timeout: 90000 }); await page.waitForTimeout(1200);
      const r = await page.evaluate(() => {
        const W = document.documentElement.clientWidth, o = [];
        for (const e of document.querySelectorAll("body *")) { const q = e.getBoundingClientRect(); if (!q.width || !q.height) continue;
          let clipped = false; for (let p = e.parentElement; p; p = p.parentElement) { const cs = getComputedStyle(p); if (/(auto|scroll|hidden)/.test(cs.overflowX)) { const pr = p.getBoundingClientRect(); if (pr.right <= W + 1 && pr.left >= -1) { clipped = true; break; } } }
          if (!clipped && (q.right > W + 2 || q.left < -2)) o.push(`${e.tagName.toLowerCase()}.${String(e.className).split(" ")[0]} R${Math.round(q.right)} "${(e.textContent || "").trim().slice(0, 28)}"`); }
        return { sw: document.documentElement.scrollWidth, W, o: o.slice(0, 8), n: o.length };
      });
      if (r.n || r.sw > r.W) bad++;
      console.log(`${w}px ${n.padEnd(9)} scrollWidth ${r.sw}/${r.W} ${r.n ? r.n + " outside: " + r.o.join(" | ") : "ok"}`);
      if (out) { const { data } = await (await page.context().newCDPSession(page)).send("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(`${out}-${w}-${n}.png`, Buffer.from(data, "base64")); }
    }
  }
  console.log(bad ? `RESPONSIVE: ${bad} screen(s) need work` : "RESPONSIVE PASS"); await b.close();
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });

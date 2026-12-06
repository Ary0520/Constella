/** Records the live product demo (US Treasuries via Etherfuse USTRY) and writes keep-segments for editing.
 * node e2e/demo-video.cjs OUT_DIR    -> OUT_DIR/raw.webm + OUT_DIR/segments.json */
const fs = require("fs"); const path = require("path");
const { chromium } = require("playwright");
const { APP, newKey, createAccount, virtualPasskey } = require("./lib.cjs");
const PROOF = "CBDFNYGHHU5EOIXUVEKRDKOMO3S5ZVPMOOIAVB5GUCAWPU5CHPTXU34V";
(async () => {
  const out = process.argv[2]; fs.mkdirSync(out, { recursive: true });
  const { privateKey, pub } = newKey(); const account = createAccount(pub);   // account exists before recording starts
  const b = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
  const ctx = await b.newContext({ viewport: { width: 1280, height: 800 }, recordVideo: { dir: out, size: { width: 1280, height: 800 } } });
  const t0 = Date.now(); const segs = []; let open = null;
  const keep = () => { if (open === null) open = (Date.now() - t0) / 1000; };
  const cut = () => { if (open !== null) { segs.push([open, (Date.now() - t0) / 1000]); open = null; } };
  const p = await ctx.newPage(); const pause = (ms) => p.waitForTimeout(ms);
  const card = (title, sub) => p.setContent(`<html><body style="margin:0;height:100vh;display:grid;place-items:center;background:linear-gradient(160deg,#F1EEFD,#D9D1F7);font-family:system-ui,-apple-system,Segoe UI,sans-serif;color:#14121C"><div style="text-align:center;max-width:900px;padding:40px"><div style="font-size:54px;font-weight:600;letter-spacing:-.03em;line-height:1.1">${title}</div><div style="margin-top:22px;font-size:24px;color:#4B4860;line-height:1.45">${sub}</div></div></body></html>`);
  // 1. title
  await card("A basket holding real US&nbsp;Treasuries", "Constella on Stellar testnet · Etherfuse USTRY, priced from the bond’s own value");
  await pause(600); keep(); await pause(3200); cut();
  // 2. landing: hero, then the asset grid with USTRY live
  await p.goto(APP, { waitUntil: "load" }); await pause(2500); keep(); await pause(3000);
  await p.evaluate(() => { const h = [...document.querySelectorAll("h2")].find((x) => x.textContent.includes("Real assets")); scrollTo({ top: h.getBoundingClientRect().top + scrollY - 90, behavior: "smooth" }); });
  await pause(4200); cut();
  // 3. sign in with a passkey (virtual authenticator = the real WebAuthn path)
  await p.goto(new URL("/app", APP).href); await p.waitForSelector('[data-way="signin"]'); await virtualPasskey(p, privateKey);
  keep(); await pause(1500); await p.click('[data-way="signin"]'); cut();
  await p.waitForSelector(".c-top", { timeout: 120000 });
  const skip = await p.waitForSelector('[data-act="skip-onboarding"]', { timeout: 8000 }).catch(() => null); if (skip) await skip.click();
  await p.waitForSelector("[data-basket]", { timeout: 90000 }); await pause(800); keep(); await pause(2200); cut();
  // 4. Stella
  // the demo persona: someone with idle USDC who wants a steady return (so Stella's greeting fits the example)
  await p.evaluate((acct) => localStorage.setItem(`constella-profile:${acct}`, JSON.stringify({ name: "", who: "individual", country: "IN", experience: "some", goal: "savings" })), account);
  await p.goto(new URL("/app/new", APP).href); await p.waitForSelector(".c-bubble.stella:not(.c-typing)", { timeout: 60000 }); await pause(600);
  keep(); await pause(1200);
  await p.click("[data-composer]"); await p.keyboard.type("Put my idle USDC to work in US Treasuries and a little lending, but let me pull a quarter out any day. Please build it.", { delay: 28 });
  await pause(400); await p.click("[data-send]"); await pause(1800); cut();
  for (let i = 0; i < 4; i++) {
    const got = await Promise.race([p.waitForSelector(".c-basket-card", { timeout: 180000 }).then(() => "basket"),
      p.waitForSelector('[data-replies] button:text-is("Build it with what I\'ve said")', { timeout: 180000 }).then(() => "ask")]);
    if (got === "basket") break; await p.click('[data-replies] button:text-is("Build it with what I\'ve said")');
  }
  await pause(900);
  await p.evaluate(() => document.querySelector(".c-basket-card").scrollIntoView({ block: "center" }));
  keep(); await pause(5200); cut();
  // 5. confirm the rules, sign, engrave
  await p.waitForSelector('[data-replies] button:text-is("Confirm")', { timeout: 120000 }); await pause(500);
  keep();
  for (let k = 0; k < 5; k++) { await p.waitForSelector('[data-replies] button:text-is("Confirm")', { timeout: 120000 }); await pause(650); await p.click('[data-replies] button:text-is("Confirm")'); }
  cut();
  await p.waitForSelector('[data-replies] button:text-is("Sign and create my basket")', { timeout: 120000 }); await pause(700);
  keep(); await pause(2600); await p.click('[data-replies] button:text-is("Sign and create my basket")'); await pause(1500); cut();
  await p.waitForSelector(".c-engrave-coin.engraving", { timeout: 240000 }); keep();
  await p.waitForURL(/\/app\/vault\/C[A-Z2-7]{55}$/, { timeout: 240000 }); cut();
  // show the new basket only once its real holdings have loaded (not the skeleton)
  await p.waitForFunction(() => [...document.querySelectorAll(".c-hold b.num")].some((e) => /%/.test(e.textContent)), null, { timeout: 90000 });
  await pause(600); keep(); await pause(3000); cut();
  // 6. proof: a funded basket where the keeper bought USTRY inside its band
  await card("Funded with $10, rebalanced by the keeper", "It bought real testnet USTRY within the basket’s signed rules");
  await pause(500); keep(); await pause(2800); cut();
  await p.goto(new URL(`/app/vault/${PROOF}`, APP).href); await p.waitForSelector("[data-pos]", { timeout: 90000 }); await pause(1500);
  await p.waitForFunction(() => [...document.querySelectorAll(".c-hold")].some((e) => /US Treasuries/.test(e.textContent) && /\$[1-9]/.test(e.textContent)), null, { timeout: 90000 });
  await p.evaluate(() => { const r = [...document.querySelectorAll(".c-hold")].find((e) => /US Treasuries/.test(e.textContent)); scrollTo({ top: r.getBoundingClientRect().top + scrollY - 260 }); }); await pause(1200);
  keep(); await pause(5500); cut();
  // 7. close
  await card("Constella", "Thesis-driven baskets of real-world assets on Stellar · constella-app-rho.vercel.app<br><span style=\"font-size:18px\">Testnet · not audited yet · not financial advice</span>");
  await pause(500); keep(); await pause(3500); cut();
  const video = p.video(); await ctx.close(); await b.close();
  fs.renameSync(await video.path(), path.join(out, "raw.webm"));
  fs.writeFileSync(path.join(out, "segments.json"), JSON.stringify(segs));
  console.log("segments:", segs.length, "kept seconds:", segs.reduce((n, [a, z]) => n + z - a, 0).toFixed(1));
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });

/** Images for the Constella X account (profile picture, banner, post cards), drawn in the landing page's style.
 * Regenerate after a wording change:  NODE_PATH=app/node_modules node docs/media/x/make-images.cjs
 * (PW_CHROMIUM may point at a local chromium). Writes PNGs next to this file. */
const path = require("path");
const { chromium } = require("playwright");

const OUT = __dirname;
const INK = "#14121C", GREY = "#8E8A9E", BODY = "#4B4860";
const MARK = (fill) => `<svg viewBox="0 0 94 94" xmlns="http://www.w3.org/2000/svg"><g fill="${fill}"><path d="M11.75 11.75H57.2812V20.5625H66.0938V27.9062H27.9062V52.875H19.0938V61.6875H11.75V11.75Z"/><path d="M61.6875 11.75H82.25V57.2812H73.4375V66.0938H66.0938V32.3125H70.5V16.1562H61.6875V11.75Z"/><path d="M82.25 61.6875V82.25H11.75V66.0938H23.5V57.2812H27.9062V66.0938H61.6875V70.5H77.8438V61.6875H82.25Z"/></g></svg>`;
const FONTS = `<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600&family=Geist+Mono:wght@400;500&display=swap" rel="stylesheet">`;
const BASE = `*{margin:0;box-sizing:border-box}body{font-family:"Plus Jakarta Sans",system-ui,sans-serif;color:${INK};-webkit-font-smoothing:antialiased;letter-spacing:-.01em}
.mono{font-family:"Geist Mono",monospace;text-transform:uppercase;letter-spacing:.08em}
.bg{background:radial-gradient(circle at 78% 42%,rgba(255,255,255,.85),rgba(255,255,255,0) 38%),linear-gradient(160deg,#F1EEFD 0%,#E6E0FB 55%,#D6CCF6 100%)}
.chip{display:inline-flex;align-items:center;gap:10px;background:rgba(255,255,255,.7);border:1px solid rgba(20,18,28,.08);border-radius:999px;padding:9px 18px;color:${BODY}}
.dot{width:9px;height:9px;border-radius:50%;background:#2FBF71}
.coin{position:absolute;border-radius:50%;background:radial-gradient(circle at 32% 28%,#FFFFFF 0%,#E9E3FF 28%,#C8B9F6 70%,#A693EC 100%);
  box-shadow:0 30px 80px rgba(80,56,180,.28),inset 0 -10px 30px rgba(70,40,170,.25),inset 0 8px 18px rgba(255,255,255,.9);display:grid;place-items:center}
.coin::after{content:"";position:absolute;inset:7%;border-radius:50%;border:2px solid rgba(60,40,150,.18)}
.coin svg{width:38%;height:38%;filter:drop-shadow(0 2px 0 rgba(255,255,255,.7))}
.foot{position:absolute;display:flex;align-items:center;gap:12px;color:${BODY};font-size:20px;font-weight:500}
.foot svg{width:30px;height:30px}`;

const pages = {
  "pfp.png": [400, 400, `<div style="width:400px;height:400px;background:${INK};display:grid;place-items:center">
    <div style="width:190px;height:190px">${MARK("#FFFFFF")}</div></div>`],

  "banner.png": [1500, 500, `<div class="bg" style="position:relative;width:1500px;height:500px;overflow:hidden">
    <div class="coin" style="width:330px;height:330px;left:1060px;top:70px">${MARK(INK)}</div>
    <div style="position:absolute;left:110px;top:70px;width:820px">
      <div class="chip mono" style="font-size:15px"><span class="dot"></span>Building on Stellar · live on testnet</div>
      <div style="margin-top:26px;font-size:74px;font-weight:600;letter-spacing:-.045em;line-height:1.02">Your thesis.<br><span style="color:${GREY}">One token.</span></div>
      <div style="margin-top:22px;font-size:24px;line-height:1.4;color:${BODY};width:760px">Baskets of real-world assets, with limits the contract enforces. Borrow against yours instead of selling.</div>
    </div></div>`],

  "d6-the-maths.png": [1200, 675, `<div class="bg" style="position:relative;width:1200px;height:675px;padding:70px 80px">
    <div class="chip mono" style="font-size:14px">We did the maths on our own pitch</div>
    <div style="margin-top:28px;font-size:56px;font-weight:600;letter-spacing:-.04em">$1,000 for a year</div>
    <div style="margin-top:44px;display:grid;grid-template-columns:330px 1fr;row-gap:30px;align-items:center;font-size:24px;color:${BODY};white-space:nowrap">
      <div>Our default basket*</div>
      <div style="display:flex;align-items:center;gap:18px"><div style="height:46px;width:${Math.round(480 * 8 / 36)}px;border-radius:12px;background:#B9A9F2"></div><b style="color:${INK};font-size:34px">about $8</b></div>
      <div>The Treasury token alone</div>
      <div style="display:flex;align-items:center;gap:18px"><div style="height:46px;width:480px;border-radius:12px;background:${INK}"></div><b style="color:${INK};font-size:34px">about $36</b></div>
    </div>
    <div style="margin-top:52px;font-size:17px;line-height:1.5;color:${GREY};width:1000px">* 60% dollars, 15% lending (about 0% on testnet), 25% Treasuries, after our 10% fee. The Treasury token grew at 3.6% a year
      between 3 and 20 Dec 2026. Past figures we computed, not a forecast.</div>
    <div class="foot" style="right:80px;top:76px">${MARK(INK)}Constella</div></div>`],

  "d7-stellar-pieces.png": [1200, 675, `<div class="bg" style="position:relative;width:1200px;height:675px;padding:64px 80px">
    <div class="chip mono" style="font-size:14px">Under our testnet app</div>
    <div style="margin-top:24px;font-size:48px;font-weight:600;letter-spacing:-.04em">What one small team can build on Stellar</div>
    <div style="margin-top:36px;display:grid;grid-template-columns:400px 1fr;row-gap:20px;font-size:23px">
      ${[["Passkey accounts", "sign up with a fingerprint, no seed phrase"],
         ["Sponsored fees", "people pay no network fees"],
         ["Soroban contracts", "your limits, checked on every trade"],
         ["Blend v2 lending code", "borrow against a basket"],
         ["Soroswap", "our bot's trades on testnet"],
         ["Etherfuse USTRY", "the Treasury token we model (test version, live price)"]]
        .map(([a, b]) => `<div style="font-weight:600">${a}</div><div style="color:${BODY}">${b}</div>`).join("")}
    </div>
    <div style="position:absolute;left:80px;bottom:52px;font-size:17px;color:${GREY}">Stellar testnet: test money, no real value. Not audited yet.</div>
    <div class="foot" style="right:80px;bottom:44px">${MARK(INK)}Constella</div></div>`],
};

(async () => {
  const b = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
  for (const [file, [w, h, body]] of Object.entries(pages)) {
    const p = await b.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 2 });
    await p.setContent(`<!doctype html><html><head>${FONTS}<style>${BASE}</style></head><body>${body}</body></html>`, { waitUntil: "networkidle" });
    await p.evaluate(() => document.fonts.ready);
    await p.screenshot({ path: path.join(OUT, file), clip: { x: 0, y: 0, width: w, height: h } });
    await p.close();
    console.log("wrote", file);
  }
  await b.close();
})().catch((e) => { console.error(e.message); process.exit(1); });

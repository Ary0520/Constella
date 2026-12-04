/** Step 11 e2e: bring USDC from Base Sepolia into a Constella passkey account
 * through the app's own screen. A test EIP-1193 wallet is injected into the
 * page, backed by the testnet-only key ~/.config/constella/testnet/evm_bridge_key.json
 * (the owner funds it from faucets); every other line is the app's code.
 * AMOUNT (default 1), FAST=0 for a standard transfer. */
const fs = require("node:fs");
const { APP, launch, signedIn, text } = require("./lib.cjs");
(async () => {
  const { createWalletClient, createPublicClient, http } = await import("viem");
  const { privateKeyToAccount } = await import("viem/accounts");
  const { baseSepolia } = await import("viem/chains");
  const key = JSON.parse(fs.readFileSync(`${process.env.HOME}/.config/constella/testnet/evm_bridge_key.json`, "utf8"));
  const pk = key.private_key.startsWith("0x") ? key.private_key : "0x" + key.private_key;
  const account = privateKeyToAccount(pk);
  const wallet = createWalletClient({ account, chain: baseSepolia, transport: http() });
  const pub = createPublicClient({ chain: baseSepolia, transport: http() });

  const { b, page, errs } = await launch();
  await page.exposeFunction("__evm", async (method, params) => {
    if (method === "eth_requestAccounts" || method === "eth_accounts") return [account.address];
    if (method === "eth_chainId") return "0x" + baseSepolia.id.toString(16);
    if (method === "wallet_switchEthereumChain" || method === "wallet_addEthereumChain") return null;
    if (method === "eth_sendTransaction") {
      const t = params[0];
      return wallet.sendTransaction({ to: t.to, data: t.data, value: t.value ? BigInt(t.value) : 0n });
    }
    return pub.request({ method, params });
  });
  await page.addInitScript(() => {
    window.ethereum = { isMetaMask: true, request: ({ method, params }) => window.__evm(method, params || []), on() {}, removeListener() {} };
  });
  const me = await signedIn(page);
  console.log("CONSTELLA ACCOUNT:", me, "| EVM:", account.address);
  const cfg = await (await fetch(new URL("/config.json", APP))).json();
  // From a basket's page: "Bring USDC into this basket" (pre-selects it).
  await page.goto(new URL(`/app/vault/${cfg.contracts.vault}`, APP).href); await page.click('[data-act="bring-here"]');
  await page.waitForSelector('[data-act="connect-evm"]'); await page.click('[data-act="connect-evm"]');
  await page.waitForSelector("#amt", { timeout: 60000 });
  console.log("WALLET:", (await text(page, ".c-card")).slice(0, 160));
  await page.fill("#amt", process.env.AMOUNT || "1");
  if (process.env.FAST === "0") await page.click("text=Standard");
  await page.click('[data-act="bring"]');
  if (process.env.RESUME === "1") {
    // Close the page while Circle is confirming; reopening must finish (deposit included).
    await page.waitForFunction(() => /Circle confirms[^]*now/.test(document.querySelector("[data-steps]")?.textContent || ""), null, { timeout: 120000 });
    await page.goto(new URL("/app/bring", APP).href);
    await page.waitForFunction(() => /started earlier/.test(document.body.textContent) || document.querySelector('[role="status"]'), null, { timeout: 60000 });
    console.log("RESUMED AFTER RELOAD");
  }
  await page.waitForSelector('[role="status"], [role="alert"]', { timeout: 45 * 60_000 });
  const out = await text(page, '[role="status"], [role="alert"]');
  console.log("RESULT:", out);
  if (await page.$('[role="alert"]')) throw new Error(out);
  if (!/is now in/.test(out)) throw new Error("not deposited into the basket: " + out);
  await page.click("text=/^Open /"); await page.waitForSelector("[data-pos]", { timeout: 60000 });
  const pos = await text(page, "[data-pos]"); console.log("POSITION IN BASKET:", pos);
  if (/^\$0\.00$/.test(pos)) throw new Error("basket position is still zero");
  if (errs.length) throw new Error("page errors: " + errs.join(" | "));
  console.log("BRIDGE BROWSER PASS"); await b.close();
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });

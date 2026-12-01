/** Step 11: bring USDC from another chain (Circle CCTP V2) straight into a
 * basket. The user signs approve + burn in their EVM wallet (paying that
 * chain's gas); our relayer completes the mint on Stellar (no XLM); then one
 * passkey confirmation deposits exactly what arrived into the chosen basket.
 * A transfer in flight is remembered, so closing the page loses nothing. */
import { useEffect, useRef, useState } from "react";
import { createPublicClient, createWalletClient, custom, http, type Hex } from "viem";
import { baseSepolia, sepolia } from "viem/chains";
import { browserStore } from "../core/accounts";
import { sv } from "../core/chain";
import { approveCall, burnCall, CCTP, ERC20_ABI, fastFee, pendingBridge, toBurnUnits, type Source } from "../core/cctp";
import { formatUnits, listBaskets } from "../core/vaults";
import { navigate } from "../router";
import { useSession } from "../session";
import { useAction, useAsync } from "../ui/hooks";
import { Badge } from "../ui/kit";
import { Page } from "../ui/Shell";
import { userAddress } from "./Portfolio";

const CHAINS = { "base-sepolia": baseSepolia, "ethereum-sepolia": sepolia } as const;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
type Step = "idle" | "approve" | "burn" | "circle" | "deposit" | "done";

export function Bring() {
  const { chain, identity, actor } = useSession();
  const me = userAddress(identity);
  const eth = (globalThis as any).ethereum;
  const store = useRef(pendingBridge(browserStore())).current;
  const resumed = useRef(store.load());
  const pre = new URLSearchParams(location.search).get("basket");
  const [source, setSource] = useState<Source>(resumed.current?.source ?? "base-sepolia");
  const [basket, setBasket] = useState<string>(resumed.current?.basket ?? pre ?? "");
  const [amount, setAmount] = useState("");
  const [fast, setFast] = useState(true);
  const [evm, setEvm] = useState<{ address: Hex; usdc: bigint } | null>(null);
  const [step, setStep] = useState<Step>("idle");
  const [burnTx, setBurnTx] = useState<string | null>(resumed.current?.tx ?? null);
  const [arrived, setArrived] = useState<bigint | null>(null);
  const [deposited, setDeposited] = useState(false);
  const act = useAction();
  const src = CCTP.evm[source];
  const baskets = useAsync(async () => Promise.all((await listBaskets(chain, me)).map(async (b) => ({
    ...b, name: String(await chain.view(b.address, "name").catch(() => b.address.slice(0, 8))) }))), [me]);
  const basketName = baskets.data?.find((b) => b.address === basket)?.name ?? "the basket";

  /** Relayer completes the mint on Stellar; then the deposit (one confirmation). */
  async function finish(tx: string, srcKey: Source, into: string) {
    setStep("circle");
    let out: any = null;
    for (let i = 0; i < 180; i++) { // up to ~45 min (standard transfers wait for finality)
      out = await chain.relayer("/bridge/complete", { source_domain: CCTP.evm[srcKey].domain, tx_hash: tx });
      if (out.status === "done") break;
      await sleep(15000);
    }
    if (out?.status !== "done") throw new Error("Still waiting for Circle. Your USDC is safe; reopen this page later and it will finish.");
    const got = BigInt(out.stellar_amount);
    setArrived(got);
    if (into) {
      setStep("deposit");
      await actor().call(into, "deposit", [sv.i128(got), sv.addr(me), sv.addr(me), sv.addr(me)]);
      setDeposited(true);
    }
    store.clear();
    setStep("done");
  }

  // Resume a transfer this browser started earlier (page closed mid-way).
  useEffect(() => {
    const p = resumed.current;
    if (p && p.owner === me) act.run("resume", () => finish(p.tx, p.source, p.basket ?? ""));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const connect = () => act.run("connect", async () => {
    if (!eth) throw new Error("No EVM wallet found in this browser. Install MetaMask, Rabby or Coinbase Wallet, then reload.");
    const w = createWalletClient({ chain: CHAINS[source], transport: custom(eth) });
    const [address] = await w.requestAddresses();
    await w.switchChain({ id: CHAINS[source].id }).catch(() => w.addChain({ chain: CHAINS[source] }));
    const pub = createPublicClient({ chain: CHAINS[source], transport: http() });
    const usdc = await pub.readContract({ address: src.usdc as Hex, abi: ERC20_ABI, functionName: "balanceOf", args: [address] });
    setEvm({ address, usdc });
  });

  const send = () => act.run("send", async () => {
    if (!evm) throw new Error("Connect your wallet first.");
    const units = toBurnUnits(amount);
    if (units > evm.usdc) throw new Error(`Your wallet has ${Number(evm.usdc) / 1e6} USDC on ${src.name}.`);
    const maxFee = fast ? await fastFee(source, units) : 0n;
    const w = createWalletClient({ account: evm.address, chain: CHAINS[source], transport: custom(eth) });
    const pub = createPublicClient({ chain: CHAINS[source], transport: http() });
    const allowance = await pub.readContract({ address: src.usdc as Hex, abi: ERC20_ABI, functionName: "allowance", args: [evm.address, src.tokenMessenger as Hex] });
    if (allowance < units) {
      setStep("approve");
      const a = approveCall(source, units);
      await pub.waitForTransactionReceipt({ hash: await w.sendTransaction({ to: a.to, data: a.data }) });
    }
    setStep("burn");
    const b = burnCall({ source, amount: units, recipient: me, fast, maxFee });
    const hash = await w.sendTransaction({ to: b.to, data: b.data });
    setBurnTx(hash);
    store.save({ source, tx: hash, owner: me, ...(basket ? { basket } : {}) }); // survives closing the page
    const rec = await pub.waitForTransactionReceipt({ hash });
    if (rec.status !== "success") { store.clear(); throw new Error("The transfer failed on " + src.name + ". Nothing left your wallet."); }
    await finish(hash, source, basket);
  });

  const steps: [Step, string][] = [["approve", "Allow the transfer"], ["burn", "Send from your wallet"],
    ["circle", "Circle confirms, we deliver on Stellar"], ...(basket ? [["deposit", `Put it into ${basketName} (confirm with your passkey)`] as [Step, string]] : []),
    ["done", "Done"]];
  const idx = steps.findIndex(([s]) => s === step);
  const busy = !!act.busy || (step !== "idle" && step !== "done");
  return (
    <Page title="Bring USDC from another chain" sub="Move USDC you hold on Base or Ethereum into Constella, straight into a basket. Circle moves it natively (burned there, minted here), no wrapped tokens.">
      <section className="c-card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div className="c-row">
          <div className="c-field" style={{ maxWidth: 240 }}><label htmlFor="src">From</label>
            <select id="src" className="c-input" value={source} disabled={busy || !!evm} onChange={(e) => setSource(e.target.value as Source)}>
              {(Object.keys(CCTP.evm) as Source[]).map((k) => <option key={k} value={k}>{CCTP.evm[k].name}</option>)}
            </select></div>
          <div className="c-field" style={{ maxWidth: 340 }}><label htmlFor="basket">Into</label>
            <select id="basket" className="c-input" value={basket} disabled={busy} onChange={(e) => setBasket(e.target.value)}>
              <option value="">My account (decide later)</option>
              {(baskets.data ?? []).map((b) => <option key={b.address} value={b.address}>{b.name}{b.shared ? " (shared)" : ""}</option>)}
            </select></div>
        </div>
        {!evm && !resumed.current ? (
          <div><button className="c-btn c-btn-dark" disabled={busy} onClick={connect} data-act="connect-evm">Connect your EVM wallet</button>
            <p className="small muted" style={{ marginTop: 8 }}>MetaMask, Rabby or Coinbase Wallet. You sign there and pay {src.name}'s gas; Constella pays everything on Stellar.</p></div>
        ) : evm ? (
          <>
            <p className="small">Wallet <span className="addr">{evm.address}</span> holds <b>{Number(evm.usdc) / 1e6} USDC</b> on {src.name}.</p>
            <div className="c-row">
              <div className="c-field" style={{ maxWidth: 220 }}><label htmlFor="amt">Amount (USDC)</label>
                <input id="amt" className="c-input num" inputMode="decimal" placeholder="25" value={amount} disabled={busy} onChange={(e) => setAmount(e.target.value)} /></div>
              <label className="c-check"><input type="radio" checked={fast} disabled={busy} onChange={() => setFast(true)} /> Fast (under a minute, small Circle fee)</label>
              <label className="c-check"><input type="radio" checked={!fast} disabled={busy} onChange={() => setFast(false)} /> Standard (free, about 15-20 minutes)</label>
            </div>
            <div><button className="c-btn c-btn-dark" disabled={busy || step === "done"} onClick={send} data-act="bring">
              {busy ? "In progress…" : basket ? `Bring it into ${basketName}` : "Bring it to Constella"}</button></div>
          </>
        ) : <div className="c-note">Finishing the transfer you started earlier…</div>}
        {step !== "idle" && (
          <ol className="c-list" data-steps>{steps.map(([s, label], i) => (
            <li key={s} style={{ color: i <= idx ? "var(--ink)" : "var(--muted)" }}>{label} {i < idx || step === "done" ? <Badge kind="live">done</Badge> : i === idx ? <Badge kind="soon">now</Badge> : null}</li>
          ))}</ol>
        )}
        {burnTx && <p className="small">Source transaction: <a className="addr" href={src.explorer + burnTx} target="_blank" rel="noreferrer">{burnTx.slice(0, 14)}…</a></p>}
        {step === "done" && arrived !== null && (
          <div className="c-note c-note-ok" role="status"><span><b>{formatUnits(arrived, 6)} USDC arrived</b>
            {deposited ? ` and is now in ${basketName}.` : " in your Constella account."}</span>
            {deposited ? <button className="c-btn c-btn-dark c-btn-sm" onClick={() => navigate(`/vault/${basket}`)}>Open {basketName}</button>
                       : <button className="c-btn c-btn-dark c-btn-sm" onClick={() => navigate("/")}>Put it in a basket</button>}</div>
        )}
        {act.error && <div className="c-note c-note-bad" role="alert">{act.error}{arrived !== null && " The USDC is in your account; deposit it from the basket's page."}</div>}
      </section>
      <p className="small muted">Testnet: Base Sepolia and Ethereum Sepolia. Only USDC moves this way (Circle's CCTP); other tokens would need a swap first.
        If the page closes mid-way your USDC is never lost: reopen this page in the same browser and it finishes, deposit included.</p>
    </Page>
  );
}

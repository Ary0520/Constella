/** Stella (owner, 2 Dec 2026): a real chat. The user types in their own words;
 * Stella (POST /chat) asks one question at a time and, when she knows enough,
 * writes a thesis sentence. The deterministic engine builds the basket from it;
 * every rule then arrives as a card to confirm or change (by typing), then the
 * stress test, then one signature that engraves the rules on the basket coin.
 * If chat is unavailable, the user's words go straight to the engine's reader. */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { createBasket, draftThesis } from "../core/basket";
import { assetName } from "../core/labels";
import { loadProfile, stellaOpening, type Profile } from "../core/profile";
import { BUILD_REQUEST, buildStage, differenceLines, fallbackThesis, pastLines, plainReason, ruleMessages, startersFor, stellaTurn, type ChatMsg, type RuleMessage } from "../core/stella";
import { newBasketStack } from "../core/stack";
import { draftOptions } from "../core/basket";
import { optionCard } from "../core/cards";
import { sv } from "../core/chain";
import type { Powers } from "../core/powers";
import { OptionsBlock, type Chip } from "../ui/cards/OptionCards";
import { navigate } from "../router";
import { useSession } from "../session";
import { Logo } from "../ui/kit";
import { Beads } from "../ui/v2";
import { userAddress } from "./Portfolio";

type Msg = { who: "stella" | "me"; body: ReactNode; key: string; card?: boolean };
type Action = { label: string; act: () => void; primary?: boolean };

const hours = (h: number) => (h >= 48 ? `${Math.round(h / 24)} days` : h >= 24 ? "a day" : h >= 1 ? `${Math.round(h)} hours` : "under an hour");
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export function Orb({ size = 36 }: { size?: number }) {
  return <span className="c-orb" style={{ width: size, height: size }} aria-hidden="true" />;
}

export function Stella() {
  const { cfg, chain, identity, actor } = useSession();
  const me = userAddress(identity);
  const profile = useRef<Profile | null>(loadProfile(me));
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [suggest, setSuggest] = useState<string[]>([]);
  const [actions, setActions] = useState<Action[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [rules, setRules] = useState<{ r: RuleMessage; ok: boolean }[]>([]);
  const [weights, setWeights] = useState<Record<string, number> | null>(null);
  const [engraving, setEngraving] = useState<null | "signing" | "engraving" | "done">(null);
  const transcript = useRef<ChatMsg[]>([]);
  const draft = useRef<any>(null);
  const thesis = useRef<string>("");
  const pendingRule = useRef<{ rs: RuleMessage[]; k: number } | null>(null);
  const thread = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const seq = useRef(0);

  useEffect(() => { thread.current?.scrollTo({ top: thread.current.scrollHeight, behavior: "smooth" }); }, [msgs, busy, actions, suggest]);

  const push = (m: Omit<Msg, "key">) => setMsgs((x) => [...x, { ...m, key: `k${seq.current++}` }]);
  const say = async (body: ReactNode, plain: string | null, opts: { pause?: number; card?: boolean } = {}) => {
    setBusy(""); await sleep(opts.pause ?? 500); setBusy(null);
    push({ who: "stella", body, card: opts.card });
    if (plain) transcript.current.push({ role: "stella", text: plain });
  };
  const context = () => (draft.current ? { thesis: thesis.current, rules: rules.map((x) => x.r.text) } : null);

  // ---------------------------------------------------------------- talking
  const send = async (raw: string) => {
    const t = raw.trim();
    if (!t || busy !== null || engraving) return;
    setText(""); setSuggest([]); setActions([]);
    push({ who: "me", body: t });
    transcript.current.push({ role: "user", text: t });
    setBusy("");
    const turn = await stellaTurn(cfg, transcript.current, profile.current, context());
    setBusy(null);
    if (!turn) {
      // Chat unavailable: the engine reads the user's own words (rule-based), nothing is guessed.
      if (!draft.current) {
        await say(<>I'm having trouble thinking right now, so I'll build from everything you've told me. You'll still confirm every rule.</>, null, { pause: 200 });
        return build(fallbackThesis(transcript.current));
      }
      await say(<>I can't chat right now. You can confirm the rules as they are, or start over.</>, null);
      return resumeRules();
    }
    await say(<>{turn.reply}</>, turn.reply, { pause: 150 });
    if (turn.ready && turn.thesis) return build(turn.thesis, turn.asked);
    setSuggest(turn.quick_replies);
    if (draft.current) resumeRules();
    else if (transcript.current.filter((m) => m.role === "user").length >= 2) setActions([{ label: "Build it with what I've said", act: () => send(BUILD_REQUEST) }]);
  };

  const build = async (sentence: string, asked?: Record<string, number>) => {
    if (newBasketStack(cfg) === 2) return buildOptions({ text: sentence }, asked);  // Stella v2: two options, chips, compare
    thesis.current = sentence;
    setRules([]); setWeights(null); pendingRule.current = null;
    const t0 = Date.now();
    setBusy(buildStage(0));
    const tick = setInterval(() => setBusy(buildStage((Date.now() - t0) / 1000)), 1000);
    try {
      draft.current = await draftThesis(cfg, sentence, me, { jurisdiction: profile.current?.country ?? "DE", asked });
    } catch (e: any) {
      clearInterval(tick); setBusy(null); draft.current = null;
      const reasons: string[] = e?.body?.reasons ?? [String(e?.message ?? e)];
      await say(<>I couldn't build that exactly as asked:<ul className="c-list">{reasons.map((r) => <li key={r}>{r}</li>)}</ul>Tell me what to change.</>,
        `I couldn't build that: ${reasons.join(" ")}`);
      input.current?.focus();
      return;
    }
    clearInterval(tick); setBusy(null);
    const d = draft.current;
    const w: Record<string, number> = d.allocation.weights_bps;
    setWeights(w);
    const held = Object.entries(w).filter(([, x]) => x > 0);
    await say(
      <div className="c-basket-card">
        <div className="c-basket-card-head"><span>Your basket</span><Logo label={false} /></div>
        {held.map(([a, x]) => (
          <div key={a} className="c-basket-row">
            <div><b>{assetName(a)}</b><small>{plainReason(a)}</small></div>
            <span className="num">{(x / 100).toFixed(1)}%</span>
            <Beads value={x} max={10000} cells={24} small />
          </div>
        ))}
      </div>,
      `Proposed basket: ${held.map(([a, x]) => `${assetName(a)} ${(x / 100).toFixed(1)}%`).join(", ")}.`, { pause: 250, card: true });
    await afterBasket(d);
  };

  // Stella v2 (S2V-5): the engine's two options from the person's own answers; chips edit those answers; choosing one continues
  // into the same flow as before (differences, the rules one at a time on that option's own draft, the checks, the signature).
  const answers = useRef<any>(null);
  const lastAsked = useRef<Record<string, number> | undefined>(undefined);
  const buildOptions = async (req: { text?: string; answers?: any; edit?: string }, asked?: Record<string, number>) => {
    if (req.text) thesis.current = req.text;
    if (asked) lastAsked.current = asked;
    setRules([]); setWeights(null); pendingRule.current = null; draft.current = null; setActions([]);
    const t0 = Date.now();
    setBusy(buildStage(0));
    const tick = setInterval(() => setBusy(buildStage((Date.now() - t0) / 1000)), 1000);
    let out: { options: any[]; chips: Chip[]; answers: any };
    try {
      out = await draftOptions(cfg, req, me, { jurisdiction: profile.current?.country ?? "DE", asked: lastAsked.current });
    } catch (e: any) {
      clearInterval(tick); setBusy(null);
      const reasons: string[] = e?.body?.reasons ?? [String(e?.body?.detail ?? e?.message ?? e)];
      await say(<>I couldn't build that exactly as asked:<ul className="c-list">{reasons.map((r) => <li key={r}>{r}</li>)}</ul>Tell me what to change.</>,
        `I couldn't build that: ${reasons.join(" ")}`);
      input.current?.focus();
      return;
    }
    answers.current = out.answers;
    const registry = cfg.contracts.s2_registry ?? cfg.contracts.registry;
    const assets = Array.from(new Set(out.options.flatMap((o) => Object.keys(o.allocation?.weights_bps ?? {}))));
    const powers: Record<string, Powers | null> = {};
    await Promise.all(assets.map(async (a) => {
      try { powers[a] = (await chain.view(registry, "get_issuer_powers", [sv.sym(a)])) ?? null; } catch { powers[a] = null; }
    }));
    let fee = 1000;
    try { fee = Number((await chain.view(cfg.contracts.s2_vault_factory ?? cfg.contracts.vault_factory, "get_settings")).default_fee_bps); } catch { /* default */ }
    clearInterval(tick); setBusy(null);
    const cards = out.options.map((o) => optionCard(o, powers, fee));
    const byId = Object.fromEntries(out.options.map((o) => [o.id, o]));
    await say(
      <OptionsBlock cards={cards} chips={out.chips}
        onChoose={(id) => choose(byId[id])}
        onChip={(id) => { push({ who: "me", body: out.chips.find((c) => c.id === id)?.label ?? id }); buildOptions({ answers: answers.current, edit: id }); }} />,
      `Options: ${cards.map((c) => `${c.title}: ${c.holdings.map((h) => `${h.name} ${h.pct.toFixed(1)}%`).join(", ")}`).join(" | ")}.`,
      { pause: 250, card: true });
    await say(<>{cards.length > 1 ? "Two ways to build it, from what you said. Choose one, compare them, or try a change below." : "Here's what I'd build from what you said. Choose it, or try a change below."} You can also just tell me what to change.</>,
      cards.length > 1 ? "Two options shown: choose one, compare, or change something." : "One option shown: choose it or change something.");
  };

  const choose = async (o: any) => {
    if (!o) return;
    push({ who: "me", body: `Choose: ${o.title}` });
    draft.current = o;  // this option's own draft and policy hash: the rules and the signature are for exactly this
    setWeights(o.allocation.weights_bps);
    await afterBasket(o);
  };

  const afterBasket = async (d: any) => {
    const diffs = differenceLines(d);
    if (diffs.length) {
      await say(<div data-differences>This isn't exactly what you asked for:
        <ul className="c-list">{diffs.map((x) => <li key={x.key}>You asked for <b>{x.said}</b>. This basket has <b>{x.got}</b>. <span className="muted">{x.why}</span></li>)}</ul></div>,
        `Differences: ${diffs.map((x) => `asked for ${x.said}, got ${x.got}`).join("; ")}.`);
    }
    await say(<>Here's what I'd build. Now the rules that protect it. I'll show them one at a time: confirm each, or tell me what to change.</>,
      "Now the rules, one at a time: confirm each or tell me what to change.");
    const rs = ruleMessages(d.bind_policy);
    setRules(rs.map((r) => ({ r, ok: false })));
    askRule(rs, 0);
  };

  const askRule = async (rs: RuleMessage[], k: number) => {
    if (k >= rs.length) { pendingRule.current = null; return review(); }
    pendingRule.current = { rs, k };
    const r = rs[k];
    await say(<div className="c-rule-card"><span className="c-rule-tag">Rule {k + 1} of {rs.length} · {r.title}</span><p>{r.text}</p></div>,
      `Rule ${k + 1}: ${r.text}`, { card: true });
    resumeRules();
  };
  const resumeRules = () => {
    const p = pendingRule.current;
    if (!p) return;
    setActions([
      { label: "Confirm", primary: true, act: () => {
        setActions([]); push({ who: "me", body: "Confirm" });
        setRules((x) => x.map((y, j) => (j === p.k ? { ...y, ok: true } : y)));
        askRule(p.rs, p.k + 1);
      } },
      { label: "Change it", act: async () => {
        setActions([]); push({ who: "me", body: "Change it" });
        await say(<>Sure. Tell me what you'd like instead, in your own words. For example: <i>"at least 30% instantly available"</i> or <i>"no single asset above 30%"</i>.</>, null);
        input.current?.focus();
      } },
    ]);
  };

  const review = async () => {
    const s = draft.current.simulation;
    await say(<>Before any money moves, here's how it holds up when things go wrong:
      <ul className="c-list">
        <li><b>Worst case, a full exit could take {hours(s.worst_case_exit_hours)}</b> ({s.worst_case_scenario}). Normally: {hours(s.normal_exit_hours)}.</li>
        <li>If a stablecoin lost its peg: {s.depeg_stress.description}</li>
        <li>If an issuer froze: {s.issuer_freeze_stress.description}</li>
      </ul>
      <small className="muted" data-disclaimer>{s.disclaimer}</small></>, "Stress test shown.", { pause: 300 });
    // Step 20 P2-F: how a mix like this did in the past (hypothetical, never a forecast), and a harsher stress.
    const past = pastLines(draft.current.history);
    if (past) {
      await say(<div data-past><b>And how a mix like this did in the past.</b> {past.headline}
        <ul className="c-list">
          {past.best && <li>{past.best}</li>}
          {past.worst && <li>{past.worst}</li>}
          {past.stress && <li>{past.stress}</li>}
          {past.missing && <li>{past.missing}</li>}
        </ul>
        <small className="muted">{past.note} {past.sources}</small></div>,
        [past.best, past.worst, past.stress, past.missing].filter(Boolean).join(" "), { pause: 300 });
    }
    await say(<>That's everything. When you sign, these rules are engraved on your basket and code enforces them on every trade, not me. Your money only moves when you deposit.</>, null);
    setActions([{ label: "Sign and create my basket", primary: true, act: () => { setActions([]); sign(); } }]);
  };

  const sign = async () => {
    setEngraving("signing");
    try {
      const v = await createBasket(chain, actor(), draft.current);
      setEngraving("engraving"); await sleep(2600);
      setEngraving("done"); await sleep(1600);
      navigate(`/vault/${v}`);
    } catch (e: any) {
      setEngraving(null);
      await say(<>The signature didn't go through: {String(e?.message ?? e).replace(/^Error:\s*/, "")}. Nothing was created.</>, null);
      setActions([{ label: "Try again", primary: true, act: () => { setActions([]); sign(); } }]);
    }
  };

  const started = useRef(false);
  useEffect(() => {
    if (started.current) return; started.current = true;
    const p = profile.current;
    const open = p ? stellaOpening(p) : "Hi, I'm Stella. Tell me in your own words what this money is for and when you might need it. I'll turn it into a basket with rules that protect it.";
    const asked = new URLSearchParams(location.search).get("q")?.slice(0, 1000);
    say(<>{open}</>, open, { pause: 350 }).then(() => (asked ? send(asked) : setSuggest(startersFor(newBasketStack(cfg), p?.goal ?? "exploring"))));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const confirmed = rules.filter((x) => x.ok).length;
  return (
    <div className={`c-chatpage${weights ? " has-basket" : ""}`}>
      <section className="c-chatcol" aria-label="Conversation with Stella">
        <header className="c-chathead">
          <Orb size={40} />
          <div><b>Stella</b><small><i className="c-live" /> Proposes and explains. Never moves your money.</small></div>
        </header>
        <div className="c-thread2" ref={thread}>
          {msgs.map((m, i) => {
            const first = m.who === "stella" && (i === 0 || msgs[i - 1].who !== "stella");
            return (
              <div key={m.key} className={`c-row2 ${m.who} c-rise`}>
                {m.who === "stella" && (first ? <Orb size={28} /> : <span className="c-orb-gap" />)}
                <div className={`c-bubble ${m.who}${m.card ? " card" : ""}`}>{m.body}</div>
              </div>
            );
          })}
          {busy !== null && (
            <div className="c-row2 stella"><Orb size={28} /><div className="c-bubble stella c-typing" aria-live="polite"><span /><span /><span />{busy && <em>{busy}…</em>}</div></div>
          )}
        </div>
        <div className="c-composer-wrap">
          {(actions.length > 0 || suggest.length > 0) && (
            <div className="c-suggest" data-replies>
              {actions.map((a) => <button key={a.label} className={a.primary ? "primary" : "action"} onClick={a.act}>{a.label}</button>)}
              {suggest.map((s) => <button key={s} onClick={() => send(s)}>{s}</button>)}
            </div>
          )}
          <form className="c-composer" onSubmit={(e) => { e.preventDefault(); send(text); }}>
            <textarea ref={input} rows={1} value={text} placeholder={draft.current ? "Ask Stella, or tell her what to change…" : "Message Stella…"}
              aria-label="Message Stella" data-composer
              onChange={(e) => { setText(e.target.value); e.target.style.height = "auto"; e.target.style.height = Math.min(e.target.scrollHeight, 160) + "px"; }}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(text); } }} />
            <button type="submit" aria-label="Send" disabled={!text.trim() || busy !== null} data-send>
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h13M12 5l7 7-7 7" /></svg>
            </button>
          </form>
          <p className="c-composer-note">Stella can make mistakes. Every rule is shown to you before you sign, and the contracts enforce them.</p>
        </div>
      </section>
      {weights && (
        <aside className="c-sidecard c-rise" aria-label="Your basket so far">
          <div className="c-coin">
            <div className="c-basket-card-head"><span>Your basket</span><Logo label={false} /></div>
            {Object.entries(weights).filter(([, x]) => x > 0).map(([a, x]) => (
              <div key={a} className="c-coin-line"><span>{assetName(a)}</span><b className="num">{(x / 100).toFixed(1)}%</b></div>
            ))}
          </div>
          <div className="c-rules-head"><b>Your rules</b><span>{confirmed} of {rules.length}</span></div>
          <Beads value={confirmed} max={Math.max(rules.length, 1)} cells={Math.max(rules.length, 1)} small label={`${confirmed} rules confirmed`} />
          <div className="c-rule-list">
            {rules.map(({ r, ok }) => <div key={r.key} className={`c-rule-chip${ok ? " ok" : ""}`}><b>{r.title}</b><span>{r.text}</span></div>)}
          </div>
        </aside>
      )}
      {engraving && (
        <div className="c-engrave" role="dialog" aria-live="assertive">
          <div className={`c-engrave-coin ${engraving}`}>
            <svg viewBox="0 0 300 300" aria-hidden="true">
              <defs><path id="ring" d="M150,150 m-118,0 a118,118 0 1,1 236,0 a118,118 0 1,1 -236,0" /></defs>
              <circle cx="150" cy="150" r="140" className="rim" />
              <text className="ring-text"><textPath href="#ring">{rules.map((x) => x.r.title).join("  ·  ").toUpperCase()}  ·  ENFORCED BY CODE  ·</textPath></text>
            </svg>
            <span className="mark"><Logo label={false} /></span>
          </div>
          <p className="c-engrave-text">{engraving === "signing" ? "Confirm with your passkey…" : engraving === "engraving" ? "Engraving your rules…" : "Done. Your basket is live."}</p>
        </div>
      )}
    </div>
  );
}

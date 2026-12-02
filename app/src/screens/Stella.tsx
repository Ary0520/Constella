/** Stella (REDESIGN-BRIEF): a conversation that becomes a contract. Stella asks,
 * the user taps; she builds the basket on the real engine, states every rule
 * back for the user to confirm, shows the stress test and the differences from
 * their words, and only then offers one signature - which engraves the rules on
 * the basket coin. Nothing happens without the user. */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { createBasket, draftThesis } from "../core/basket";
import { assetName } from "../core/labels";
import { composeThesis, DEFAULT_ANSWERS, plainReason, ruleMessages, type Answers, type RuleMessage } from "../core/stella";
import { navigate } from "../router";
import { useSession } from "../session";
import { Beads, Coin } from "../ui/v2";
import { Logo } from "../ui/kit";
import { userAddress } from "./Portfolio";

type Msg = { who: "stella" | "me"; body: ReactNode; key: string };
type Choice = { label: string; act: () => void; primary?: boolean };

const STAGES = ["Reading your answers", "Checking which assets you can hold", "Building the basket", "Stress-testing it", "Explaining every choice"];
const hours = (h: number) => (h >= 48 ? `${Math.round(h / 24)} days` : h >= 24 ? "a day" : h >= 1 ? `${Math.round(h)} hours` : "under an hour");
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function Typing({ stage }: { stage?: string }) {
  return <div className="c-msg stella c-typing" aria-live="polite"><span /><span /><span />{stage && <em>{stage}…</em>}</div>;
}

export function Stella() {
  const { cfg, chain, identity, actor } = useSession();
  const me = userAddress(identity);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [choices, setChoices] = useState<Choice[]>([]);
  const [typing, setTyping] = useState<string | null>(null);
  const [rules, setRules] = useState<{ r: RuleMessage; ok: boolean }[]>([]);
  const [weights, setWeights] = useState<Record<string, number> | null>(null);
  const [engraving, setEngraving] = useState<null | "signing" | "engraving" | "done">(null);
  const answers = useRef<Answers>({ ...DEFAULT_ANSWERS });
  const draft = useRef<any>(null);
  const end = useRef<HTMLDivElement>(null);
  const seq = useRef(0);

  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [msgs, typing, choices]);

  const say = async (body: ReactNode, pause = 650) => {
    setTyping(""); await sleep(pause); setTyping(null);
    setMsgs((m) => [...m, { who: "stella", body, key: `s${seq.current++}` }]);
  };
  const me_ = (text: string) => setMsgs((m) => [...m, { who: "me", body: text, key: `m${seq.current++}` }]);
  const ask = (opts: Choice[]) => setChoices(opts);
  const pick = (label: string, then: () => void) => () => { setChoices([]); me_(label); then(); };

  // ---------------------------------------------------------------- the conversation
  const start = async () => {
    await say(<>Hi, I'm <b>Stella</b>. I'll turn what your money is for into a basket with rules that protect it.</>, 400);
    await say(<>I'll ask a few quick questions. Nothing moves until you say so, and you can change anything before you sign.</>);
    await say(<>First: <b>what is this money for?</b></>);
    ask([
      { label: "Runway for my company", act: pick("Runway for my company", () => { answers.current.purpose = "runway"; askCurrency(); }) },
      { label: "Savings I won't touch for years", act: pick("Savings I won't touch for years", () => { answers.current.purpose = "savings"; askCurrency(); }) },
      { label: "A reserve I may need anytime", act: pick("A reserve I may need anytime", () => { answers.current.purpose = "reserve"; askCurrency(); }) },
    ]);
  };
  const askCurrency = async () => {
    await say(<>Got it. <b>Which currencies</b> should it hold?</>);
    ask([
      { label: "Dollars only", act: pick("Dollars only", () => { answers.current.currency = "usd"; askInstant(); }) },
      { label: "Some euro (about 20%)", act: pick("Some euro (about 20%)", () => { answers.current.currency = "some-eur"; askInstant(); }) },
      { label: "A third in euro", act: pick("A third in euro", () => { answers.current.currency = "third-eur"; askInstant(); }) },
    ]);
  };
  const askInstant = async () => {
    await say(<>How much should <b>always be available instantly</b>, in case you need it fast?</>);
    ask([10, 20, 50].map((n) => ({ label: `At least ${n}%`, act: pick(`At least ${n}%`, () => { answers.current.instant = n as 10 | 20 | 50; askLending(); }) })));
  };
  const askLending = async () => {
    await say(<>Last one. Is it okay to <b>lend a small part</b> to earn a little yield? Lent money can take up to a day to come back.</>);
    ask([
      { label: "Yes, a little", act: pick("Yes, a little", () => { answers.current.lending = "a-little"; summarise(); }) },
      { label: "No lending", act: pick("No lending", () => { answers.current.lending = "none"; summarise(); }) },
    ]);
  };
  const summarise = async () => {
    await say(<>Here's how I understood you:<blockquote className="c-quote">{composeThesis(answers.current)}</blockquote>Shall I build your basket?</>);
    ask([{ label: "Build it", primary: true, act: pick("Build it", build) }, { label: "Start over", act: () => { setChoices([]); restart(); } }]);
  };
  const build = async () => {
    let i = 0;
    setTyping(STAGES[0]);
    const tick = setInterval(() => { i = Math.min(i + 1, STAGES.length - 1); setTyping(STAGES[i]); }, 1400);
    try {
      draft.current = await draftThesis(cfg, composeThesis(answers.current), me);
    } catch (e: any) {
      clearInterval(tick); setTyping(null);
      const reasons: string[] = e?.body?.reasons ?? [String(e?.message ?? e)];
      await say(<>I couldn't build that exactly as asked:<ul className="c-list">{reasons.map((r) => <li key={r}>{r}</li>)}</ul>Want to try a different mix?</>);
      ask([{ label: "Start over", act: () => { setChoices([]); restart(); } }]);
      return;
    }
    clearInterval(tick); setTyping(null);
    const d = draft.current;
    const w: Record<string, number> = d.allocation.weights_bps;
    setWeights(w);
    await say(<>
      Here's the basket I'd suggest:
      <div className="c-basket-mini">{Object.entries(w).filter(([, x]) => x > 0).map(([a, x]) => (
        <div key={a}><span>{assetName(a)}</span><b>{(x / 100).toFixed(1)}%</b><Beads value={x} max={10000} cells={20} small />
          <small>{plainReason(a)}</small></div>
      ))}</div>
    </>, 300);
    await say(<>Now the rules that will protect it. I'll go through them one by one; confirm each, or change it.</>);
    const rs = ruleMessages(d.bind_policy);
    setRules(rs.map((r) => ({ r, ok: false })));
    confirmRule(rs, 0);
  };
  const confirmRule = async (rs: RuleMessage[], k: number) => {
    if (k >= rs.length) return stress();
    const r = rs[k];
    await say(<><span className="c-rule-tag">Rule {k + 1} · {r.title}</span><br />{r.text}</>);
    const ok = pick("Confirm", () => { setRules((x) => x.map((y, j) => (j === k ? { ...y, ok: true } : y))); confirmRule(rs, k + 1); });
    const change = r.key === "floor"
      ? pick("Change it", async () => {
          await say(<>How much should always be instantly available?</>);
          ask([10, 20, 50].filter((n) => n !== answers.current.instant).map((n) => ({
            label: `At least ${n}%`, act: pick(`At least ${n}%`, async () => {
              answers.current.instant = n as 10 | 20 | 50;
              await say(<>Okay, I'll rebuild with at least {n}% instant cash.</>);
              build();
            }),
          })));
        })
      : pick("Change it", async () => {
          await say(<>That limit comes from Constella's safety rules, so I can't loosen it here. It protects you from putting too much in one place. Shall we keep it?</>);
          ask([{ label: "Keep it", primary: true, act: ok }, { label: "Start over", act: () => { setChoices([]); restart(); } }]);
        });
    ask([{ label: "Confirm", primary: true, act: ok }, { label: "Change it", act: change }]);
  };
  const stress = async () => {
    const s = draft.current.simulation;
    await say(<>Before any money moves, here's how it holds up when things go wrong:
      <ul className="c-list">
        <li><b>Worst case, a full exit could take {hours(s.worst_case_exit_hours)}</b> ({s.worst_case_scenario}). Normally: {hours(s.normal_exit_hours)}.</li>
        <li>If a stablecoin lost its peg: {s.depeg_stress.description}</li>
        <li>If an issuer froze: {s.issuer_freeze_stress.description}</li>
      </ul>
      <small className="muted" data-disclaimer>{s.disclaimer}</small></>, 400);
    const diffs = (draft.current.explanation.thesis_diff as any[]).filter((x) => x.category !== "ambiguity");
    if (diffs.length) {
      await say(<>And where the basket differs from what you said:<ul className="c-list">{diffs.map((x, i) => <li key={i}><b>{x.requested}</b> → {x.proposed}. <span className="muted">{x.explanation}</span></li>)}</ul></>);
    }
    await say(<>That's everything. Sign once and I'll engrave these rules on your basket. After that, code enforces them on every trade, not me.</>);
    ask([{ label: "Sign and create my basket", primary: true, act: () => { setChoices([]); sign(); } }, { label: "Start over", act: () => { setChoices([]); restart(); } }]);
  };
  const sign = async () => {
    setEngraving("signing");
    try {
      const v = await createBasket(chain, actor(), draft.current);
      setEngraving("engraving");
      await sleep(2600);
      setEngraving("done");
      await sleep(1600);
      navigate(`/vault/${v}`);
    } catch (e: any) {
      setEngraving(null);
      await say(<>The signature didn't go through: {String(e?.message ?? e).replace(/^Error:\s*/, "")}. Nothing was created. Want to try again?</>);
      ask([{ label: "Try again", primary: true, act: () => { setChoices([]); sign(); } }]);
    }
  };
  const restart = () => { answers.current = { ...DEFAULT_ANSWERS }; draft.current = null; setRules([]); setWeights(null); setMsgs([]); start(); };

  const started = useRef(false);
  useEffect(() => { if (started.current) return; started.current = true; start(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, []);

  const confirmed = rules.filter((x) => x.ok).length;
  return (
    <div className="c-stella">
      <section className="c-chat" aria-label="Conversation with Stella">
        <header className="c-chat-head"><span className="c-avatar">S</span><div><b>Stella</b><small className="muted">Your basket advisor · she proposes, you decide</small></div></header>
        <div className="c-thread">
          {msgs.map((m) => <div key={m.key} className={`c-msg ${m.who} c-rise`}>{m.body}</div>)}
          {typing !== null && <Typing stage={typing || undefined} />}
          {choices.length > 0 && (
            <div className="c-replies c-rise" data-replies>
              {choices.map((c) => <button key={c.label} className={c.primary ? "primary" : ""} onClick={c.act}>{c.label}</button>)}
            </div>
          )}
          <div ref={end} />
        </div>
      </section>
      <aside className="c-rules-panel" aria-label="Your rules">
        <Coin title="Your basket, taking shape">
          {weights
            ? <div style={{ display: "grid", gap: 8 }}>{Object.entries(weights).filter(([, x]) => x > 0).map(([a, x]) => (
                <div key={a} style={{ display: "flex", justifyContent: "space-between" }}><span className="small">{assetName(a)}</span><b className="num">{(x / 100).toFixed(1)}%</b></div>))}</div>
            : <p className="small" style={{ color: "var(--ink-2)" }}>Answer Stella's questions and your basket appears here.</p>}
        </Coin>
        <h3 style={{ margin: "18px 0 10px" }}>Your rules <span className="muted small">{rules.length ? `${confirmed} of ${rules.length} confirmed` : ""}</span></h3>
        <div className="c-rule-chips">
          {rules.length === 0 && <p className="small muted">Each rule you confirm settles here.</p>}
          {rules.map(({ r, ok }) => <div key={r.key} className={`c-rule-chip${ok ? " ok" : ""}`}><b>{r.title}</b><span>{r.text}</span></div>)}
        </div>
        <Beads value={confirmed} max={Math.max(rules.length, 1)} cells={Math.max(rules.length, 5)} small label={`${confirmed} rules confirmed`} />
      </aside>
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

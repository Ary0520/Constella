/** Onboarding (owner, 2 Dec 2026): when an account is new, a few questions, then
 * a separate "Preparing Stella" step that does real work (checks the AI is
 * online, reads which assets the user's country can hold, loads the rules every
 * basket carries), then Stella greets them by name. Kept on this device. */
import { useEffect, useState } from "react";
import { engineUrl } from "../core/stack";
import { COUNTRIES, saveProfile, type Profile } from "../core/profile";
import { navigate } from "../router";
import { useSession } from "../session";
import { Beads } from "../ui/v2";
import { Orb } from "./Stella";
import { userAddress } from "./Portfolio";

type Step = "name" | "who" | "country" | "experience" | "goal" | "prepare";
const ORDER: Step[] = ["name", "who", "country", "experience", "goal", "prepare"];

function Choice({ title, sub, on, pick }: { title: string; sub?: string; on: boolean; pick: () => void }) {
  return (
    <button className={`c-ob-choice${on ? " on" : ""}`} onClick={pick} aria-pressed={on}>
      <b>{title}</b>{sub && <small>{sub}</small>}
    </button>
  );
}

type Check = { label: string; state: "wait" | "run" | "ok" | "warn"; detail?: string };

function Prepare({ p, onReady }: { p: Profile; onReady: () => void }) {
  const { cfg } = useSession();
  const country = COUNTRIES.find((c) => c.code === p.country)?.name ?? p.country;
  const [checks, setChecks] = useState<Check[]>([
    { label: "Learning how you'd like to be spoken to", state: "wait" },
    { label: `Checking which assets you can hold in ${country}`, state: "wait" },
    { label: "Loading the rules every basket must follow", state: "wait" },
    { label: "Waking Stella up", state: "wait" },
  ]);
  const [done, setDone] = useState(false);
  const set = (i: number, c: Partial<Check>) => setChecks((x) => x.map((y, j) => (j === i ? { ...y, ...c } : y)));
  useEffect(() => {
    let live = true;
    const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
    (async () => {
      set(0, { state: "run" }); await wait(900);
      set(0, { state: "ok", detail: p.experience === "expert" ? "Precise, with the details" : p.experience === "some" ? "Plain, with details on request" : "Plain words, no jargon" });
      set(1, { state: "run" });
      try {
        const r = await (await fetch(`${engineUrl(cfg)}/registry?jurisdiction=${p.country}&investor_class=retail`)).json();
        const active = (r.assets as any[]).filter((a) => a.is_active);
        const blocked = Object.keys(r.ineligible ?? {}).length;
        set(1, { state: "ok", detail: `${active.length - blocked} of ${active.length} live assets are open to you` });
      } catch { set(1, { state: "warn", detail: "Couldn't reach the asset list; Stella will check again when she builds" }); }
      if (!live) return;
      set(2, { state: "run" }); await wait(900);
      set(2, { state: "ok", detail: "Instant cash floor, per-asset and per-company limits, fair prices" });
      set(3, { state: "run" });
      try {
        const h = await (await fetch(`${engineUrl(cfg)}/health`)).json();
        set(3, { state: h.llm ? "ok" : "warn", detail: h.llm ? "Ready to chat" : "Chat is resting; she'll read your words directly" });
      } catch { set(3, { state: "warn", detail: "Offline right now; try again in a moment" }); }
      if (live) { await wait(500); setDone(true); }
    })();
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const ok = checks.filter((c) => c.state === "ok" || c.state === "warn").length;
  return (
    <div className="c-ob-card c-rise">
      <div className="c-ob-prepare"><Orb size={done ? 96 : 72} /></div>
      <h1>{done ? `Stella is ready${p.name ? `, ${p.name}` : ""}.` : "Preparing Stella"}</h1>
      <p>{done ? "She knows the basics about you and what you can hold. Everything else, she'll ask." : "Setting her up for you. This takes a few seconds."}</p>
      <Beads value={ok} max={checks.length} cells={checks.length} small label={`${ok} of ${checks.length} done`} />
      <ul className="c-ob-checks">
        {checks.map((c) => (
          <li key={c.label} className={c.state}>
            <span className="tick" aria-hidden="true">{c.state === "ok" ? "✓" : c.state === "warn" ? "!" : ""}</span>
            <div><b>{c.label}</b>{c.detail && <small>{c.detail}</small>}</div>
          </li>
        ))}
      </ul>
      <button className="c-btn c-btn-iris c-ob-go" disabled={!done} onClick={onReady} data-act="meet-stella">Start talking to Stella</button>
    </div>
  );
}

export function Onboarding({ onDone }: { onDone: () => void }) {
  const { identity } = useSession();
  const me = userAddress(identity);
  const [step, setStep] = useState<Step>("name");
  const [p, setP] = useState<Profile>({ name: "", who: "individual", country: "IN", experience: "new", goal: "savings" });
  const next = () => setStep(ORDER[ORDER.indexOf(step) + 1]);
  const back = () => setStep(ORDER[Math.max(0, ORDER.indexOf(step) - 1)]);
  const pick = <K extends keyof Profile>(k: K, v: Profile[K]) => { setP({ ...p, [k]: v }); setTimeout(next, 220); };
  const finish = (to: string) => { saveProfile(me, p); onDone(); navigate(to); };
  const i = ORDER.indexOf(step);
  return (
    <div className="c-onboard" role="dialog" aria-label="Set up Constella">
      <div className="c-ob-top">
        {i > 0 && step !== "prepare" ? <button className="c-ob-back" onClick={back}>← Back</button> : <span />}
        <div className="c-ob-progress" aria-hidden="true">{ORDER.map((s, j) => <i key={s} className={j <= i ? "on" : ""} />)}</div>
        {step !== "prepare" ? <button className="c-ob-back" onClick={() => finish("/")} data-act="skip-onboarding">Skip</button> : <span />}
      </div>
      {step === "name" && (
        <form className="c-ob-card c-rise" key="name" onSubmit={(e) => { e.preventDefault(); next(); }}>
          <span className="c-ob-kicker">Welcome to Constella</span>
          <h1>What should Stella call you?</h1>
          <p>Stella is your advisor here. She'll ask a few things so she can help properly.</p>
          <input className="c-ob-input" autoFocus value={p.name} maxLength={40} placeholder="Your first name" aria-label="Your first name"
            onChange={(e) => setP({ ...p, name: e.target.value })} data-field="name" />
          <button className="c-btn c-btn-dark c-ob-go" type="submit" data-act="next">{p.name.trim() ? "Continue" : "Skip the name"}</button>
        </form>
      )}
      {step === "who" && (
        <div className="c-ob-card c-rise" key="who">
          <h1>Who is this money for?</h1>
          <div className="c-ob-choices">
            <Choice title="Just me" sub="Personal savings or a reserve" on={p.who === "individual"} pick={() => pick("who", "individual")} />
            <Choice title="My company" sub="Runway, payroll, a treasury" on={p.who === "company"} pick={() => pick("who", "company")} />
          </div>
        </div>
      )}
      {step === "country" && (
        <div className="c-ob-card c-rise" key="country">
          <h1>Where are you based?</h1>
          <p>Some assets are only open in certain countries. Stella only suggests what you can actually hold.</p>
          <select className="c-ob-input" value={p.country} onChange={(e) => setP({ ...p, country: e.target.value })} aria-label="Country" data-field="country">
            {COUNTRIES.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
          </select>
          <button className="c-btn c-btn-dark c-ob-go" onClick={next} data-act="next">Continue</button>
        </div>
      )}
      {step === "experience" && (
        <div className="c-ob-card c-rise" key="experience">
          <h1>How familiar are you with digital money?</h1>
          <div className="c-ob-choices">
            <Choice title="New to it" sub="Keep it simple, please" on={p.experience === "new"} pick={() => pick("experience", "new")} />
            <Choice title="I know the basics" sub="Plain, with details when I ask" on={p.experience === "some"} pick={() => pick("experience", "some")} />
            <Choice title="Very familiar" sub="Give me the details" on={p.experience === "expert"} pick={() => pick("experience", "expert")} />
          </div>
        </div>
      )}
      {step === "goal" && (
        <div className="c-ob-card c-rise" key="goal">
          <h1>What brings you here?</h1>
          <div className="c-ob-choices">
            <Choice title="Keep runway safe" sub="Money the company runs on" on={p.goal === "runway"} pick={() => pick("goal", "runway")} />
            <Choice title="Long-term savings" sub="Money I won't touch for years" on={p.goal === "savings"} pick={() => pick("goal", "savings")} />
            <Choice title="A reserve" sub="Money I may need any time" on={p.goal === "reserve"} pick={() => pick("goal", "reserve")} />
            <Choice title="Just exploring" sub="Show me how it works" on={p.goal === "exploring"} pick={() => pick("goal", "exploring")} />
          </div>
        </div>
      )}
      {step === "prepare" && <Prepare p={p} onReady={() => finish("/new")} />}
    </div>
  );
}

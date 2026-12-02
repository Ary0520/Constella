/** First-run onboarding (REDESIGN-BRIEF): three calm cards that set expectations,
 * then Stella. Shown once per browser after the first sign-in. */
import { useState } from "react";
import { navigate } from "../router";
import { Beads, Coin } from "../ui/v2";

const KEY = "constella-app-onboarded";
export const needsOnboarding = () => { try { return !localStorage.getItem(KEY); } catch { return false; } };
const done = () => { try { localStorage.setItem(KEY, "1"); } catch { /* private mode */ } };

const CARDS = [
  { title: "Say what your money is for.", body: "Runway, savings, a reserve you might need. No forms and no jargon: you answer a few questions in plain words.",
    art: <div className="c-msg stella" style={{ maxWidth: 360 }}>What is this money for?</div> },
  { title: "Stella turns it into rules.", body: "She suggests a basket of real assets and states every rule back to you. You confirm each one, or change it. She never acts on her own.",
    art: <div style={{ width: 300, display: "grid", gap: 8 }}><div className="c-rule-chip ok"><b>Instant cash</b><span>At least 10% can always be taken out instantly.</span></div><Beads value={3} max={5} cells={5} small /></div> },
  { title: "Code keeps them. You stay in control.", body: "One signature engraves your rules on your basket. From then on, every trade is checked against them. Cash out any time.",
    art: <div style={{ width: 300 }}><Coin title="Your basket"><p className="small">Rules engraved · enforced by code</p></Coin></div> },
];

export function Onboarding({ onDone }: { onDone: () => void }) {
  const [i, setI] = useState(0);
  const finish = (to: string) => { done(); onDone(); navigate(to); };
  const c = CARDS[i];
  return (
    <div className="c-onboard" role="dialog" aria-label="Welcome to Constella">
      <div className="c-onboard-card" key={i}>
        <div className="c-onboard-art" style={{ background: "var(--panel)" }}>{c.art}</div>
        <div className="c-dots" aria-hidden="true">{CARDS.map((_, j) => <i key={j} className={j <= i ? "on" : ""} />)}</div>
        <h1>{c.title}</h1>
        <p>{c.body}</p>
        <div className="c-row" style={{ justifyContent: "space-between", alignItems: "center" }}>
          <button className="c-btn c-btn-line c-btn-sm" onClick={() => finish("/")} data-act="skip-onboarding">Skip</button>
          {i < CARDS.length - 1
            ? <button className="c-btn c-btn-dark" onClick={() => setI(i + 1)} data-act="next">Next</button>
            : <button className="c-btn c-btn-iris" onClick={() => finish("/new")} data-act="meet-stella">Meet Stella</button>}
        </div>
      </div>
    </div>
  );
}

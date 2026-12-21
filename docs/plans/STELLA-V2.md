# Stella v2: options, facts and cards (plan, 21 Dec 2026)

**Owner, 21 Dec:** "the agent must work accordingly [with more assets] ... present the options, engage convo with the user until
[it] is finalized ... showing exact outcome/future yield % or risk or whatever, everything. With no particular tone, only factual.
Not everything should be text-only: the agent should be able to beautifully show cards / artifacts ... in-chat nice renders apart
from the text, where necessary."

**Status:** plan. Nothing here is built yet. Research is in `research_notes/Stella v2/` (git-ignored):
`presentation_patterns.md` (how robo-advisors, DeFi vaults and AI chats show options; screenshots) and
`performance_display_rules.md` (US, EU, UK and India rules on showing yields, backtests and projections, read from primary sources;
a second agent tested seven claims).

## What Stella does today
Chat, one question at a time, then ONE basket card (holdings with bars), a list of differences, the rules one at a time (confirm or
change), a text stress test (a stablecoin peg, an issuer freeze, exit time), then one signature. No options, no current yields, no
past range, no "who can freeze", no costs; the stress test is a paragraph.

## What the research says (short)
**Rules for numbers** (the full do/don't table is in `performance_display_rules.md`):
- **Current yield per holding.** Fine, labelled "variable", with the date, the source, what kind of yield it is, and whether it is
  before fees. Gold, bitcoin and USDC show 0%.
- **A mix's yield at today's rates.** Fine as "at today's rates about X% a year before fees, not a forecast", with the worst year
  beside it at the same size. Never "expected", never turned into future money.
- **Past best and worst 12 months of a mix nobody held.** This is hypothetical (simulated) performance in every regime.
  - In the app, with labels, it is fine on testnet: "Hypothetical: no one held this mix", the period, the method, the sources,
    before fees, a currency warning, best and worst at the same size, complete 12-month windows only.
  - Never in public marketing. A lawyer before mainnet.
  - The safest form is a mix built from the person's own answers. A ready-made basket shown with its backtest is riskier.
- **Stress figure.** Fine: "each holding's worst 12 months, as if they happened together (they did not); not the worst possible."
  Never "maximum loss".
- **Future yield %. Don't build it.** It is the most restricted display everywhere:
  - FINRA allows projections only from Feb 2027, and not to a mass retail audience.
  - The EU and UK require negative and positive scenarios.
  - SEBI's new code bars "indicative returns".
  - India's crypto-ad code bars promising future profits.
  - The closest safe figure is a bond's yield at today's price.

**Presentation** (12 elements and 5 traps in `presentation_patterns.md`):
- 2-3 option cards built the same way.
- A holdings bar with the caps drawn on it.
- A yield line per holding, with how it was measured, the source and the date.
- The outcome in the person's own money, with the arithmetic on tap.
- Best and worst 12 months, in % and in money.
- One risk scale whose direction is printed.
- "Who can freeze or change this" per holding.
- One line for all costs.
- A compare view that shows only the differences.
- "What if" chips that recompute.
- On every number: when it was updated, and who supplied it.
- A separate review card that lists exactly what will be signed.
- Fixed card components that the model fills, not free-form generated UI.
- Traps to avoid:
  - a headline yield with no period or source;
  - a risk score with an unclear direction;
  - one projection presented as a promise;
  - cards whose arithmetic doesn't add up;
  - an "Accept" in chat that skips the review.

## The design
**Conversation.** Stella asks only what she needs: what the money is for, which assets and how much of each, and how much must
stay instant. Then:
1. **Options.** Two cards, built by the engine from the person's own answers:
   - **"As you said"**: exactly their numbers, within the limits.
   - **"Steadier"**: the same mix with each volatile share (gold, bitcoin, the peso and real bonds) halved and the rest moved to
     dollars and US Treasuries.
   - "What if" chips recompute either card: "without bitcoin", "more instant cash", "no foreign bonds", "add 10% gold". A chip
     changes the person's own answer; Stella never adds an asset by herself.
2. **Compare** (optional). The two cards side by side, showing only the rows that differ.
3. **Choose.** Choosing opens a **review card**: every rule that will be signed, on one card (each with a short "why" and a
   "change" link that goes back to the chat), the costs, and the one signature. This replaces confirming rules one at a time.
4. **Sign**, as today.
Stella keeps talking at every step. The person can type at any time ("less bitcoin", "why Treasuries?"), and the cards follow.

**The option card** (one component, filled by the engine; Stella writes only the one-line summary above it):
- **Holdings:** a bar with each share and the caps drawn on it. Tapping a holding opens its facts: issuer, who can freeze or claw
  back, price sources, and its current rate with source and date.
- **Yield now:** each holding's current rate ("variable; Etherfuse, read 21 Dec 18:00 UTC; before fees"; 0% for USDC, gold and
  bitcoin), and the mix at today's rates ("about 2.1% a year before fees, if today's rates held; not a forecast; on $1,000 about
  $21 a year").
- **Past** (hypothetical, labelled): best and worst 12 months since Dec 2021, in % and on $1,000, with the periods. Method and
  sources sit behind an "i".
- **Stress:** each holding at its own worst year, combined: "-13.3% (-$133 on $1,000) - as if they happened together; they did
  not; not the worst possible".
- **Risk:** one scale, "steadier ← → swings more", placed by the worst 12 months.
- **Who can freeze:** for each holding, who can freeze it, take it back or change it (from the registry), plus Constella's own
  powers (pause with a delay, the keeper's trading limits).
- **Costs:** one line: "Constella keeps 10% of what the basket earns; network fees paid by Constella; trades at most 0.5% from the
  fair price."
- **Actions:** Choose (primary); Compare; Change (back to the chat).
- **Every number** carries its updated time and source.
- **Every card** has three states: loading, result and error. If a figure is missing (no history for a holding), the row says why.

**What does not change.** The engine builds every mix (no model-picked weights). The limits stay: 25% per asset, bitcoin 15%,
30% per company, the 10% cash floor. No promise words. One signature. Stack 1's Stella is unchanged until the switch.

## Build pieces
| Piece | What | Where |
|---|---|---|
| S2V-1 | Yield now per holding: Etherfuse `current_basis_points` (USTRY, CETES, TESOURO), read with time and source; 0% for USDC, gold and bitcoin; the mix at today's rates | `services/ai-engine` (and the feeder's Etherfuse reader) |
| S2V-2 | Options: the engine answers with "as you said" and "steadier" (deterministic), and recomputes on a what-if (a typed change to the person's answer) | `services/ai-engine/src/api.py` (`/options`) |
| S2V-3 | Facts per holding for the card: issuer, freeze powers (registry), price sources (oracle), current rate | engine + `app/src/core/powers.ts` |
| S2V-4 | Card components: option card, compare card, holding facts, review card (loading, result and error states each) | `app/src/ui/cards/*`, `app/src/screens/Stella.tsx` |
| S2V-5 | Stella's flow: options, compare, choose, review, sign; she can be typed to at every step | `app/src/screens/Stella.tsx`, `services/ai-engine/src/chat.py` |
| S2V-6 | Labels and words: every number's source and time; "hypothetical"; "not a forecast"; no promise words (a test scans every card's text) | app + engine |
| S2V-7 | The switch: new baskets on stack 2, Stella's model on engine 2 (`new_basket_stack: 2`, `LLM_STACK=2`), then a live new-user walk | config, Railway, app deploy |

Each piece: tests first, mutation-checked, an attack review at the end, and a live walk as a new user on the deployed app before the
switch.

## Owner answers (21 Dec, night)
1. **Future yield %:** the owner asked whether this meant a graph. Answer given: it means any number or chart of what the basket
   *will* earn or be worth; charts of facts (holdings, today's rates, the past range labelled hypothetical) are fine. Building
   today's rates and the past range, with no forward projection, unless the owner asks for one.
2. **Options:** "as you said" + "steadier" + what-if chips (chosen).
3. **Rules:** keep confirming them one at a time (chosen). The single review card is dropped.

## Attack review of this plan (separate agent, 21 Dec) and what changes
1. **Rates in different currencies.**
   - `current_basis_points` is Etherfuse's annualised rate in the bond's own currency (CETES 5.34% in pesos, TESOURO 11.82% in
     reais), net of Etherfuse's fee (not "before fees").
   - The mix at today's rates blends only the dollar holdings. Peso and real rates are shown as "X% a year in pesos; the dollar
     value moves with the peso".
   - No money figure ("$21 a year" is a projection).
   - The rate shown is the real token's (from Etherfuse), and the card says the testnet token is not the real one.
2. **"Steadier" never adds an asset.** The halved shares go to dollar cash (USDC), which every basket already holds.
   - The card gets a descriptive name: "Same mix, half the swings: gold, bitcoin and foreign bonds halved, the rest in dollars".
   - A differences list shows what changed and why.
3. **Rates are display-only.** They never enter `current_yield_pct` or the optimizer (which would change both stacks' mixes).
4. **The draft under review is frozen.** Each rule confirmation is tied to the chosen option's own draft and policy hash. Any change
   (a chip, a typed edit) starts the rules again. The exit-time, peg and issuer-freeze checks stay, and so do the parser's notes.
5. **The stress figure is never milder than the past.** The card shows the worse of the stress and the backtest's worst year, and
   places the risk scale by it. 2021-26 was a gold bull run, so the worst year alone flatters gold.
6. **Facts corrected.**
   - The fee is 10% of any rise above the basket's previous high, including gold, bitcoin and currency gains, capped at 0.20% of
     assets a year. Whether to keep it is still an owner decision (STEP-20 #4).
   - On your own basket, you hold admin and pause, not Constella. A pause is immediate, lasts up to 7 days and blocks exits.
   - A person can raise the 25% and 30% caps and lower the cash floor below 10%. Bitcoin's 15% can't be raised.
7. **Chips work on structured answers, not sentences.** The engine applies a chip to the draft's answers (exposures, floor,
   exclusions) and rebuilds. A chip that can't be built is greyed out with the reason. A chip that changes a rule (more instant
   cash) restarts the rules.
8. **Mobile.**
   - A compact card: the bar, today's rate, the worst year and the stress at the same size, and 2 actions.
   - Details open in a sheet.
   - On phones, compare shows only the differences by default.
9. **Order.**
   - Switch to stack 2 first, on its own (S2V-0 below).
   - Labels and sources are required fields of the card data from the start.
   - Every change is gated by stack.
   - Services deploy before the app; the API stays additive.
   - `LLM_STACK` and `new_basket_stack` are flipped together and rolled back together.
   - Chips use no model, so they spend nothing.
10. **Dropped quietly, now in.**
    - Tone: the stack-2 prompt says "plain and factual", not "warm".
    - The test stand-in label, the currency warning and a testnet banner on every card.
    - Note for the owner: the demo and hackathon videos must not show backtests as marketing.

## Revised order
| Piece | What |
|---|---|
| S2V-0 | **Switch new baskets to stack 2 with today's Stella**, then a live new-user walk. Before the switch: the past range and stress (labelled) in today's stress step, starters and examples per stack, plain names for the new assets, a factual tone. Flip `new_basket_stack: 2` and `LLM_STACK=2` together |
| S2V-1 | Today's rates: display-only, by currency, with source and time; dollar holdings blended; peso and real shown separately |
| S2V-2 | Answers as data, plus `/options`: "as you said" and "same mix, half the swings" (halved shares go to dollar cash), and chips applied to the answers |
| S2V-3 | Card data with required labels and sources: holdings and caps, today's rates, past (hypothetical), stress (the worse of the two), who can freeze, costs (corrected) |
| S2V-4 | Card components: a compact option card, a details sheet, compare (differences only), holding facts; loading, result and error states |
| S2V-5 | The flow: options, compare, choose; the rules one at a time on the chosen draft (frozen; any change restarts them); the checks; sign |
| S2V-6 | Attack review, a live new-user walk, then release |

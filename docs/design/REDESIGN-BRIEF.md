# Constella app redesign - brief (2 Dec 2026)

From the owner's answers (2 Dec 2026). The landing page direction (prototypes/landing, memory: landing design
direction) stays the brand's world; this brief is for the product app (`app/`). Owner leads; this is the shared
reference for every screen.

## The feeling
**Calm and in control.** A finance person should feel the money is handled carefully and that they are the one
deciding. Nothing loud, nothing that looks like a trading app.

## Who we design for
A **non-DeFi user**: retail-minded people and a startup CFO who has never used DeFi. Plain words, no jargon on screen
(the jargon lives in "learn more"). Every action says what happens to their money in one sentence.

## The big UX change: the AI is the front door
Today the AI is hidden behind a form. Redesign: **a conversation that becomes a contract.**
- The user says what the money is for, in a chat. The AI replies like a careful advisor, in short messages, and
  **confirms each rule back** ("So: at least 10% you can take out instantly. Right?") with quick replies
  (Yes / Change it).
- Each confirmed rule **becomes a chip** that settles into a "rules" panel beside the chat: the basket's terms
  assemble as the conversation goes. The user always sees what is decided and can tap a chip to change it.
- The AI shows the stress test and the "your words vs the basket" differences as messages, not as a report.
- Nothing happens without the user: the AI proposes, the user confirms, the contract enforces.

## The three moments that must stay with people
1. **(a) Words become a basket.** The chat turns into rules and a basket in front of them. (Hero moment.)
2. **(b) Signing engraves the rules.** One fingerprint/Face ID, and the rules visibly "engrave" onto the basket coin
   (the landing page's engraved-coin world): a sense of something permanent and protective.
3. **(c) Money arriving from another chain.** USDC travels from Base into the basket: a visible journey with a
   satisfying landing, then the basket's meter fills.

## Visual direction
- **Brand world from the landing page**, calmer in the app: light page, lavender/iris as the one accent, the engraved
  coin as the hero object (the user's basket token), Plus Jakarta Sans.
- **What the owner loves in Razor (razorfi.xyz) - adopt the qualities, not the look:** lots of white space; very large,
  light-weight numbers; soft grey rounded panels; pill-shaped segmented tabs (dark active pill); a slim icon rail;
  segmented "bead" meters made of rounded cells; ONE rich, textured hero card per screen (theirs is deep-blue glass;
  ours would be the lavender-metal basket coin card); a row of quick-action chips. Different product, so no copying.
- Numbers are the heroes on overview screens (basket value, what is instantly available, borrowing power).

## Motion and psychology
- Smooth, purposeful motion on every action, never decoration: chips settling in, numbers rolling (odometer),
  meters filling bead by bead, the engrave, the coin journey.
- **Reward progress and commitment:** each confirmed rule feels like a step done; first deposit gets a quiet
  celebration; the basket "locks" visibly when signed.
- **Reassurance at the moments of risk:** before signing and depositing, one calm line on what is protected and what
  is not (honest, never "safe/guaranteed").
- Respect reduced-motion settings; every animation must also work as a static state.

## Scope for the Instawards demo (first)
1. Welcome / sign-in (Face ID, phone, wallet).
2. **Thesis chat -> rules -> basket review -> sign (engrave).** (largest; the hero)
3. Basket home: value, what it holds against its rules, deposit / bring USDC (journey), activity.
4. Collateral Passport.
Then the rest (account, assets, facts) in the same system.

## Decided (2 Dec 2026)
- Persona: **Stella**, a careful, plain-spoken advisor. A REAL chat (owner: "i rly meant as CHAT"): the user types,
  Stella (POST /api/chat, Claude Haiku via OpenRouter, own daily budget) asks one thing at a time and writes a thesis
  sentence; the deterministic engine builds the basket; rules arrive as cards to confirm or change by typing.
- Onboarding (owner): on a new account, five questions (name, who, country, experience, goal) and a separate
  "Preparing Stella" step with real checks. Profile is per account, on the device.
- Brand strength: the calm variant in the app; the lavender metal only on ONE hero object per screen.

## Still open
- Domain for the app (passkeys bind to it) before any real users.
- Moment (c): the visual USDC journey on the Bring screen (not redesigned yet). Welcome/sign-in not redesigned yet.

## How we work
Build in code, not static mockups (owner reacts to the real thing in a browser): a clickable prototype of screen 2
first, review, iterate, then the rest. Functionality underneath is unchanged and keeps every test.

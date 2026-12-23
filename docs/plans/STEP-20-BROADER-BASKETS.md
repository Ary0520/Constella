# Step 20: baskets of the world's assets, not a dollar savings app (plan, 21 December 2026)

**Status: approved by the owner on 21 December (direction, labelled test stand-ins for gold and bitcoin, and grant deliverables
2 and 3). Being attacked by a separate agent. Nothing built.**
Research behind it: `research_notes/Safer higher yield for Constella/`, `research_notes/Broader asset universe/` (local, not in git),
and `reports/Safer higher yield for Constella.md`.

## Why the direction changes
- As a dollar savings app Constella loses: about $8 a year per $1,000, against about $36 for holding a Treasury token alone.
- Nothing pays 6-7% on dollars without a risk someone carries. Every "safe high yield" product that failed paid at least twice the
  Treasury rate. So 6-7% is honest only when the risk is chosen and shown.
- What moved people onto chains in 2026 was access: tokenized-stock holders (addresses) went from about 121,000 to 5.2 million, mostly
  for round-the-clock US stocks and pre-IPO names; tokenized gold is about $4.6 billion, 93% of it XAUT and PAXG. **Neither is on
  Stellar.** Retail did not pick bonds (about 86,000 Treasury-token holders). So the evidence points at assets Stellar lacks; bonds
  lead here because they are what Stellar has.
- AI agents that managed money with discretion collapsed (Giza, Almanak). Sentence-to-portfolio is unproven, not failed.
- First users are most likely self-custody stablecoin holders outside the US and EU (Latin America, Nigeria, Turkey, Southeast Asia),
  men 25-40, $100-$5,000. Not decided: test it in interviews. India is not the focus.

## The product
"Own a piece of the world from your wallet." Pick or describe a mix of US and other countries' government bonds, top-rated corporate
loans, gold and bitcoin. Get one token, your own, with limits nobody can break, and see before signing what that mix did in its
**best and worst 12 months** over the past three years. Borrow against it instead of selling.

- **Mixes Stellar can hold** (Treasuries, gold, bitcoin; recomputed from Yahoo and Binance prices by the attacking agent, monthly
  rebalancing): 70/15/15 returned 8.3% a year over 3 years, worst 12 months -7.6% (and -12.4% in 2022); 80/10/10 returned 7.0%,
  worst -3.9% (-7.9% in 2022). Without gold's 2025 run, 70/15/15 falls to 6.4%. Show 5 years including 2022, as the past, never
  as a promise. (Mixes with stocks or corporate loans did better, but part A doesn't build those.)
- Stella translates the user's own words into rules from published templates. **This wording is not a legal shield:** the SEC's
  April 2026 statement covers broker-dealer status only and lapses for valuations, handling funds, routing orders and fees that are
  not fixed charges; our keeper, NAV and 10% fee probably fall outside it, and the EU needs a licence. The vault, keeper and fee
  design go to a lawyer before mainnet. Baskets from named authors, copyable, with their bad year and fees. No leaderboards.
- Borrowing becomes sensible: against gold or bitcoin, people borrow rather than sell. Against Treasuries it never was.
- The exit "as it is", live on 22 Dec, matters more here: these assets have thin markets, and a holder can always take the tokens.
- **Who can freeze what** is shown for every asset: Etherfuse and Ondo can freeze and claw back; XAUM's issuer can block and force
  transfers and upgrade its contract; SolvBTC can pause, blacklist and burn. Our own admin can upgrade a basket after 48 hours' notice.
  So "limits nobody can break" means "limits the contract enforces", with these named exceptions.

## What Stellar has (checked 21 Dec)
Selling $50,000: our vault can only trade through Soroswap today (vault-strategy route check). On mainnet Soroswap there is no USDC
market for XAUM, SolvBTC or USDY, and USTRY loses 52%. The column below is Aquarius, which the vault can't reach yet; one Stellar
order-book maker bids near fair value for wallets, which contracts can't use.

| Asset | Can a basket hold it? | Two price feeds? | Sell $50,000 on Aquarius | Testnet |
|---|---|---|---|---|
| USTRY, CETES, TESOURO (Etherfuse) | Yes | No: RedStone plus trades | -4 to -5%; TESOURO -47% | Etherfuse sandbox |
| USDY (Ondo) | Yes | No | -4 to -5% | None we trust |
| deJAAA, deJTRSY (Centrifuge) | Yes, can be paused | No | No market | None |
| XAUM gold (Matrixdock) | Yes; issuer can block and force transfers | **Yes, three** | -97% | None |
| SolvBTC | Yes; issuer can pause, blacklist, burn | BTC: yes | -6% | None |
| BENJI, Spiko, WisdomTree (incl. S&P 500, gold), Janus Henderson, YLDS | Only after the issuer approves | - | - | - |
Every xStocks, Ondo-stock, PAXG and XAUT token found on Stellar is from a fake issuer.

## Plan
**First: five conversations with likely users before part A** (owner). Part A changes if they say otherwise.

**A. Testnet (estimate about two weeks, re-estimated after the attack review; fits the grant's 30-day sprint from 4 Jan)**
Work the first estimate missed: the registry has no gold or bitcoin type and the registry and policy can't be upgraded, so both are
redeployed; volatile holdings carry a 100% haircut today, so their borrow limit is 0 and the market can't list them (new haircuts
and limits are a rule-6 safety decision); adding collateral to the live market needs a week's notice, or a new market; the parser
doesn't know bitcoin; the simulator has no price history; default caps (25% per asset, 30% per issuer) block "mostly Treasuries"
with one Treasury issuer on testnet; a 2% gap between price sources pauses an asset until an admin clears it; a vault code change
waits 48 hours.
1. Assets: Etherfuse sandbox CETES and TESOURO; our own clearly labelled **test stand-ins** for gold and bitcoin, priced from the real
   mainnet feeds (as USTRY is today), with our own test markets.
2. Stella: a risk choice instead of only "how much cash"; every proposal shows its best and worst 12 months and a plain list of who
   could make it lose money; templates with named authors.
3. Borrowing against a gold or bitcoin basket (needs those assets listed in our test lending market).
4. Etherfuse's business ramp in its sandbox: buy and redeem at fund value instead of through thin markets. First question for them:
   who receives the dollars, so we never hold users' money.

**B. Partners (owner sends; Claude drafts)**
1. Etherfuse business ramp (exit at fund value, 5 bps; partner fee possible).
2. Centrifuge deRWA desk (dekyc@centrifuge.io): testnet tokens, a second price feed, direct redemption, a Nasdaq-100 token.
3. Later: Matrixdock (gold minting), Ondo (USDY), WisdomTree / Franklin / Spiko (months).

**C. Mainnet (not before)** a second independent price feed for every asset; an Aquarius route in the vault, or issuer redemption,
for exits; an outside audit; a lawyer on passing KYC-gated tokens to users, on the vault, keeper and fee design, and on the law in
the first users' countries (Brazil, Nigeria, Turkey, Southeast Asia).

## Build breakdown (21 Dec, after the attack review and a code check)
Checked in the code: only the basket contract can be upgraded. The registry, policy, both price-feed contracts and the factory can't,
and none knows gold or bitcoin (registry and vault asset kinds: cash, US government funds, euro sovereign, yield dollar, lending,
equity, XLM; equity and XLM count 0% for borrowing). So the new assets come with a second contract stack on testnet, next to the
current one, which keeps running for everyone on it.

**Phase 0, now to 25 Dec: finish what is in flight**
1. 22 Dec after 12:50 IST: switch on STEP-19 (`testnet/vault_wasm.py activate`), check both shared baskets, the keeper, and run the
   money-in-and-out and borrowing browser tests on the live site.
2. Deliverable 1 proof: one page in plain words with the transaction links (done 21 Dec,
   `docs/deliverables/DELIVERABLE-1-BORROW.md`); the video is recorded by the owner.
3. Moved to the second stack: the "switch on the new code" button for people's own baskets. All 20 older baskets on testnet are
   test baskets with test money (10 on code `167775e9`, 10 on `b890b263`, read 21 Dec), and new baskets will live on stack 2.
   When it is built, it needs an upgrade test from each old code version, and the relayer may pay only for an upgrade to the
   factory's current code.

**Phase 1: the second stack (about 56-112 hours of work, so one to two weeks; corrected 21 Dec from "4-5 days")**
1. New asset kinds: gold, bitcoin, foreign government bonds, each with its own borrow haircut (owner decision, rule 6).
2. Deploy a new registry, policy, price feeds (with a cap on how far a price may move in an hour), factory and basket code.
3. Price relays: gold (three mainnet feeds), bitcoin (two), Mexican and Brazilian bonds (Etherfuse's own value and RedStone).
   Per-asset limits on the gap between two sources (owner decision: 2% pauses gold and bitcoin too often).
4. Assets: Etherfuse sandbox CETES and TESOURO, our USTRY, and our own clearly named test gold and test bitcoin, each with a
   market our basket can trade and the test-market helper looking after all of them.
5. Registry entries with who can freeze each asset; new shared baskets on the new stack.
6. Tests that try to break each price, each limit and each exit; the keeper trading several markets at once.

Pieces, from the code (full plan with file:line in the local research notes, `research_notes/Step 20 build/code_plan.md`, checked
by a second agent on 21 Dec):

| Piece | What | Hours |
|---|---|---|
| C1 | Registry: kinds Gold 7, Bitcoin 8, ForeignSovereign 9, CorporateCredit 10 (appended; 0-6 never move); who can freeze what in its own store | 3-5 |
| C2 | Policy: read the kind as a number (a new kind never forces a new policy); the cash floor counts only registry Cash | 2-3 |
| C3 | Basket code: the new kinds at a 100% haircut until the owner sets numbers; a holding's kind must match the registry (EURC is the known exception: registry Cash, stored as euro sovereign) | 4-6 |
| C4 | Factory and end-to-end contract tests on the real Soroswap and Blend code | 6-10 |
| C5 | Price feed: a cap on how far a price may move in an hour. **Mainnet** (owner, 21 Dec): built into mainnet's fresh price contract, with direct Chainlink reading; see "Mainnet price design" | 6-12 |
| C6 | Fee sponsor room: whitelist the known baskets of factories v1 and v2, untrust v1 and v2, trust factory 2 (admin settings) | 1 |
| S1 | Price relays: per-feed limits (today every relay refuses prices outside 0.90-1.50, built for USTRY), pesos and reais converted to dollars | 8-14 |
| S2 | Test-market helper for several markets, sized in dollars | 4-6 |
| S3 | Watchdog for the new markets and feeds | 2-4 |
| S4 | AI engine knows the kinds; "no crypto" excludes bitcoin | 3-5 |
| D1 | Deploy script for stack 2 (register every price source at price 0 before the first price; feeder key names final first, because changing a source later waits 48 hours) | 10-16 |
| D2 | Services wired to both stacks; measure and set fee caps for six-holding baskets | 3-5 |
| A1 | App: stack-2 baskets, each holding's issuer and freeze powers | 8-12 |
| E1 | Live proof as a new user, on a shared stack-2 basket (Stella learns the new assets in phase 2) | 4-8 |

Price sources (read live 21 Dec; notes in `research_notes/Step 20 build/price_feeds.md`):

| Asset | Mainnet | Testnet |
|---|---|---|
| Gold | RedStone XAUm, Chainlink XAUM (both the Matrixdock token, 0.4-0.9% above spot), Reflector FX XAU (lags; daily fixing, frozen at weekends) | Chainlink XAUM, Reflector XAU (once a day) |
| Bitcoin | RedStone, Chainlink, Reflector | the same three |
| CETES, TESOURO, USTRY | RedStone only, and it matches Etherfuse's own number to 0.02%: **no independent second price exists** | RedStone CETES only; the rest relayed by us |

- Largest gaps between sources in 7 days: bitcoin 2.09% (all three), 0.51% (RedStone and Chainlink); gold 1.83% (all three),
  0.36% (the two XAUM feeds). Today's 2% pause would have stopped both. Suggested for owner decision 2: bitcoin 3%; gold 2% with
  the two XAUM feeds, 3% if Reflector is one of them.
- Chainlink on Stellar (read 21 Dec, notes in `research_notes/Step 20 build/chainlink.md`): the same 10 feeds on mainnet and
  testnet: BTC, ETH, LINK, XLM, USDC, USDT, EURC (the token), the XAUM gold rate, and two funds (FLHY, USPC). No bond or fund
  token of ours, no MXN/BRL/EUR exchange rate, no spot gold. Data Streams are live but need a paid subscription and a relayer;
  CCIP is not live.
- **Gold has one real source today.** Chainlink's XAUM feed is Matrixdock's own issuer rate ("SmartData - NAV"), about 0.6%
  above spot; RedStone's XAUm very likely uses the same number. So "three gold feeds" is one issuer source plus Reflector's
  daily fixing. Say this plainly wherever gold is offered.
- Our price contract reads RedStone and Reflector directly, not Chainlink. Reading Chainlink directly is feasible (a new source
  kind: `latest_round(data_id, 18)`, about 2M instructions; its own age limit per feed; reject future times; never a sleeve's only
  source; a removed feed keeps returning its last value, so the age check is what catches it).
- Bonds fail the mainnet gate "two independent prices" until a second provider exists; this already applies to USTRY today.
- Price history for best and worst 12 months: `research_notes/Step 20 build/price_history.csv` (Dec 2021 to Dec 2026, sources and
  licences in its header). Gold is a monthly average (World Bank, CC BY), which hides the extremes: worst 12 months -6.5% from
  averages, -15.4% from month-end prices. Show the cautious figure or find an openly licensed month-end series before phase 2.
  TESOURO's source (BCB) is ODbL, so a published derived table must stay ODbL.

**Decided 21 Dec by the owner: (a).** Which price contract stack 2 uses:
- (a) Reuse today's price contract on testnet. Bitcoin gets two sources it already reads directly (RedStone and Reflector, both
  on testnet); gold gets Reflector plus a relayed issuer rate (a test stand-in either way). Today's borrowing market can then list
  stack-2 baskets after its one-week notice. Saves about 20-25 hours (no second price contract, collateral feed, lending market or
  per-market watchdog). The hourly move cap (C5) and direct Chainlink reading are built and tested in code and deployed with
  mainnet, which starts from fresh contracts anyway; they are proven on a testnet deploy before mainnet.
- (b) A new price contract now, with C5 and Chainlink reading: proves them live on testnet sooner; about 20-30 hours more. Test USDC is limited: the liquidity account holds 1,584, so new markets are sized to fit. Fair-priced test CETES (about
$2,600) and TESOURO (about $10,000) are for sale on the testnet order book (offers since 23 Nov).

**Phase 2: Stella and the app (about 3-4 days)**
1. A price history file (monthly prices in dollars for Treasuries, gold, bitcoin, the Mexican and Brazilian bonds; sources
   named), and the best and worst 12 months over 5 years for any mix.
2. Stella knows the new assets; a risk choice instead of only "how much cash"; templates with a named author; limits per asset kind
   instead of one 25% cap (owner decision). Wording: she turns your words into rules; no advice, no "AI advisor".
3. Every proposal shows: its mix, best and worst 12 months (past, not a forecast), who can freeze each part, what it costs.
4. App: the basket page shows each asset's issuer and freeze powers; "take everything as it is" works for every asset.

Phase 2 pieces, from the code (21 Dec, evening; checked by a separate agent before building):

| Piece | What | Why, from the code |
|---|---|---|
| P2-A | Engine facts for CETES, TESOURO, test gold and test bitcoin. Each gets its own exposure "currency": MXN, BRL, XAU, BTC. Test gold and bitcoin are named as test stand-ins | `registry_sync.candidates_from_entries` skips any asset without metadata, so a stack-2 engine sees only USDC and USTRY today. The optimizer's hard rule "a currency the thesis did not ask for gets 0%" then keeps each new asset out unless the person asks for it |
| P2-B | The parser reads "20% gold", "15% bitcoin", "10% Mexican bonds", "Brazilian bonds" as that exposure's share, as it reads "a third in euros" today. "No gold" or "no crypto" keeps the asset out. Bitcoin leaves the unsupported-ticker list on stack 2 only | `parser.py` maps percentages near "dollar" or "euro" to `currency_exposure`; the optimizer honours that split within 5% or fails closed (INFEASIBLE, with the nearest mix) |
| P2-C | `/api2`: a second thesis API on stack 2's registry (port 8791). The proxy routes it, `/health` reports it, and `render_env` writes its settings | One container, `supervisor.py` plus `proxy.py`. The engine is configured by `REGISTRY_ID`, so a second process needs no engine fork |
| P2-D | Stella on stack 2: her prompt lists stack 2's assets (who issues them, who can freeze them, that gold and bitcoin are test stand-ins, that the bonds move with the peso and the real) instead of "gold and bitcoin are not available" | `chat.py`'s prompt is fixed text written for stack 1 |
| P2-E | App: new baskets are made on stack 2 (`/api2`, factory 2). "My baskets" lists both factories. The relayer may sponsor `create_vault_with_policy` on factory 2, with its fee measured against the cap | `basket.ts` creates on `vault_factory`; `vaults.ts` lists `vaults_of` on factory 1 only; `SPONSOR_ALLOWED` names factory 1 only |
| P2-F | Best and worst 12 months for any mix, as a real-history replay (the simulator already has this slot and shows nothing until there is history) | Blocked on data that may be published: an open month-end gold source, and the bitcoin licence (research running) |
| P2-G | For the owner: limits per asset kind (e.g. a bitcoin cap below 25%), a risk choice and templates. Until decided, the defaults stay: 25% per asset, 30% per issuer, 10% cash floor | Safety settings for volatile holdings are the owner's (rule 6) |

**Attack review of this table (separate agent, 21 Dec; it ran the engine with stack-2 assets):**
- The contract side, the currency idea, P2-C and the app's stack guard hold.
- P2-B was far too narrow. It must be fixed in five places, not one, before new baskets move to stack 2:
  1. **Stella's model reading** (`thesis_llm.merge_parse`). The app always asks for it, and its schema knows only dollars and euros:
     "80% in dollars, 20% in gold" becomes 100% dollars, and its prompt calls gold unsupported.
  2. **The parser:**
     - asset words must be read before the dollar, euro and cash words ("keep 20% in gold as a reserve" became a cash floor);
     - "eur" must match whole words only ("Europe" counted as euros);
     - "at most 10% in bitcoin" is a cap, not a target (it built 12.5%);
     - "20% of my dollars into gold" must not become all dollars;
     - "half in gold and bitcoin" must keep both;
     - the rest goes to dollars whenever the named shares add up to less than 100%.
  3. **The engine's "no euros" reset** (`api.py`): it turned every split into 100% dollars. Engine 2 also copied stack 1's
     `ASSETS_OFF=EURC`; fixed: it has its own `S2_ASSETS_OFF`.
  4. **The differences list** (`differences.py`, Stella's `asked`): blind to gold, bitcoin and foreign bonds, and "Mexican government
     bonds" read as US Treasuries.
  5. **"100% gold" or "half gold, half bitcoin"** fails with no nearest mix (no dollar cash to be the vault's currency); it needs a
     clear answer.
- What people are shown:
  - The simulator has no price-fall case for gold or bitcoin, so a stress case is needed even before P2-F.
  - Stella promises "no single asset will ever be more than 25%", but the keeper acts only outside a band, so a holding at its cap
    can drift above it.
  - USTRY, CETES and TESOURO share Etherfuse's 30% issuer cap, so "20% Mexican and 20% Brazilian bonds" fails. The message must
    name Etherfuse.
- Missing step: moving Stella's model to engine 2 (`LLM_STACK=2` on Railway) is part of the switch. Until then `/api2` has no model.

**Price history that may be published (research agent, 21 Dec; notes in `research_notes/Step 20 build/open_price_sources.md`):**
- **Gold:** the National Bank of Ukraine (NBU) publishes a daily gold price as open data. Its terms: "Any person may freely copy, publish,
  distribute, and use open data, including for commercial purposes … provided there is a mandatory reference to the source."
  - Its hryvnia price divided by its own dollar rate, at month end, is within 0.27% of the Swiss National Bank's figure (median),
    1.28% at most.
  - Risk: the NBU builds its price from Bloomberg's BFIX rate (LBMA as a fallback), and Bloomberg's terms for this were not found.
  - Not usable: the Swiss National Bank (non-commercial only), the IMF (averages, and permission needed), the Bundesbank (Deutsche
    Marks, to 1998), the ECB (no gold).
- **Bitcoin:** nothing publishable was found. Coinbase, Kraken, Gemini, CoinGecko and Blockchain.com allow personal or internal use
  only; Coin Metrics and Binance files are non-commercial. So the bitcoin column of `price_history.csv` must not be published.
- **Correction:** gold's best 12 months to Jan 2026 is +84.3% from month-end prices, not +97.6% (`price_feeds.md`). Recompute before use.
- **Owner decision needed before P2-F and the switch to stack 2:** whether to use the NBU gold series, and how to get bitcoin history (a
  written redistribution licence or a paid API; or show only a stress figure from public, citable facts).

Claude's call (reported; the owner can reverse it): new baskets are made on stack 2, as phase 0 item 3 says. Stack 2's registry has
no Blend lending and no euros, so for now those stay in stack 1's shared baskets. Stella on stack 2 says so if asked.

**Phase 3: borrowing against them (about 3 days)**
1. A new test lending market listing gold and bitcoin baskets (the current one needs a week's notice to add anything).
2. Borrow limits from each basket's worst year (owner decision); warnings in dollars; the app's borrow screens for them.
3. A forced sale of an unhealthy loan, run end to end on testnet, and a simple bot that does it (mainnet needs one anyway).

**Phase 4: fair-value exits (about 3 days)**
1. Etherfuse's business service in its sandbox: buy and redeem bonds at fund value. First question to them: who receives the
   dollars, so we never hold anyone's money.
2. A route to Aquarius in the basket code (the deeper market), or the issuer route, for mainnet exits.

**Every phase ends the same way:** tests first, mutation checks, an attack review by a separate agent, a live run as a new user, the
plan and evidence updated.

**Not building now:** tokenized stocks (check Soroswap's bridged Robinhood tokens first), issuer-approved funds, euro baskets (until
that market works), the payday split, anything on mainnet.

(23 Dec: a small capped, unaudited beta is proposed as an exception, owner reviewing; asset status is in
[OPEN-ISSUES](../OPEN-ISSUES.md), "Mainnet: which assets are ready".)

**Mainnet only after:** an outside audit; two independent price feeds for every asset; deep enough exits; a liquidation bot; the
admin keys split (multisig); watchdog alerts that reach a person; a lawyer (KYC-gated tokens for users, adviser and broker status,
the fee, the first users' countries); a working lending market on mainnet (Blend's is frozen).

## Owner decisions
Decided 21 Dec: this direction; labelled test gold and bitcoin on testnet; grant deliverables 2 and 3; start now, not with the
grant sprint; stack 2 keeps today's price checker (option (a) above); gold and bitcoin pause at a 3% gap between their two
price sources on testnet (today's 2% would have paused bitcoin once this week, at 2.09%).
Still open (needed before the phase named):
1. Borrow haircuts and limits for gold, bitcoin and foreign bonds (phase 3; a safety rule). Until then they carry none (100%).
2. Limits per asset kind in Stella's templates, replacing the single 25% cap (phase 2). **Decided 21 Dec, night: bitcoin at most 15%
   of a basket** ("at MOST 15%"), whatever per-asset limit the user sets; other kinds keep the 25% default. Built in the engine
   (`KIND_CAPS`); the on-chain policy has one per-asset cap and can't be upgraded, so it is enforced when baskets are built, not on
   chain. Like the World Reserve, price moves can carry it past 15% until rebalanced.
3. The templates and whose name is on them (phase 2).
4. The fee: keep 10% of what a basket earns?

Decided 21 Dec, night (price history for best and worst years, P2-F):
- **Testnet:** gold from the National Bank of Ukraine's open data, with attribution. Bitcoin from a free public endpoint (owner:
  "we will pay when we launch mainnet"): fetched by the engine at run time and shown only as computed figures with the source
  named; the raw prices are never committed to the public repo.
- **Mainnet:** one paid market-data licence covering gold, bitcoin and exchange rates, with permission to show figures to end
  users (a mainnet gate, with the other price items below).
- **Stella (owner, same night):** she must present options, keep the conversation going until the basket is settled, show exact
  facts (yield now, best and worst year, risk, who can freeze what) in a factual tone, and render cards in the chat where they
  help, not text only. To be planned and researched before building (the next piece after P2-F).

### Mainnet price design (owner, 21 Dec: "log it, we do that later for mainnet")
A fixed gap between two sources is the simplest rule, not the best. What real products do (to verify against their own
documentation before designing):
- **A median of three or more sources:** one bad source is outvoted, and a pause happens only when too few agree (MakerDAO's
  medianizer; Chainlink's own aggregation). With two sources any disagreement must pause, because neither can be trusted alone.
- **Gaps from each asset's own volatility:** the allowed gap follows how much the asset moves in the time between updates, so
  bitcoin gets a wider band than Treasuries and the band widens on volatile days, instead of one hand-set number.
- **A primary source checked against a backup:** Liquity reads Chainlink and falls back to a second source when Chainlink freezes
  or the two differ too much; Compound checked Chainlink against an exchange's time-weighted price and refused prices outside a band.
- **The cautious price instead of a pause:** on a small disagreement, value collateral and withdrawals at the lower price and
  deposits and debt at the higher one (our basket already prices withdrawals cautiously); pause only on a large one.
- **Confidence ranges:** Pyth publishes each price with a plus-or-minus range; products refuse a price whose range is too wide.
Likely design for mainnet: three or more independent sources read directly (RedStone, Chainlink, Reflector), a median, gaps
scaled to each asset's volatility, cautious pricing inside the gap, a pause only when fewer than two agree, the hourly move cap
(C5), and Chainlink read directly. Gold and the bonds need a second independent provider first.

## Log
- **21 Dec:** plan written from seven research agents; approved by the owner the same day. A separate agent is attacking it; its
  findings will be recorded here before any code. Grant draft: https://claude.ai/artifact/TXFccYT7aLUN837NPZAigE
- **21 Dec, build start:** three research agents (price feeds; every code change; Etherfuse on testnet) and a fourth that attacked
  the code plan. Corrections: the fee sponsor is admin work, not a blocker; a second price source waits 48 hours only once two
  agree (or when an existing source changes); phase 1 is 56-112 hours; the live proof uses a shared basket. None of the four safety
  gaps found (kind labels, the cash floor, "no crypto", feed limits) can lose money on today's contracts; each is fixed in stack 2.
  Etherfuse's business ramp can't take a contract as a customer today (phase 4 needs their answer; email draft in the notes).
  Started C1 on branch `feat/step20-stack2`.
- **21 Dec, evening:** built test-first, each with a mutation check: C1 registry (14 tests, 8 of 8), C2 policy (65, 4 of 4),
  S1 feeder profiles and dollar bond prices (45, 11 of 11), S2 several dollar-sized test markets (123, 7 of 7), S4 AI engine
  kinds (291, 5 of 5). C3 basket code written; its full suite and mutation check running. Price and Chainlink research recorded
  above; gold has one real source. An attack review of all of it is running. Nothing is deployed; nothing merged.
- **21 Dec, late:** C3 basket code done (exact registry kind, euro exception; 53 + 108 tests); C4 factory tests done (26 pass: a
  basket of dollars, gold, bitcoin, Mexican bonds and euros holds kinds 0, 7, 8, 9, 2). A deposit failure on the live app traced
  to storage rent (shared entries and Blend's 100-day rule) was fixed and released (PR #14), and the watchdog now prices a $1
  deposit into each shared basket every round (alarm at half the relayer's cap; not yet released). Running: end-to-end contract
  tests for each new kind on real Soroswap (C4b, a builder agent) and the stack-2 deploy script in plan mode (D1, a builder
  agent; nothing is sent until each step is reviewed).
- **21 Dec, evening: stack 2 deployed on testnet** (testnet/stack2_deploy.py, steps 1-9, each checked before the next).
  - Code: registry 59ef1227, policy 60a97dd7, basket bc70ba95, factory 3736dde8.
  - Contracts: registry 2 CCACF6WR…; policy 2 CDSG26KI…; factory 2 CCOZZT47… (full ids: contracts.s2_* in testnet/state/config.json)
    (same price checker, fee, cap, keeper and route as today, new registry, policy and basket code).
  - Assets: test gold CDE52J3M…, test bitcoin CDBYL6VC… (labelled test stand-ins on chain; separate issuer names); the registry
    holds USDC, USTRY, CETES, TESOURO, test gold, test bitcoin with their kinds and who can freeze each (read from issuer flags).
  - Prices on today's price checker: test gold 3,661.79 (RedStone XAUm and Reflector XAU, both relayed; the Reflector source has
    74 hours for weekends), test bitcoin 45,147.61 (RedStone and Reflector read directly), CETES 0.0598, TESOURO 0.2279.
  - Markets on Soroswap, all within 0.1% of the price checker: test gold and test bitcoin $5,000 a side, TESOURO $4,000,
    CETES about $2,640 (the old mispriced CETES pair was brought to fair value with one 78 USDC swap). Test USDC was bought with
    friendbot XLM (22,000 at 0.459 XLM each; testnet/buy_test_usdc.py).
  - Found and fixed while running it: the script parsed an API token in keys.json as a seed and printed its value locally (now
    only Stellar seeds are read; the token should be rotated); balances were read by code alone and an empty second "USDC"
    hid 23,583 (now code and issuer); a hair-width shortfall refused a market (now 0.1% tolerance).
  - Not yet: the services that keep the relayed prices fresh (D2; the two Etherfuse sources go stale 3 hours after the first
    price), the fee sponsor for factory 2 (C6), the first shared basket (its mix is the owner's), the app (A1).
- **21 Dec, attack review of the code** (separate agent): nothing changes the live stack or live services on merge (live baskets'
  stored kinds, the USTRY relays, the keeper's state, stack 1's AI engine all checked). Fixed the same evening: (1) the basket
  checked "no safer haircut" instead of "the registry's kind", so bitcoin could be stored as gold and get gold's numbers once
  they differ; now the kind must match exactly, with one exception (a cash asset held as a euro government bond, as in the live
  euro basket); (2) the test-market helper could lose its day record when a second market failed; (3) a stale exchange-rate source
  could date a bond price back and stop the feed. Noted for later: bond prices can move 3% per 30-minute run with no second
  source to check them (C5 or a second provider); no bitcoin relay profile (testnet reads bitcoin directly); freeze records live in
  the registry's instance storage, so every registry read loads them (fine at testnet size; revisit for mainnet).
- **21 Dec, attack review** (separate agent, verdict "fix"): seven claims corrected above (the backtest used mixes part A can't
  build; the vault can't reach the deeper market; issuers' freeze powers; access demand is for assets Stellar lacks; the legal
  posture; the estimate). Added: interviews before part A; safety settings for volatile holdings need the owner (rule 6).

- **21 Dec, D1 deploy script** (`testnet/stack2_deploy.py`, branch `feat/step20-d1-deploy`, nothing sent): plan mode by default, `--send STEP`
  one step at a time, testnet only; 52 tests, 9 of 11 mutation checks caught. Found while reading the chain (read-only): (1) the price
  contract cannot read Reflector's testnet FX feed directly (it cross-rates through the feed's own USDC key; the FX feed has none and its
  base is USD), so the plan's "gold from Reflector XAU read directly" does not work: both gold sources are relayed, and the Reflector FX relay
  (`reflector_fx`) is not built yet; (2) pools of $150 a side serve swaps of about $1 inside a 100 bps slippage limit, so baskets cannot trade
  in them; (3) the liquidity account needs a trustline for CETES and TESOURO before the old pair's fix swap or any order-book buy (found by
  simulating the swap: Soroswap's swap itself is fine).

- **21 Dec, evening: phase 1 released** (owner: "proceed with … releasing into main and everything").
  - **The World Reserve** (CBGYOPIQ…, `testnet/stack2_world.py`), stack 2's first shared basket:

    | Holding | Target | Band |
    |---|---|---|
    | USDC | 45% | 40-55% |
    | USTRY | 10% | 5-15% |
    | CETES | 5% | 0-10% |
    | TESOURO | 5% | 0-10% |
    | Test gold | 20% | 15-25% |
    | Test bitcoin | 15% | 10-20% |

    - Constella's default limits are unchanged: 25% per asset, 30% per issuer (Etherfuse is 20% here), a 10% cash floor and 0.5% slippage.
    - The first draft put Etherfuse exactly at its 30% cap (the target-equals-cap trap). A separate agent's review made it more cautious.
    - The signed policy is `testnet/baskets/world_reserve_policy.json`. It was seeded with $50 and whitelisted on the fee sponsor.
  - **PR #15 merged** (services and app). The services env was pushed: 81 variables, including `EXTRA_FEEDERS` and the five relay keys.
    - CORS answers the app's origin.
    - The five new relays all ran in their first minute: four posted, and the RedStone gold relay found its price already on chain.
    - The app was deployed from `main`, and its live `/config.json` lists the stack-2 contracts.
    - GitGuardian flagged the three Etherfuse test files: the "secrets" are public Solana mint addresses (USDC, CETES, TESOURO, USTRY).
      This is a false positive; marking it on the GitGuardian dashboard is the owner's call.
  - **The keeper filled the World Reserve in about 6 minutes.**
    1. 13:03 UTC: the first fill was refused, SLIPPAGE_EXCEEDED. The test-bitcoin market sat 0.24% off fair, and with the 0.3% pool fee that is
       over the basket's 0.5% limit. The rule held.
    2. 13:06: the keeper bought four holdings.
    3. 13:07: the market helper moved gold and bitcoin back to fair.
    4. 13:09: the keeper bought the bitcoin.
    5. On chain afterwards: $22.54 USDC, 4.64 USTRY, 41.6 CETES, 10.9 TESOURO, 0.00271 test gold and 0.000166 test bitcoin, about
       45/10/5/5/20/15.
  - **Found after release, fixed and released the same hour:**
    1. **PR #16, keeper.** Every storage renewal failed ("'L' format requires 0 <= number <= 4294967295").
       - Cause: one transaction extended three new code entries at once. The 89.7 KB basket code alone cost 427 XLM on testnet to go from
         6.9 to 60 days, and together they priced above the largest fee a transaction can carry (about 429 XLM). The transaction crashed
         while being signed.
       - Fix: every renewal is now priced before it is signed (refused above 250 XLM), code is renewed one entry per transaction, and an
         over-priced extension is cut down to what fits.
       - Live: 15 due, 0 failed. The basket code now has 59.9 days left.
    2. **PR #17, watchdog.** The deposit-fee alarm read 0.174 XLM for the Euro basket and 0.189 for the World Reserve. A real deposit,
       signed for 60 ledgers as the app does, costs 0.080 and 0.095.
       - Cause: the watchdog's simulation was sent by another account, so the depositor's signature had an open expiry, and its nonce was
         priced as if it lived a month (+0.095 XLM).
       - Fix: the deposit is now priced with the depositor sending it. The threshold is unchanged.
       - Live: Cash 0.017, Treasury 0.017, Euro 0.080, World 0.094 XLM. The watchdog shows 344 checks with 0 failing.
  - **Live as a new user on the deployed app** (`VAULT_KEY=s2_vault_world HOLD_SECONDS=420 node e2e/vault.cjs`): PASS.
    1. A passkey sign-up, then 100 test USDC from the faucet.
    2. The basket page showed who can freeze each holding:
       - USDC: "Its issuer can freeze it".
       - USTRY, CETES and TESOURO: "can freeze it and take it back".
       - Test gold and test bitcoin: "can't freeze it, take it back, pause it or change it".
    3. A $10 deposit. The keeper put it to work at 14:18 UTC (5 trades).
    4. After 7 minutes, the whole position was withdrawn in dollars. Zero XLM was paid by the user.
  - **C6 done on chain** (`testnet/sponsor_room.py`; 8 tests, 6 of 6 mutation checks caught).
    - The plan said "untrust v1 and v2". Checked first: neither can list its baskets (no `vault_count`), and **v1 made the Cash Reserve**,
      the app's main shared basket. Retiring v1 would have stopped sponsorship for it.
    - So v3 was retired instead: it lists all five of its baskets, and each was whitelisted on its own first.
    - Stack 2's factory was whitelisted itself (so creating a basket on it can be sponsored) and then trusted.
    - The sponsor now trusts today's factory, v1, v2 and stack 2's factory. After every call the script checked that the Cash Reserve,
      the Treasury Reserve, Blend's basket, the World Reserve and the five v3 baskets were still covered.
    - Found while checking: the Euro basket was never covered (OPEN-ISSUES; the app does not offer it).
  - **Mainnet note:** rent on large code entries is a real running cost (about 0.09 XLM per KB-day on testnet today). Price it per contract
    before launch.
  - **Still to do:** C6 (the fee sponsor trusts factory 2, so people can create their own stack-2 baskets), Stella and `/api2` for the new
    assets (phase 2), and borrowing (phase 3).
- **21 Dec, night: phase 2, everything that does not wait on the owner** (branch `feat/step20-phase2`, 7 commits). Every piece was
  written test first and mutation-checked; the plan was attacked by a separate agent before building (findings above).
  - **P2-C, `/api2`:** a second engine reads stack 2's registry. Only one engine may use the paid model (`LLM_STACK`, default 1),
    so the model's spend caps never double. Engine 2 has its own switched-off assets.
  - **P2-E, the app:** it can make new baskets on stack 2 once its config says `new_basket_stack: 2`.
    - Every draft carries its stack and is created only on that stack's factory.
    - My baskets reads both factories.
    - The relayer may sponsor creating a basket on factory 2: a six-holding basket costs 1.26 XLM to create, under the 12 XLM cap.
  - **P2-A, the engine facts:** each new asset carries its own exposure (MXN, BRL, XAU, BTC), so none enters a basket unless asked
    for.
    - "100% gold" now answers with the nearest mix.
    - An unmet split names the limit it runs into.
  - **P2-B, the reading** (the rules, Stella's model reading, the engine's no-euros switch and the differences list). Every
    misreading the review found is now a test.
    - Named shares land within 0.05 points of the number asked.
  - **P2-D, Stella on stack 2:** she knows what exists, who can freeze it, what isn't offered, and what can go wrong. Every example
    sentence in her prompt is built by the engine in a test. Stack 1's Stella is unchanged.
  - **The app's rule text** no longer promises that a holding can never pass its cap.
  - **Tests:** engine 335, app 149, supervisor 13, testnet scripts 80, keeper 134, relayer 87, watchdog 33, feeder 50.
  - **Not switched on:** new baskets stay on stack 1 until the owner decides the price-history question (P2-F: a price-fall case for
    gold and bitcoin is needed before people make baskets with them) and P2-G (limits per asset kind).
- **21-22 Dec, night: phase 2 released, and new baskets are made on stack 2.**
  - **Releases:**
    - PR #20: the engine and `/api2`.
    - PR #21: the past range (P2-F).
    - PR #22: today's Stella made ready for stack 2.
  - **The switch:** `LLM_STACK=2` on Railway and the app's `new_basket_stack: 2`, flipped together. Rollback is both, together.
  - **Live proof, as a new user on the deployed app** (`e2e/world.cjs`):
    1. The new user asked Stella for "mostly dollars, 20% in gold and 10% in bitcoin, at least 20% instantly available".
    2. The engine built USDC 44.9%, US Treasuries 25%, test gold 20% and test bitcoin 10%.
    3. Before signing, Stella showed the past: best 12 months +20.1% (Sep 2023 to Sep 2024), worst -7.5% (2022), and every holding at
       its own worst year -9.0%. It was labelled hypothetical, never a forecast.
    4. One passkey signature created the basket CD6YCKQ7… on stack 2's factory. It is sponsored through the factory trust (C6),
       so the user paid no network fee.
    5. The user deposited $10, and the keeper bought the 20% test gold.
- **22 Dec, correction:** the log above says test gold and test bitcoin are both labelled on chain. They were not: both labels were
  written to one data key on the shared issuer account, so test bitcoin's replaced test gold's (found by the grant-forms agent).
  - Fixed: one key per asset in `stack2_deploy.py` (with a test).
  - On chain, tx 44805d77…: `constella_test_standin_TGOLD` and `constella_test_standin_TBTC` were written, and the old shared key
    was removed.

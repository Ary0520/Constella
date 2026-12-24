# Cohort plan (the current plan)

**Written 19 December 2026. Covers 19 to 30 December.** This is the plan in force. If an older plan disagrees with
it, this one wins. Update the "Status" column and the log at the bottom in the same commit that changes the work.

## The promise
By **25 December**: a person can borrow USDC against a basket on Stellar testnet, inside the app, and pay it back.
By **30 December**: five people outside the project have tested the app, and the grant form is ready for review.

## Day by day, 21 December 2026 to 17 January 2027 (written 21 Dec, 13:00 IST)
Nothing has been sent, edited or posted by the owner yet. "Claude" = built and tested here; "Owner" = only the owner can do it.
| Day | Claude | Owner |
|---|---|---|
| Sun 21 Dec | Deliverable 1 proof page (`docs/deliverables/`) with the transaction links; a captioned screen recording of a real loan in the live app (proof video + the X clip); `docs/PITCH.md` and README rewritten to the new story | Finish the X profile; post D1 and pin it; read the grant draft and comment on it |
| Mon 22 Dec | **12:50 IST: switch on the basket code** (`vault_wasm.py activate`), check both shared baskets, then a new user on the live app: deposit, take everything "as it is", the loan again. Then: a button for people to upgrade their own older baskets | 22:30 IST: one reply during the "Stellar 2026: Unwrapped" livestream |
| Tue 23 Dec | Website and app words to the new story (deploy needs the owner's yes); one-page business model redone (no "10% of borrow interest") | D2 post; introduce Constella in the Stellar developer Discord |
| Wed 24 Dec | Grant form revised from the owner's comments; traffic counts for the website and app (evidence the later form asks for) | Reply to the revised grant draft |
| Thu 25 Dec | Deliverable 1 pack final: page, video, links | Send it to the mentor; D3 post |
| Fri 26 Dec | Step 20 part A broken into tasks; a proposal for the borrowing limits of gold and bitcoin baskets (a safety setting: owner decides); drafts of the Etherfuse and Centrifuge requests | Build log #1 (D5); decide the borrowing limits; send the partner requests |
| Sat 27 Dec | DoraHacks text rewritten (new story, what was built 14-29 Dec, what is not real yet); a new 2-3 minute walkthrough video (the old one tells the dollar story) | Check the video |
| Sun 28 Dec | Every material checked against the checklist below; final fixes | Update the DoraHacks entry; post D8; grant form final with the mentor |
| Tue 30 Dec, 01:30 IST | DoraHacks closes (29 Dec, 20:00 UTC) | Entry updated before this |
| 30 Dec | Cohort ends: plan, log and open issues brought up to date | Five conversations or tester sessions done (P2) |
| 4-10 Jan | Grant sprint week 1 (if approved): new asset registry and price setup; Mexican and Brazilian bonds; labelled test gold and bitcoin with two price sources each; best and worst 12 months from a stored price history | Weekly build log; interviews keep going |
| 11-17 Jan | Week 2: Stella with a risk choice, best and worst year, who can freeze what, templates; app screens; attack review; live proof | Weekly build log |
| 18-31 Jan | Weeks 3-4: borrowing against gold and bitcoin baskets with a forced sale tested; Etherfuse sandbox buying and redeeming at fund value; exits for every asset; the price-move cap; evidence pack | Weekly build log; evidence for the grant |

## Materials checklist (the new story everywhere)
The story: own a piece of the world from your wallet; see the best and worst year before signing; borrow instead of selling. Never
"keep your money safe", "invest in US bonds", "interest", "safe" or a promised return. Say what is live and what is coming.
| Material | Where | Due | Status |
|---|---|---|---|
| Pitch (canonical text) | `docs/PITCH.md` | 23 Dec | To do |
| README, docs index, architecture summary | `README.md`, `docs/README.md`, `docs/ARCHITECTURE.md` | 23 Dec | To do |
| Website | `prototypes/landing/index.html` (deploy with the app) | 24 Dec | To do |
| App words: Welcome, Onboarding, Vision, Facts, Stella | `app/src/screens/*`, `app/src/core/stella.ts` | with STEP-20 A | To do |
| Stella: prompt, assets, best/worst year | `services/ai-engine` | with STEP-20 A | To do |
| Deliverable 1 proof: video, links, one page | `docs/deliverables/DELIVERABLE-1-BORROW.md` | 25 Dec | Page written 21 Dec; video: the owner records it |
| Grant form (Statement of Work) | blank in Downloads ("Document from Aryan.pdf") | draft 24 Dec | To do |
| One-page business model (says "10% of borrow interest", wrong) | Downloads PDF | 24 Dec | To do |
| DoraHacks description | Downloads txt, then the DoraHacks page (owner posts) | 28 Dec | Rewritten 23 Dec, waiting for the owner to paste it |
| Demo video | old v4 tells the dollar story | owner decides: re-record or a short new cut | Ask |
| Launchpad build plan (already sent 16 Dec) | Downloads txt | only if the mentor asks again | Note |
| Customer development plan | Downloads PDF | later months | Collect evidence |

## The open question: who is this for? (raised by the owner, 20 December)
The owner is right that as a yield app it doesn't hold up. Checked the same day:
| On $1,000 for a year | Earns |
|---|---|
| Our usual basket (60% cash, 15% lending at about 0%, 25% Treasuries), after our fee | about $8 |
| The Treasury token alone (grew at 3.6% a year, 3 to 20 Dec) | about $36 |
| A basket with 80% Treasuries, after our fee | about $26 |

- The low number is our own default: one cap of 25% per asset treats US Treasuries like any risky token. Changing it is a safety
  decision for the owner, needs a second issuer, and can't be shown at size on testnet (test Treasuries are nearly sold out).
- A loan costs about 4.1% a year. It suits short gaps ($1,000 for two weeks is about $1.57), and is not a reason to join.
- What others don't offer is rules that nobody can break. Whether anyone wants that is **not known**: no user has been asked.
- **Next:** five conversations before building more features. Don't pitch "invest in US bonds" or yield.

## Hard dates
| Date | What |
|---|---|
| 21 Dec | Lending market live on testnet, first loan made by a script. **Done 19 Dec** |
| 25 Dec | Deliverable 1 finished, with a video and transaction links. The grant form is drafted |
| 29 Dec, 20:00 UTC | DoraHacks "Stellar Hacks: Full Orbit" closes. A secondary source says only work done 14 to 29 Dec counts |
| 30 Dec | Cohort ends (the exact end date was not confirmed on the mentor call) |

## How every step is done
1. **Research first, from live sources:** the code, the chain, official docs. Write down what was checked and when.
2. **Prove it wrong.** A separate agent gets the claim and the evidence locations, not our reasoning, and tries to break it.
   Only what survives is built on.
3. **Test first:** a failing test, then the fix, then a mutation check that the test can fail.
4. **Prove it for real:** on live testnet, as a new user, not only in unit tests.
5. **Commit small and push the branch.** Merging to `main` deploys the services, so the owner approves every merge.
6. **Update this file.** A plan nobody updates is a stale plan.

Borrowing needs its own short plan, approved by the owner, before any code is written for it.

## The work, in order

### Step 1: Stella tells the truth (19 to 20 Dec)
Nobody outside the project should test the app before this is done.

| # | Problem (evidence in OPEN-ISSUES.md) | Done when | Status |
|---|---|---|---|
| 1.1 | Her reply is cut off at the 1,200-token limit, so the app says "I'm having trouble thinking" | The cause is measured, not guessed. 40 live turns in a row, including exact-percentage requests, with no cut-off | **Live 19 Dec.** Cause: hidden reasoning used up to 983 of the 1,200 tokens. 40 of 40 turns complete, twice |
| 1.2 | She promises a mix the engine won't build (said 35% lending, built 15%; said 60% Treasuries, build failed) | She knows the real limits. For ten requests with exact numbers, what she says matches what is built, or she says what differs | **Live 19 Dec.** The engine compares and the app shows it. Ten requests checked |
| 1.3 | "Can you lose my money?" gets a canned non-answer | She gives a short, honest answer about the real risks. Promises of safety are still blocked | **Live 19 Dec.** She already answered honestly; our filter deleted it |
| 1.4 | The "where the basket differs" list is jargon and lists things that don't differ | Only real differences, in plain words | **Live 19 Dec** |

### Step 2: Baskets that work for a new user (20 Dec)
| # | Problem | Done when | Status |
|---|---|---|---|
| 2.1 | The Treasury target (25%) equals its cap (25%), so a good price or a rise in the bond makes the vault reject the rebalance | A new basket fills when the pool trades slightly above or below the oracle price. No safety rule is loosened | **Live 19 Dec.** On testnet the old plan is rejected (error 27), the new one fills the basket (tx 0673af26) |
| 2.2 | A new account lands on an empty basket, and test USDC is offered only on the basket page | A new account can get test USDC from Home | **Live 19 Dec.** A new account got $100 in 5 seconds on testnet |
| 2.4 | Our test Treasury pool is small (about 2,000 a side) and drifts after each purchase, so a tester's $100 can get stuck. Only about 454 more test USTRY is on sale | A bounded script keeps the pool near the oracle price during testing | **Script done** (`testnet/pool_tender.py`), run by hand. Still to do: run it on a schedule |
| 2.3 | The watchdog alerts on one failed read, and nothing checks that the app loads | It alerts only after repeated failures, and it checks the app | **Live 19 Dec.** It also never cleared old alarms, and a failed read could crash it |

| 2.5 | Passkey accounts expire on the network after about 30 days without use, and restoring one costs more than our relayer is allowed to pay, so the user is locked out | An account left alone for months still works, at no cost to the user | **Done 19 Dec, live.** The keeper renews every account it knows: expired entries went from 14 to 0 |

### Step 3: Borrow against a basket (20 to 25 Dec). Deliverable 1
| # | Work | Done when | Status |
|---|---|---|---|
| 3.1 | Research and a short plan: [STEP-18-BORROWING.md](STEP-18-BORROWING.md) | The owner approves the plan | **Approved 19 Dec** |
| 3.2 | Deploy the market and list the shared baskets as collateral **before** activating it | Pool status is active, and the contract addresses are in the repo | **Done 19 Dec** |
| 3.3 | First loan by script: post collateral, borrow, repay, take the collateral back | Four transaction links | **Done 19 Dec** (in STEP-18) |
| 3.4 | Borrow and repay screens, with a passkey account and no network fees for the user | A new passkey user does the full loop in the live app | **Done 19 Dec, live** (PR #11) |
| 3.5 | Unsafe cases: borrowing too much, stale prices, liquidation | Each one is refused or handled, with a test | **Done 19 Dec** |
| 3.6 | Evidence: a short video, transaction links, a short write-up | Someone non-technical can follow it | To do |

**Known facts (16 and 18 Dec 2026):**
- In a contract test on Blend's real mainnet code, a pool became active with 1,000,000 of our own test BLND and 25 USDC.
  **Done on testnet itself on 19 Dec.**
- On Blend, interest does not go to the pool's owner. It goes to the backstop, who carry the first losses.
- Once a Blend pool leaves setup, adding a collateral token takes a week. So every basket must be listed first.
- Each user's basket is its own token, so a pool can only hold a few shared baskets. (Borrowing against gold and bitcoin
  baskets is grant deliverable 2, approved 21 Dec; see STEP-20.)

### Step 4: Measure and show (by 25 Dec)
| # | Work | Done when | Status |
|---|---|---|---|
| 4.1 | Simple, privacy-friendly traffic counts for the website and app | Daily visits and the steps where people stop are visible | To do |
| 4.2 | Our own receipt for each transaction, read straight from Stellar | It works when the public explorer is down | To do |
| 4.3 | Show what is happening: "check your phone", "buying Treasuries", "done" | No screen looks frozen for more than a few seconds | To do |

### Alongside: people (40% of the time)
| # | Work | Who | Done when | Status |
|---|---|---|---|---|
| P1 | Send the plan to the mentor's group | Owner | Sent | Owner chose to wait (19 Dec) |
| P2 | One recorded conversation with a likely user, then five testers. Likely first users (research, 21 Dec, untested): people holding stablecoins in their own wallets outside the US and EU, e.g. Latin America, Nigeria, Turkey, Southeast Asia | Owner (handles outreach himself, 21 Dec) | Recording by 25 Dec, five sessions by 28 Dec | To do |
| P3 | X account, Stellar Discord introduction | Owner | Live, first post | Started 19 Dec |
| P4 | DoraHacks submission, with the "built during this hackathon" section filled in | Both | Submitted before 29 Dec, 20:00 UTC | To do |

### Step 5: Grant form (draft 24 Dec, final 28 Dec)
- **Current (23 Dec): the sprint plan is [MAINNET-BETA.md](MAINNET-BETA.md), and form version 3 is with the mentor.** The deliverables
  and the budget in the two points below are replaced by it.
- **Drafted 21 Dec:** [Constella Instawards Statement of Work](https://claude.ai/artifact/TXFccYT7aLUN837NPZAigE) (a shared doc
  the owner reviews and pastes into the form). Its open items are listed at its end (name, email, chapter lead, budget).
- Deliverables, approved 21 Dec: (1) **baskets of the world's assets** (bonds of three countries, labelled test gold and bitcoin,
  two price sources each, best and worst year before signing), (2) **borrow against them** (limits from history, a forced sale run
  end to end), (3) **fair-value buying and exits** (Etherfuse sandbox, "as it is" exits, an hourly price-move cap). Borrowing
  against shared baskets (finished 19-20 Dec) is shown as prior work. Budget proposed: $3,600 by outcome.
- Budget by outcome, not by tools. No marketing, events, bounties or paid users.
- Customer evidence is a separate form for later months, but we collect it from now: a recorded demo, a user test,
  interview notes, traffic.

### Step 6: After deliverable 1: STEP-20 (approved 21 Dec)
The build plan is [STEP-20-BROADER-BASKETS.md](STEP-20-BROADER-BASKETS.md): part A on testnet (bonds of three countries,
labelled test gold and bitcoin, Stella with a risk choice and the best and worst year, borrowing against them, Etherfuse's
sandbox), part B partners (owner sends, Claude drafts), part C mainnet conditions. Its grant deliverables are in Step 5.
Kept from the earlier list, to fit in where they help: a short walkthrough the user starts; one picture of where the money
sits and who issued each token; one confirmation for all rules; templates with a named author (replaces the manual builder).
Dropped on 21 Dec: the payday split ("nobody would give it", owner).

## Decisions
| Date | Decision | By |
|---|---|---|
| 12 Dec | Pitch to savers, not to people who already hold tokenized assets (replaced 21 Dec by STEP-20) | Owner |
| 16 Dec | Five outside testers, not fifteen | Owner |
| 18 Dec | First customers: web3 freelancers and builders paid in crypto (reopened 21 Dec: to test in conversations) | Owner, on the mentor call |
| 19 Dec | One price: 10% of what a basket earns, shown as the only price. Monthly plans are for teams only | Proposed, not yet confirmed |
| 19 Dec | Stella and basket fixes come before borrowing | Owner |
| 20 Dec | Contract change for stuck baskets: steps, exit as it is, daily loss limit; 48-hour notice started | Owner |
| 21 Dec | Not a yield or dollar-savings app; no payday split; India is not the main market | Owner |
| 21 Dec | STEP-20: baskets of the world's assets with their best and worst year; labelled test gold and bitcoin on testnet | Owner |
| 21 Dec | Grant deliverables 2 and 3 become "baskets of the world's assets" and "borrow against them" | Owner |
| 21 Dec | Every material is updated to the new story; nothing left behind (checklist above) | Owner |
| 21 Dec | Start STEP-20 now, not with the grant sprint | Owner |
| 21 Dec | Stack 2 keeps today's price checker (the NAV oracle) on testnet. The hourly price-move cap and reading Chainlink directly are built into mainnet's fresh contracts | Owner |
| 21 Dec | Gold and bitcoin pause when their two price sources differ by more than 3% (testnet). Mainnet: a better method, researched first (STEP-20, "Mainnet price design") | Owner |
| 21 Dec | Who can freeze each asset is recorded on chain, in the registry | Claude (design choice, reported) |
| 21 Dec | The registry also gets the kind CorporateCredit (10), so a later credit asset needs no new registry | Claude (reported) |
| 21 Dec | The button for people to upgrade their own older baskets moves to stack 2 (all 20 older baskets hold test money only) | Claude (reported) |
| 21 Dec | Railway on the Hobby plan ($5 a month, $5 of usage included). The 30-day trial ended about 13:30 IST and stopped every service until the owner paid; back at 15:04 IST, all checks passing | Owner |
| 21 Dec | Released PR #14: deposits never pay the rent of shared storage. A $5 Cash Reserve deposit was refused (FEE_TOO_HIGH, 0.32 > 0.30 XLM; 0.174 of it rent): the keeper now renews each basket's shared entries and keeps its Blend entries above Blend's 100-day rule. Same deposit now 0.016 XLM (0.002 returning). Services redeployed (CORS checked), app deployed, live deposit-and-withdraw walkthrough passed. Two failed test runs left about $200 of test money and one $25 test loan in the Treasury Reserve under accounts whose keys are gone (harmless; the walkthrough now keeps its key) | Owner approved |
| 21 Dec | The World Reserve is stack 2's first shared basket: USDC 45, USTRY 10, CETES 5, TESOURO 5, test gold 20, test bitcoin 15 (Constella's default limits; the mix was made more cautious after a separate review) | Owner approved |
| 21 Dec | Released step 20 phase 1 (PR #15: services and app for stack 2) and two fixes found within the hour (PR #16 keeper renewals priced before signing; PR #17 the watchdog prices deposits as users send them). Services env pushed, CORS checked, app deployed. Details: STEP-20 log | Owner approved |
| 21 Dec | Bitcoin at most 15% of any basket, whatever other limits the user sets | Owner |
| 21 Dec | Price history: testnet uses the National Bank of Ukraine's open gold data and a free bitcoin endpoint (computed figures only, raw prices never published); mainnet pays for one licence covering gold, bitcoin and exchange rates | Owner |
| 21 Dec | Stella must present options, converse until the basket is settled, show exact facts in a factual tone, and render cards where they help; planned and researched before building | Owner |
| 22 Dec | Stella's option cards (built, tested, on branch feat/stella-v2-s1) are held unreleased for the grant, with the other deliverable-1 candidates | Owner |
| 22 Dec | Until the grant starts (4 Jan): non-grant work only (step-19 switch-on, fixes, open issues, polish, user conversations). Grant deliverables 2 and 3 are not built before then | Owner |
| 22 Dec | The grant budget needs a full rework around a mainnet product: every service and launch cost audited and calculated (service names stay out of the form, per the mentor), before the SOW is final | Owner |
| 23 Dec | Mainnet belongs in the grant, with at least one asset besides USDC. Nothing is removed for mainnet: each asset and feature gets a per-network switch | Owner |
| 23 Dec | Grant draft v3: a capped, invite-only, clearly unaudited mainnet beta with USDC and USTRY; CETES is the next asset (table in OPEN-ISSUES, "Mainnet: which assets are ready"). It changes STEP-20's "mainnet only after an outside audit" for this small beta only | Owner (sent to the mentor 23 Dec) |
| 23 Dec | USTRY relies on one price source (RedStone) for now, in the small capped beta: an exception to the two-source rule | Owner |
| 23 Dec | Grant deliverable 2 also covers Stella's option cards (built, to be finished and released) and building a basket by hand, on testnet with every asset, switched off on mainnet until personal baskets open there. Total stays $3,000 with a detailed breakdown; sprint start 30 Dec | Owner |
| 23 Dec | A simple testnet/mainnet switch inside the app, so people can still try everything that isn't ready for mainnet. Planned for the grant sprint, not built before it (MAINNET-BETA.md) | Owner |
| 24 Dec | The Instawards program is reported paused for months (the devrel told the group; owner passed it on, no written notice seen). The grant sprint of 30 Dec has no funding date. What to do with the work held for it is an open owner decision | Reported |

## Older documents: what is stale
| Document | Trust it for | Don't trust it for |
|---|---|---|
| `docs/plans/NEXT.md` | What was built in November | The order of work. Row 9 says borrowing waits for BLND from the Blend team; it doesn't |
| `docs/build-spec/roadmap/ROADMAP.md` | Long-term direction | Dates and gates |
| `docs/build-spec/business/` | Fee limits (10% of profit, 0.20% a year) | Who the first customer is, projections, prices |
| `testnet/blend.py` (header) | How the current pool was made | "Needs ~75k USDC of backstop" applies only to Blend's official test BLND |

## Log
- **19 Dec, evening:** plan written, then checked by a separate agent, which found seven missing steps in the borrowing
  work. They are now in STEP-18. Steps 1, 2.1, 2.2 and 2.3 are
  live (pull request 10, approved by the owner). Checked on the live app as a new user: sign-up to a filled basket in
  160 seconds, 60.1% dollars, 15.0% lending, 24.9% Treasuries. A second agent reviewed that code and found four mistakes; all are fixed with tests. Found on the
  way: "no euros" used to build a 100% euro basket.
- **19 Dec, night:** borrowing approved and built the same evening. The market is live on testnet and the first passkey loan is
  done, two days ahead of the plan. Four independent agents worked against it: one on what borrowers need, one on the plan, one
  hunting bugs (four found, fixed), one attacking it (two weaknesses fixed, the rest listed for mainnet in OPEN-ISSUES).
- **19 Dec, late night:** borrowing released (PR #11, services `4692a3bd`, app bundle `index-B9RVZn32.js`). Checked on the live site
  as a new user: sign up, deposit $100, borrow $25, pay $10, pay the rest, everything unlocked; on chain the position is empty
  (`0ed0d214…` borrow, `c367d2c9…` close). One fault found: for about 4.5 seconds after closing, the old loan stayed on screen under
  "Paid in full". Display only. Fixed and live the same night (PR #12, bundle `index-D56zW_4w.js`); the whole loan passes on the
  live site, and the test now fails if it comes back (`b06e509c…` borrow, `c74563bc…` close).
- **20 Dec:** found that baskets jam on a thin market, both going in and coming out. Cause proven, basket filled, contract, bot, alarm
  and app changed, attacked twice, proven live on fresh baskets. The 48-hour notice ends 22 Dec, 12:50 IST. Details in STEP-19.
- **20 Dec, afternoon:** released (PR #13). Checked live as a new user: money in and out, and the whole loan. The faucet had run dry because
  of our own tests; refilled, and it is now an alarm.
- **21 Dec:** research (seven agents) showed no safe 6-7% on dollars and little evidence for a payday split; the owner rejected both
  and chose a broader product: baskets of the world's assets with their best and worst year (STEP-20, approved). Every material
  is to be updated (checklist above).
- **21-22 Dec, night:** STEP-20 phase 2 released (PRs #19-#22). **New baskets are made on stack 2:** Stella knows gold, bitcoin
  and Mexican and Brazilian bonds, and shows each basket's past range before signing. A new user built and funded a world basket live
  (STEP-20 log). Next: Stella v2's options and cards (`docs/plans/STELLA-V2.md`).
- **23 Dec, evening:** released PR #23 (owner approved): automatic storage renewal and early rent warnings. Tests 837 passed, 3
  skipped; an independent review found nothing blocking. Live: the first pass renewed the two entries that were low (0.06 XLM), the
  sponsorship limits are unchanged, CORS checked, only the eight new settings pushed. The test CETES market was 70% under fair value
  (someone outside sold about 40,000 test CETES into our public pool); our liquidity was taken out and put back at the oracle price.
- **23 Dec:** the mid-program build update is submitted (owner). Grant draft v3 is sent to the mentor for review (owner); the chapter lead's name and the video link are still to come. Mainnet
  findings and the asset table are in OPEN-ISSUES. Waiting: the deliverable 1 video (25 Dec).
- **21 Dec, evening:** STEP-20 phase 1 is live on testnet.
  - Stack 2 (bonds of three countries, labelled test gold and bitcoin, and who can freeze each) and the World Reserve, its first
    shared basket. The keeper filled it in 6 minutes.
  - Released as PRs #15, #16 and #17. Two bugs were found in the first hour and fixed the same hour: keeper renewals were priced
    above what one transaction can carry, and the watchdog over-read deposit fees by 0.095 XLM.
  - Next: C6 (people create their own stack-2 baskets); at 12:50 IST on 22 Dec, the STEP-19 basket code is activated; then
    phase 2 (Stella and `/api2`). Details are in the STEP-20 log.
- **22 Dec, night: the shared dollar baskets froze on testnet rent.** Testnet passed its storage target and rent rose about 340
  times; the step-19 code activated at 12:50 had 4.6 days of rent, so every deposit and withdrawal tried to top it up and was refused.
  Paid ahead by hand (to 15 days) and fixed for good on `ops/rent-safety` (not merged; the owner approves the PR): the keeper renews
  waiting code and what a deposit reads, steps and keeps a daily budget; activation refuses under 30 days of rent; the watchdog
  alarms near a storage target. Not grant work; no contract, relayer cap or app change. Details in OPEN-ISSUES.
  SDF raised testnet's storage target to 9 GB at 18:40 UTC and rent fell to 0.05 XLM per KB-day; the relayer caps the owner had
  raised for the spike were set back to normal at ~20:00 UTC, and sign-up, deposit and withdraw (Cash and World), borrow, repay and
  unlock all passed live at the normal caps.

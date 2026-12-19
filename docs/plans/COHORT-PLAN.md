# Cohort plan (the current plan)

**Written 19 December 2026. Covers 19 to 30 December.** This is the plan in force. If an older plan disagrees with
it, this one wins. Update the "Status" column and the log at the bottom in the same commit that changes the work.

## The promise
By **25 December**: a person can borrow USDC against a basket on Stellar testnet, inside the app, and pay it back.
By **30 December**: five people outside the project have tested the app, and the grant form is ready for review.

## Hard dates
| Date | What |
|---|---|
| 21 Dec | Lending market live on testnet, first loan made by a script |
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
| 1.1 | Her reply is cut off at the 1,200-token limit, so the app says "I'm having trouble thinking" | The cause is measured, not guessed. 40 live turns in a row, including exact-percentage requests, with no cut-off | To do |
| 1.2 | She promises a mix the engine won't build (said 35% lending, built 15%; said 60% Treasuries, build failed) | She knows the real limits. For ten requests with exact numbers, what she says matches what is built, or she says what differs | To do |
| 1.3 | "Can you lose my money?" gets a canned non-answer | She gives a short, honest answer about the real risks. Promises of safety are still blocked | To do |
| 1.4 | The "where the basket differs" list is jargon and lists things that don't differ | Only real differences, in plain words | To do |

### Step 2: Baskets that work for a new user (20 Dec)
| # | Problem | Done when | Status |
|---|---|---|---|
| 2.1 | The Treasury target (25%) equals its cap (25%), so a good price or a rise in the bond makes the vault reject the rebalance | A new basket fills when the pool trades slightly above or below the oracle price. No safety rule is loosened | To do |
| 2.2 | A new account lands on an empty basket, and test USDC is offered only on the basket page | A new account can get test USDC from Home | To do |
| 2.3 | The watchdog alerts on one failed read, and nothing checks that the app loads | It alerts only after repeated failures, and it checks the app | To do |

### Step 3: Borrow against a basket (20 to 25 Dec). Deliverable 1
| # | Work | Done when | Status |
|---|---|---|---|
| 3.1 | Research and a short plan: our own Blend v2 deployment on testnet with our own test BLND | The owner approves the plan | To do |
| 3.2 | Deploy the market and list the shared baskets as collateral **before** activating it | Pool status is active, and the contract addresses are in the repo | To do |
| 3.3 | First loan by script: post collateral, borrow, repay, take the collateral back | Four transaction links | To do |
| 3.4 | Borrow and repay screens, with a passkey account and no network fees for the user | A new passkey user does the full loop in the live app | To do |
| 3.5 | Unsafe cases: borrowing too much, stale prices, liquidation | Each one is refused or handled, with a test | To do |
| 3.6 | Evidence: a short video, transaction links, a short write-up | Someone non-technical can follow it | To do |

**Known facts (16 and 18 Dec 2026):**
- In a contract test on Blend's real mainnet code, a pool became active with 1,000,000 of our own test BLND and 25 USDC.
  Not yet done on testnet itself.
- Once a Blend pool leaves setup, adding a collateral token takes a week. So every basket must be listed first.
- Each user's basket is its own token, so a pool can only hold a few shared baskets. Private baskets are deliverable 2.

### Step 4: Measure and show (by 25 Dec)
| # | Work | Done when | Status |
|---|---|---|---|
| 4.1 | Simple, privacy-friendly traffic counts for the website and app | Daily visits and the steps where people stop are visible | To do |
| 4.2 | Our own receipt for each transaction, read straight from Stellar | It works when the public explorer is down | To do |
| 4.3 | Show what is happening: "check your phone", "buying Treasuries", "done" | No screen looks frozen for more than a few seconds | To do |

### Step 5: Grant form (25 to 28 Dec)
- Fill the blank Statement of Work once. Three technical deliverables, each with why it matters and what is out of scope.
- Deliverables: (1) borrow against shared baskets, (2) borrow against your own private basket, with warnings and
  liquidation, (3) manual basket builder and editing rules later.
- Budget by outcome, not by tools. No marketing, events, bounties or paid users.
- Customer evidence is a separate form for later months, but we collect it from now: a recorded demo, a user test,
  interview notes, traffic.

### Step 6: After deliverable 1
1. **Walkthrough:** gentle, skippable, started by the user. Four stops: your money, Stella, your rules, where your money
   sits. Other pages explain themselves the first time they open.
2. **Where your money sits:** one picture, plus who issued each token.
3. **One confirm for all five rules,** instead of five clicks.
4. **Manual basket builder** without the AI.
5. **Payday split** (tax, emergency, savings): ask users first. Build only if they want it.

## Decisions
| Date | Decision | By |
|---|---|---|
| 12 Dec | Pitch to savers, not to people who already hold tokenized assets | Owner |
| 16 Dec | Five outside testers, not fifteen | Owner |
| 18 Dec | First customers: web3 freelancers and builders paid in crypto | Owner, on the mentor call |
| 19 Dec | One price: 10% of what a basket earns, shown as the only price. Monthly plans are for teams only | Proposed, not yet confirmed |
| 19 Dec | Stella and basket fixes come before borrowing | Owner |

## Older documents: what is stale
| Document | Trust it for | Don't trust it for |
|---|---|---|
| `docs/plans/NEXT.md` | What was built in November | The order of work. Row 9 says borrowing waits for BLND from the Blend team; it doesn't |
| `docs/build-spec/roadmap/ROADMAP.md` | Long-term direction | Dates and gates |
| `docs/build-spec/business/` | Fee limits (10% of profit, 0.20% a year) | Who the first customer is, projections, prices |
| `testnet/blend.py` (header) | How the current pool was made | "Needs ~75k USDC of backstop" applies only to Blend's official test BLND |

## Log
- **19 Dec:** plan written. Nothing in steps 1 to 6 is built yet.

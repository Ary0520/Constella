# Step 19: every deposit gets invested (20 December 2026)

**Status: version 2, after two separate agents attacked version 1. Rows say what is built. Nothing is live.**

## The promise
Money put into a basket is invested in the mix the person was promised, at a fair price. If part of it has to wait, the
person is told before they deposit and can see it afterwards. Nothing gets stuck without us knowing.

## What went wrong
| Fact | Evidence |
|---|---|
| The shared Treasury Reserve was not invested for 13.6 hours, 97% cash for the last 11.7 | Keeper log, 19 Dec 15:26 to 20 Dec 05:00 UTC |
| The **first** $100 deposit failed: our small test pool had moved, so $25 of Treasuries cost about 1.7% too much. Each later deposit made the gap bigger | Same log |
| One leg that can't trade blocks all the others, even lending, which needs no market | `planner.py`, `leg()` raises |
| Smaller trades are refused by the contract: every holding must end above its signed minimum | `policy` `check_holdings`, live `validate` returned code 7 |
| Two euro baskets are stuck for the same reason. The test euro pool is drained: 3,040 USDC against 7 EURC | Scan of all 27 baskets, 20 Dec |
| No alarm fired | The watchdog has no check for it |
| We knew on 26 Nov and shelved it, assuming deep mainnet markets | OPEN-ISSUES |

Filled on 20 Dec by a one-time sale in our own test pool (owner's yes): 60.1 / 15.0 / 24.9%, tx `39926ff9…`.

## What the real market looks like (mainnet, read live 20 Dec)
| Market | Size | One buy within 0.5% of fair value |
|---|---|---|
| Soroswap, the only one we can use today | 46,500 USDC / 43,000 USTRY | about $90 to $170, depending on where its price sits |
| **Aquarius** | 1,099,000 USDC / 1,016,000 USTRY | about $4,600. A $199 buy costs 0.10% |

Aquarius risks: one account holds 91% of that pool. Selling there costs 0.53% to 0.61%, over our limit, so exits must be planned.
Pools refill slowly: after large trades about half the move was undone in a week.

## The bigger problem the review found: money can't always get OUT
Checked live on 20 December, on a person's $100 basket and on the shared Treasury Reserve:
- **47% can leave at once** ($46.69 of $99.92; $402.53 of $859.21). That is the cash above the signed 25% floor.
- After that the basket is 25% cash, 47% Treasuries, 28% lending. The keeper must sell to bring it back, but the signed limits accept
  only one big sale, and the market refuses it. **The other 53% waits, lending included.**
- Even when each sale works, every round frees only about 47% of what is left.
- On mainnet, selling on Aquarius costs 0.53% to 0.61%, over our 0.5% limit at any size, so it would jam there too.
- The app says "You can withdraw any time". That is not true for these baskets today.

`VAULT-DESIGN.md` planned "redemption in kind" for large exits. It was never built.

## What changed in this plan
The first version removed the signed minimums. It works for deposits (contract test `without_minimums_…`), but two reviewers showed it
leaves exits stuck, makes the signed document say something different from the chain, and needs every owner to sign again.
**Dropped.** The contract rule below fixes both directions and changes nothing people signed.

## Part 1: now, on testnet (the same code mainnet will use)
| # | What | How we know it works | Status |
|---|---|---|---|
| 1 | **Vault rule: "inside the limits, or closer to them".** A rebalance may end outside a limit only if no holding ends further out than it started, none that was inside leaves, and at least one gets closer by a real amount. Price rule, caps and floor still apply to everything that was inside them | Contract tests both ways (fill and empty), attack tests, mutation checks | To build |
| 2 | **Take your share as it is.** A holder can always take their part of the dollars, the Treasuries and the lending directly, with no market and no price needed. This is what makes "withdraw any time" true | Contract tests, then a live full exit by a new user | To build |
| 3 | **A daily limit on value lost to trading,** in the vault. Closes `known_gap_…` (a stolen keeper key) | That test turns into a refusal | To build |
| 4 | The keeper fills and empties in steps, each holding on its own, at a price close to the quote, with its own hourly and daily limits | 92 tests, 9 mutation checks | **Built, not live.** Needs row 1 |
| 5 | An alarm when a basket gets nowhere for an hour, or a market is far from fair value | 25 tests; on testnet it finds the stuck euro basket and the drained euro market | **Built, not live.** Emails are off: no mail settings. Also add: can a normal sale still pass? |
| 6 | The app says before a deposit what will wait, shows what is waiting, and never promises more than the basket can pay out | Unit and browser tests | Started (`core/room.ts`) |
| 7 | Our small test pools are set for buying or selling as needed, with a separate key that holds little test money. Never on mainnet | Runs for a day without a person | To build |
| 8 | Euros switched off on testnet in Stella (not in the registry: that would block baskets that hold them) | Real-model test | To build |

**How new code reaches baskets:** an upgrade waits 48 hours. We sign for the shared baskets. People's own baskets are upgraded by their
owner with one confirmation. New baskets get it from the factory after its own 48 hours.

## Part 2: before mainnet
| # | What | Why |
|---|---|---|
| 1 | Aquarius as a second route, after reviewing its admin powers and audits | 24 times deeper than Soroswap |
| 2 | Deposit limits that follow what the market can take, lowered by themselves when a large holder leaves | Growth no faster than we can invest |
| 3 | The new deposit pays its own trading cost (at most about 0.125%) | Today everyone already in the basket shares it |
| 4 | Verify our company with Etherfuse and ask: does the API fill at fair value on Stellar, what is the minimum, can a contract receive? | Their help page says Stellar orders are filled from the market, so it may not help |
| 5 | Targets a little under their caps (for example 20% with a 25% cap) | At 25/25 any withdrawal puts Treasuries over the cap |

## Rules that don't move
The 0.5% price rule, the caps, the maximums, the cash floor, withdrawals, and loans against shared baskets.

## Log
- **20 Dec:** cause proven from the keeper's log; basket filled; two research agents; Aquarius pool checked on chain.
- **20 Dec, reviews:** the security review passed the first design with keeper limits (added). The second review found that exits jam (checked
  live, true) and that removing minimums would not fix them. Plan rewritten around a contract rule and taking your share as it is.

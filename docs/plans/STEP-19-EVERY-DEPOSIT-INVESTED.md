# Step 19: every deposit gets invested (20 December 2026)

**Status: plan, being attacked by separate agents. Nothing here is built unless the log says so.**

## The promise
Money put into a basket is invested in the mix the person was promised, at a fair price. If part of it has to wait, the
person is told before they deposit and can see it afterwards. Nothing gets stuck without us knowing.

## What went wrong
| Fact | Evidence |
|---|---|
| The shared Treasury Reserve sat about 97% in cash for 13 hours | Keeper log, 19 Dec 15:26 to 20 Dec 05:00 UTC |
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

## Part 1: now, on testnet (the same code mainnet will use)
| # | What | How we know it works |
|---|---|---|
| 1 | **Signed rules stop forcing a minimum.** Each non-cash holding: minimum 0. Cash: maximum 100%. Targets, maximums, caps, the cash floor and the 0.5% price rule do not change. The contract already treats this as less risk and applies it at once. New baskets are signed this way; the shared Treasury Reserve is amended. **Needs the owner's yes: it removes a signed minimum** | Contract test on the real Soroswap code: fills in ten steps, still refuses anything over the maximum |
| 2 | **The keeper fills in steps.** Each holding is handled on its own, so a dead market never blocks the others. Each buy is the largest that meets the same 0.5% rule, with a smallest useful trade and a pause between steps, so fees don't eat the basket | Unit tests, mutation checks, dry run, then live |
| 3 | **The keeper stops offering the full 0.5%.** It asks for a price close to the live quote, so nobody can trade ahead of it and take the difference | Unit tests |
| 4 | **An alarm:** a basket off its target for over an hour, or one of our pools more than 2% from fair value | Unit tests, then a real alarm on the stuck euro basket |
| 5 | **The app tells the truth before and after.** Before: "About $X of this can be invested right away; the rest waits in dollars." After: how much is invested and how much is waiting, and why | Unit tests, browser test |
| 6 | **The test pools are looked after automatically,** with a separate key that holds only a little test money. Never on mainnet | Runs for a day without a person |
| 7 | **Euros are switched off on testnet** until their market works. Stella says so instead of promising them | Real-model test |
| 8 | Our own browser tests take their money back out at the end. They caused most of the pile-up, and only about 220 test Treasuries are left on sale | Browser test |

## Part 2: before mainnet
| # | What | Why |
|---|---|---|
| 1 | Aquarius as a second route, after reviewing its admin powers and audits | 24 times deeper than Soroswap |
| 2 | A daily limit on value lost to trading, in the contract | Only the end of a rebalance is checked today, so a stolen keeper key could trade back and forth (test `known_gap_…`) |
| 3 | Deposit limits that follow what the market can take, lowered by themselves when a large holder leaves | Growth no faster than we can invest |
| 4 | The new deposit pays its own trading cost (at most about 0.125%) | Today everyone already in the basket shares it |
| 5 | Verify our company with Etherfuse and ask three questions: does the API fill at fair value on Stellar, what is the minimum, can a contract receive? | Their own help page says Stellar orders are filled from the market, so it may not help |

## Rules that don't move
The 0.5% price rule, the caps, the maximums, the cash floor, withdrawals, and loans against shared baskets.

## Log
- **20 Dec:** cause proven from the keeper's log; basket filled; two research agents; Aquarius pool checked on chain.

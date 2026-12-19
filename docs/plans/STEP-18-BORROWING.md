# Step 18: borrow against a basket (deliverable 1)

Written 19 December 2026, before any code, then attacked by a separate agent that simulated the steps on testnet. Its
corrections are included. Waiting for the owner's approval. Dates are in [COHORT-PLAN.md](COHORT-PLAN.md).

## What the user gets
Someone with a shared basket taps Borrow, sees how much they can safely borrow, confirms once with their passkey, and
receives USDC. The basket keeps earning while it is locked. They repay any time and get the basket back.

## Design
- **A separate lending market on testnet, running Blend v2's own published code.** The official testnet Blend needs a large
  amount of its test BLND, which we could not get. Our own copy uses a test BLND we issue ourselves.
- **Collateral: two shared baskets.** The Cash Reserve (exists) and a new shared Treasury basket (60% dollars, 15% lending,
  25% US Treasuries). Private baskets are deliverable 2, because a pool has to list each basket token separately.
- **The price** comes from the Collateral Passport feed, which returns no price when a basket can't value itself. No price
  means no borrowing.
- **The lender** is a Constella test account that supplies USDC. Baskets can't lend into this market, because the price
  oracle accepts only the official Blend factory.

## Facts, checked 19 December 2026
| Fact | Source |
|---|---|
| The five Blend contracts are already installed on testnet, byte for byte the code in `contracts/testkit/testdata/blend` (78 to 170 days of storage left), so nothing needs uploading | testnet, read live |
| A pool goes active when (BLND in the backstop)^4 x USDC >= 10^25. 1,000,000 BLND with 25 USDC passes; with 8 USDC it fails | Blend `backstop/pool.rs`; our throwaway contract test, 16 Dec |
| A collateral token is added at once while the pool is in setup, and after a one-week wait later | Blend `pool/config.rs` |
| The borrow limit is collateral x its factor x the factor of the borrowed asset. Anyone can liquidate as soon as debt passes that limit: there is no gap between "can borrow" and "can be liquidated" | Blend `health_factor.rs`, `user_liquidation_auction.rs` |
| A partial liquidation must leave the loan between 1.03 and 1.15 times covered. The auction improves for the buyer over 400 ledgers (33 minutes at 5 seconds a ledger) | Blend `user_liquidation_auction.rs`, `auction.rs` |
| Our relayer can pay for `submit` on the pool after a whitelist entry, an allow-list entry and a fee cap (the default cap is 0.1 XLM) | `relayer`, `fee-sponsor`, `testnet/render_env.py` |
| Creating the backstop and the factory at addresses computed in advance works, and neither needs the emitter | simulated on testnet |
| Anyone can deposit into a basket made by our factory, and the keeper and fee sponsor pick it up without changes | simulated on testnet |
| Only `lp` holds test USDC; `admin` can't even receive it | testnet, read live |
| A price read costs about 13M instructions, a share transfer 16M, a plain `submit` 3M, against a limit of 400M. The whole loan in one transaction is still unmeasured | simulated on testnet |
| The test account holds 4,579 USDC. The Cash Reserve is listed in the Passport feed; no shared Treasury basket exists yet | testnet, read live |

## Tasks, in order
| # | Task | Done when |
|---|---|---|
| A | Create the shared Treasury basket through `create_vault_with_policy` (the older path sets no trading route, and adding one later takes 48 hours). Fill it with one deposit of about $60, then list it in the Passport feed, which is permanent | It holds about 25% USTRY and the feed returns a price |
| B | Deploy the market with a resumable script, signed by `lp`: test BLND, its BLND/USDC pool token, backstop, factory, pool. The backstop and the factory need each other's address, so compute both first from fixed salts | Every address is in `testnet/state/config.json` |
| C | While still in setup: add USDC and both basket tokens. **Basket tokens must be collateral only (`l_factor` 0).** Otherwise others could borrow the locked shares and the owner couldn't unlock them. Blend never allows setting this to 0 later | Three reserves listed, and borrowing basket shares is refused |
| D | Deposit the backstop (2,000,000 test BLND, 30 USDC), set the pool active, supply 2,000 USDC from the lender | Status 0, with USDC available |
| E | First loan by script with a **real passkey account**: lock, borrow, repay, unlock. Measure the true cost | Four links. Cost within the network's limits |
| F | Let the relayer pay for it: whitelist, allow-list, a fee cap (start near 1.5 XLM: the first `submit` simulated at 0.43 and the first share transfer at 0.33) | A passkey user with no XLM does E |
| G | App: show more than one shared basket (one is hard-coded today), borrow, see the loan's health, repay, unlock. **Full repayment must ask for slightly more than the debt,** because interest keeps adding up; the pool refunds the rest | Browser test plus a live run as a new user |
| H | Unsafe cases | See below |

**E comes before any screen is built.** The contract test used an unlimited budget and simulated signatures, so the real
cost of pool, feed, basket and oracle in one transaction is unknown. If it is too expensive, we learn it on day one.

## Safety rules
1. **The app stops well before the liquidation line.** It offers at most 80% of what the pool allows, and says what happens
   if the basket's value falls or interest builds up.
2. **Every number in the app is read from the pool,** never computed from a second copy of the settings.
3. **Never list a basket in a market it lends into.** Pricing it would call the pool from inside itself, which Soroban
   forbids. The new market is separate, so this holds.
4. **Nothing changes in the live contracts.** Everything is new or a setting.

5. **A pause locks collateral.** Pausing a basket stops its shares moving for up to 7 days. The borrower can still repay,
   but can't add or take back shares, and could still be liquidated. Don't pause a basket with loans against it.

## Unsafe cases (H)
| Case | Where it is shown |
|---|---|
| Borrowing over the limit is refused | Live testnet |
| Taking collateral out while the loan needs it is refused | Live testnet |
| Getting every share back after full repayment | Live testnet (no test covers this yet) |
| No price means no new borrowing | Contract test (exists). Live only if a feed goes stale |
| An unhealthy loan is liquidated | Contract test on Blend's real code. We can't move the bond's real price on testnet, and we won't add a fake price source to show it |

## Not in this step
Private baskets as collateral, borrowing euros, liquidation bots, mainnet.

## Business note
Blend doesn't pay the pool's owner a share of the interest. The share goes to the pool's backstop, the people who cover
losses first, through auctions paid in Blend's BLND/USDC pool token, and only once $200 of interest has built up. So "10% of borrowers' interest" is only ours if we fund the
backstop and carry that risk. Decide this before it goes into the grant form as revenue.

## Questions for the owner
1. Approve our own copy of Blend for testnet? (Recommended.)
2. Approve two shared baskets first, private baskets next? (Recommended, and agreed with the mentor's plan.)

# Open issues (must fix before mainnet)

Found 23 Nov 2026 while fact-checking the landing page against the code. Each one is
open until a fix is merged **and** a test proves it. Keep this list current; delete an
entry only in the commit that fixes it.

Fixed: #1 (device rule could propose a recovery) - 24 Nov 2026, smart-account `RecoveryRequiresRecoveryRule`.
Fixed: #2 (no recovery if every passkey is lost) - 1 Dec 2026: guardian recovery proven end to end on testnet, finish included, on old-code (CDG4NITV…, tx cf3ecc7c…) and fixed-code (CAE5P7SI…, tx 1a5c9fb2…) accounts; the finish call pays ~10 XLM code-TTL rent on testnet (relayer cap 12 XLM).
Fixed (1 Dec 2026, found by the app's regression run): the keeper's storage-rent renewal failed on every tick once vaults shared ledger entries (the RPC rejects duplicate keys), so no vault was renewed; users then paid the TTL extension (a redeem asked 4.1 XLM). Keys are now deduplicated (keeper test_rent.py); all 12 baskets renewed. Follow-up done 1 Dec: the watchdog now checks vault code lifetime, watches every factory basket and alarms at 15 days (keeper renews at 20); email delivery still waits on the SMTP app password.
Fixed: #3 (policy hash placeholder admin, band 500 vs 200) - 24 Nov 2026, `signer.onchain_terms` + real `owner`.
**Rolled out 26 Nov 2026 02:48 UTC:** the testnet account factory now deploys the fixed WASM `284b9a9e…` (verified =
local build of `9ceeaea`; new account CAMZMFZQ… runs it). Accounts created before keep the old WASM (no upgrade path
by design) - on mainnet every account will be created with the fixed code.

| # | Severity | Issue | Where | Done when |
|---|---|---|---|---|
| 4 | Low (UI) | Landing page on phones: the hero coin overlaps the copy and the nav buttons wrap. | `prototypes/landing/index.html` (media query at max-width 900px) | Hero readable at 390 px wide, verified by screenshot. **CLOSED 4 Dec 2026:** the coin sizes itself to the gap above the text on any screen; header on one line; steps, numbers, wormhole and footer fixed; checked at 360/390/430/768/1024 (no overflow, no text under the coin). App screens audited too (`app/e2e/responsive.cjs` PASS). |
| 5 | Medium (users can be locked in) | A paused basket blocks every exit (redeem, redeem_frozen, withdraw, transfers) and a pause has no time limit. For the shared Cash Reserve the admin is Constella, so an indefinite pause would trap users. Found 1 Dec 2026 while writing the facts page. | `contracts/vault-strategy` (pause, is_vault_paused checks) | **Fixed in code 1 Dec 2026 (D-T, d10f575):** a pause ends by itself after 7 days and no new pause for 7 days after any pause ends. **CLOSED 3 Dec 2026:** activated on testnet after the 48 h timelock (factory now deploys wasm b890b263…; the shared Cash Reserve upgraded and reports `pause_state`). Facts page wording updated. Users' own baskets created earlier keep their code until their owner (the user) upgrades. |

Also noted (not bugs, product gaps):
- **2 Dec 2026, testnet incident:** Reflector's testnet feed stopped updating (every asset, ~17.7 h stale). Our oracle
  needs both EURC sources, so the euro price fails closed: euro baskets show "unpriced", normal deposits/redemptions
  of them halt, the frozen-price exit still works - working as designed, external cause. Our ECB feeder is healthy (it
  stamps prices with the ECB publication time, once per business day). Same day the Soroswap USDC/EURC pool was
  drained (~2,650 USDC in for ~220 EURC: price 133 USDC/EUR); the keeper refused to trade on it (off-oracle). We held
  91 % of the pool: withdrew, arbitraged the rest back to the ECB rate, re-added with the owner's 120 EURC -> 153.5
  USDC / 141.1 EURC at 1.0877. Follow-ups: a watchdog check on our own pool vs the oracle (alert when > 2 % apart);
  a testnet price fallback policy is an owner decision (do not weaken the two-source rule silently).
- Keeper plans are all-or-nothing: one leg the market cannot take (e.g. a thin EURC pool) also blocks legs that need no
  market (Blend supply). Seen 26 Nov on vault CBVTIMFS... (Blend 0 % for that reason). **Checked 1 Dec: not fixable in the
  keeper** - the vault's post-trade check requires EVERY holding to end inside its band, so a plan that skips the EURC
  leg (leaving EURC at 0 % vs 34 %) is rejected whole. A fix needs a contract rule change ("each holding ends in band OR
  strictly closer to its target than before, never crossing it") - a redesign of the safety check itself; plan + red
  tests first, not rushed. Watch: on mainnet, deep markets make this rare.
- Euro-currency vaults need a EUR-based price feed on chain (the NAV oracle is USDC-based; the factory refuses
  other vault currencies). Until then a mostly-euro thesis stays in a USDC vault with the reason shown.
- Testnet Soroswap USDC/EURC depth is demo-scale (~240 EURC after the owner's faucet EURC was added on 25 Nov 2026): the keeper refuses
  larger EURC legs (correctly). More testnet EURC is needed for bigger baskets.
- (Resolved 23 Nov 2026) The AI model is now **on** for the hosted testnet services: `LLM_ENABLED=1`,
  `LLM_RUN_BUDGET_USD=1.00` per process run (falls back to the rules parser when spent). Verified live:
  `parse_source: llm+rules`.
- The draft-policy screen shows the on-chain terms but cannot yet bind them to a user's own vault.

## Follow-ups found 4 Dec 2026 (while moving to one domain)
- **Keeper rent gap (medium) - FIXED 6 Dec 2026 in code** (keeper renews KEEPER_SHARED_CONTRACTS/KEEPER_SHARED_WASM with the baskets; live once deployed and the env is pushed). Original note: the keeper renews each basket's storage, but not the SHARED code entries every passkey
  transaction touches (smart-account code, WebAuthn verifier code + instance). They fell to 3.7 days and every passkey
  transaction started paying the extension (~0.98 XLM), above the relayer's 0.3 XLM cap, so deposits failed
  (FEE_TOO_HIGH). Fixed by hand (extended to ~87 days; 116 testnet XLM paid by admin). Proper fix: the keeper renews
  these shared entries too (and the watchdog alarms on them); `threshold_policy` code has already expired (unused today).
- **Users paying storage rent (high) - FOUND AND FIXED 12 Dec 2026:** creating a basket asked for 18.15 XLM (relayer
  cap 7 XLM, FEE_TOO_HIGH) during a demo recording. Every Constella contract tops up its own storage when fewer than
  29 days remain, but the keeper only renewed at 20 days, so between 20 and 29 days the user's transaction paid (the
  shared vault code was at 21 days). Unblocked by hand (23 shared entries extended to 60 days, tx 8afa3f0a). Fixed:
  the keeper renews below 35 days to 60, also covers the vault factories / fee sponsor / collateral oracle / device
  registry, and the watchdog alarms at 30 days. This likely also explains the "fee estimate" note below.
- **Fee estimate (low, unexplained):** a redeem simulation from a fresh holder quoted 0.98 XLM while the same redeem
  executed for 0.015 XLM. After the extension above, the passkey deposit/withdraw e2e passes. Investigate if it recurs.
- **No persistent storage on Railway (medium, found 6 Dec 2026):** `/data` has no volume, so every deploy wipes the
  relayer's recovery mailbox (pending guardian approvals), bridge state (resume of in-flight transfers) and rate
  limits, and the keeper's state file. On-chain state is unaffected and CCTP mints cannot repeat. Fix: a Railway
  volume mounted at `/data` (owner approval: small monthly cost). Needed before the waitlist goes live. **FIXED 6 Dec 2026:** volume mounted at `/data`; persistence verified across a restart.

## Found 18-19 Dec 2026 (mentor demo, live logs, and a new-user walk through the live app)
**All fixed and live on 19 Dec 2026 (pull request 10), except idle passkey accounts, the last entry.**
- **Stella's reply gets cut off (high):** the chat model hits its 1,200-token limit, both attempts fail ("model output
  truncated at max_tokens"), and the app falls back to the rule-based reader ("I'm having trouble thinking right now").
  Seen on 18 Dec and again on 19 Dec on a first message that asked for exact percentages. Where: `services/ai-engine/src/api.py`.
- **Stella promises a mix the engine won't build (high):** she said "about 35% lent on Blend" and the basket had 15%; she
  said "60% in US Treasuries" and the build failed as INFEASIBLE (per-asset cap 25%). She isn't told the caps, and her
  one-sentence thesis drops the user's numbers. The "Where the basket differs" list doesn't mention it either.
- **"Can you lose my money?" gets a canned non-answer (high):** 3 of 3 tries on 19 Dec. The promise guard replaces her
  reply with "I can't promise outcomes like that". The facts page already has the honest answer.
- **The differences list is jargon (medium):** e.g. "Strictly excluded 'equity' category from portfolio constituents in
  accordance with mandate", and it lists items that don't differ ("100.0% USD -> 100.0% USD").
- **Treasury target equals its cap (high):** target 25%, cap 25%. If the pool sells slightly below the oracle price, or the
  bond rises, the holding lands over the cap and the vault rejects the rebalance (Error #27). A 15 USDC basket sat in cash
  for 80 minutes. Fix: leave headroom between target and cap, red test first.
- **New users hit a dead end (medium):** 14 clicks and 87 seconds lead to an empty basket; test USDC is only offered on the
  basket page, not on Home.
- **Watchdog noise (medium):** it alerts on one failed network read ("unreadable"), so a real alert would be lost. It
  should need repeated failures. It also doesn't check that the app itself loads (Vercel returned 500s briefly on 19 Dec).
- **Idle passkey accounts get locked out (high):** an account's contract and its code expire on the network after about 30
  days. The next action then has to pay to restore them (about 22 test XLM for an account on the older code), which is above
  the relayer's cap, so it fails. Found on 19 Dec on the owner's own account, one day after it last worked; both entries
  were restored and extended by 75 days by hand. Since 19 Dec the keeper also renews the first account code. It still
  does not renew each user's account. **Fixed in code 19 Dec:** the keeper now
  remembers every account, renews it at 35 days and restores what has expired.

## Borrowing market: security review, 19 December 2026
An independent reviewer attacked the market. The lent USDC can't be stolen through a basket's price: donations, first-deposit
tricks and moving our small Soroswap pool don't reach it. Two weaknesses were fixed the same day: the relayer had no limit per
person on sponsored actions, and one key did too many jobs on the public server (the faucet now has its own).

**Must be fixed before mainnet:**
- **Roles on one key (blocker):** the market's admin, lender, backstop and test-token issuer are one key. Split them, with a
  multisig for the admin.
- **A pause traps borrowers (high):** pausing a basket stops its shares moving for up to 7 days, so a borrower can't unlock and a
  loan can't be sold. Don't pause a basket with loans against it. Mainnet needs a rule in the contract.
- **No liquidation bot (high):** nobody sells an unhealthy loan automatically. On testnet our own lender would carry the loss.
- **The price feed's age is always "now" (medium):** `get_nav_conservative` stamps the current time, so a lender's staleness check
  never fires. The real protection is our oracle's own limits (3 hours and 26 hours per source). Stamp the oldest source's time.
- **Both Treasury price feeders are ours (medium):** mainnet needs independent keys and hosts.
- **No gap between the borrow limit and the sale line (medium):** the app stops at 70%, but someone calling the market directly can
  borrow right up to the line. List baskets below their recommended limit on mainnet.
- **One person can use up Stella's daily budget (medium):** `/chat` has a shared daily limit but none per person.
- **Thin Treasury market (high):** our baskets buy USTRY on Soroswap, whose mainnet pool held about 46,500 USDC and 43,000 USTRY
  on 20 Dec 2026. At our 0.5% limit that allows roughly $90 to $100 per purchase. Seen on testnet: the shared Treasury Reserve got
  eight $100 deposits, then needed $199 of USTRY at once; the keeper refused (correctly) and the basket stayed 97% cash. Its signed
  limits also forbid getting there in steps. Don't loosen the 0.5% rule. To solve before mainnet: invest each deposit while the
  basket is still inside its limits, in small trades; cap deposits by what the market can absorb; buy larger amounts straight from
  Etherfuse (needs company verification). Branch `fix/keeper-buys-in-pieces` (not merged) has the first part.
- **People can't always take everything out (blocker, testnet too), found 20 Dec 2026:** a basket with Treasuries pays out about 47% at
  once. The rest waits until the keeper can sell, and the signed limits refuse small sales, so it can stay stuck. Money is not
  lost. Don't say "withdraw any time" for these baskets until `docs/plans/STEP-19-EVERY-DEPOSIT-INVESTED.md` rows 1 and 2 are live
  (contract notice ends 22 Dec 2026, 12:50 IST).
- **Correction to the thin-market note above:** Aquarius holds a Treasury market of about $1.1 million a side (read on chain 20 Dec). Buying
  $199 there costs 0.10%. Selling costs 0.53% to 0.61%. We can't trade there yet.
- **Alarms reach nobody (medium):** the watchdog has no mail settings, so it only writes to its log.
- **People's own older baskets keep the old code (medium):** only their owner can upgrade, and the app has no button for it yet.
- **Leaving "as it is" when all price feeds lag (low):** new shares wait a day, so it can't be done in one go, but a patient person could
  still gain a little. Before mainnet, price deposits at the higher of the two feeds.

## Found 23 Dec 2026 (after releasing storage renewal)
- **Anyone can push our test CETES market off its price** (testnet, low). Test CETES comes from outside, so it can be sold into our
  public pool; baskets then can't sell CETES at a fair price. Fixed by hand on 23 Dec; it can happen again. The watchdog's
  `pool:CETES` alarm saw it, but alarms only reach the server logs.
- **Rent budget misses unconfirmed renewals** (low). A renewal that lands but isn't confirmed in time isn't counted in the day's
  budget (`services/keeper/src/constella_keeper/main.py`, `paid`). The reserve still holds from one round to the next.
- **The keeper's balance alarm (50 XLM) is below its rent reserve (500 XLM)**, so renewals stop before it fires (low). Raise the alarm
  above 500.

## Mainnet: which assets are ready (chain and market reads, 22 Dec 2026; re-check before use)
Our baskets trade only through Soroswap, in one direct pair, within a 0.5% price rule. The project rule is two independent price
feeds for every asset. Assets that aren't ready stay in the code, switched off on mainnet and live on testnet.

| Asset | Problem on mainnet | What we can do | Status |
|---|---|---|---|
| USDC | None found | Use it | Ready |
| US Treasuries (USTRY) | One real price source (RedStone, which mirrors Etherfuse's own price). Soroswap pool about $93k, so about $90-150 per buy | Owner accepted one source for now (23 Dec), with the hourly price-move limit; say so on the risk page; buy in small steps | Planned for the beta **on one price source** (owner, 23 Dec) |
| **Mexican bonds (CETES)** | The market is good (about $2.2M) but on Aquarius, which our baskets can't reach; the Soroswap pool is empty. Same single price source. Peso risk | **Build a small connector with Soroswap's interface that trades on Aquarius (no basket change expected; not built or tested yet), and find a second price source.** The connector would also open Aquarius's $2.2M USTRY pool | **Next in line**; a bonus in the grant sprint, not promised |
| Brazilian bonds (TESOURO) | Aquarius only, about $113k: selling $1,000 costs about 1%, over our 0.5% rule. Same single price source. Real (BRL) risk | Reuse the CETES connector once the market is deeper | Wait |
| Bitcoin (SolvBTC) | No direct USDC pair, only through XLM on Aquarius; the token contract carries a "migrating" flag; one key can pause or block it. Price feeds exist | Wait for the migration to settle, then a two-step route through the connector | Wait |
| Gold (XAUM) | The USDC pool holds $3.80; selling about $1,000 through the other pool loses about 8.6%. Both price feeds come from the issuer | Nothing to build; re-check when a real market exists | Not possible now |
| Euro (EURC), the fallback second asset | Three price feeds, but the Soroswap pool is only about $16k; Aquarius about $526k | Use it if USTRY becomes unusable | Fallback |

**Second price for the bonds (checked 23 Dec).** No second provider found: Pyth lists none of the three bonds, Chainlink has no bond
feed, and RedStone repeats Etherfuse's price. **Owner decision, 23 Dec: USTRY relies on RedStone alone for now.** The two-source rule still stands for every other asset. A
stop based on the Aquarius market price was proposed and not taken; revisit it before the caps are raised. Known risk: if RedStone
or Etherfuse publishes a wrong price, nothing independent catches it; the low caps and the hourly price-move limit (decided 21 Dec,
not built yet) reduce the damage.

USTRY, CETES and TESOURO can all be frozen or taken back by their issuer, also when a basket holds them.

### Other gaps before a mainnet beta (found 22 Dec)
- The app has no Send or Receive screen. Funds aren't locked, but a person can't move USDC to another wallet from the app.
- A pause blocks every exit for up to 7 days, and an upgrade can take effect during it.
- No per-network settings for assets and features, and no mainnet deployment script. The faucet, friendbot, explorer link and bridge
  ids are testnet values.
- Passkeys are tied to the web address. Accounts made on the current address won't work on `get-constella.xyz` (bought 23 Dec, not
  connected), so move before mainnet accounts exist.

## Found 21 Dec 2026 (step 20 phase 1 release)
Two bugs found in the first hour were fixed and released the same hour (PR #16 keeper renewals, PR #17 watchdog fee reading). Still open:
- **A large dollar exit can push a World Reserve holding over its cap (medium):** a dollar exit is paid from the basket's USDC, so the
  other holdings grow as a share. An exit of more than a fifth of the basket lifts gold (20%) past its 25% cap, sooner if gold has drifted
  up within its band. An exit of about a third lifts the Etherfuse bonds (20%) past 30%. The contract allows the exit, because it checks only
  the USDC on hand and the 10% cash floor (`check_redemption_liquidity`); exits over about 39% of the basket are refused by that floor.
  The keeper sells back down afterwards. A separate review on 21 Dec found that no mix of these assets avoids it. Leaving "as it is"
  (in kind) is not affected.
- **New code went live with almost no rent, and the shared dollar baskets froze (high) - 22 Dec 2026, fix on branch
  `ops/rent-safety`, open until merged:** testnet's live contract storage passed its 7 GB target and rent rose about 340 times (one
  more day for the 89.7 KB basket code: about 2,900 XLM). The Cash and Treasury Reserves had just been switched to the step-19 code,
  which had 4.6 days of rent left; the basket tops its code up to 7 days whenever it is used with under 6, so every deposit and
  withdrawal tried to pay that and was refused. The keeper renewed only code already in use, and gave up when not even its minimum
  renewal fit one transaction. Paid ahead by hand the same night, to 15 days (about 27,600 test XLM from friendbot in two runs). The fix: the
  keeper renews code waiting to be switched on, the token contracts and price entries a deposit reads, steps when a renewal is too
  large, and spends within a daily budget and above a reserve; switching code on refuses under 30 days of rent; the watchdog alarms
  near a network's storage target. SDF raised testnet's target from 7 GB to 9 GB at ledger ~6,388,230 (22 Dec, 18:40 UTC); rent
  measured 0.05 XLM per KB-day afterwards (mainnet is at 55% of its 3 GB target).
- **Testnet relayer caps were raised for the rent spike - CLOSED 22 Dec 2026, reverted:** by hand on Railway (~17:30 UTC), so people
  could still put money in and take it out while testnet's rent was ~340x normal: deposit 150 XLM, redeem 60 XLM, and the
  account-creation cap (ACCOUNT_MAX_FEE_STROOPS) raised too. SDF raised testnet's storage target from 7 GB to 9 GB at ledger
  ~6,388,230 (18:40 UTC) and rent fell to 0.05 XLM per KB-day, so at ~20:00 UTC RELAYER_FN_MAX_FEE was set back to exactly
  `testnet/render_env.py`'s values and ACCOUNT_MAX_FEE_STROOPS was deleted (back to its 3 XLM default). Live tests at the normal
  caps passed: sign-up through the app, deposit and withdraw in the Cash Reserve and the World basket, borrow, repay and unlock.
  Railway matches `render_env.py` again. The watchdog's `relayer-cap:revert` check stays, for any future override.
- **In a long rent spike, the testnet keeper's budget could not hold all our code (owner decision, if it happens again):** all our
  shared code totals about 580 KB, about 18,700 XLM a day to hold steady at the 22 Dec spiked price (the branch review's estimate),
  against a 4,000 XLM daily budget (`KEEPER_RENT_BUDGET_XLM_PER_DAY`, kept as is). The keeper renews what runs out first. Since
  testnet's target rose to 9 GB, rent is back to about 0.05 XLM per KB-day and the budget is ample. In a long spike, the choice is a
  larger budget funded from friendbot, or letting unused code (retired factories) lapse.
- **Rent on large code is a real running cost (medium, mainnet):** on testnet today the 89.7 KB basket code costs about 0.09 XLM per
  KB-day (427 XLM to extend it from 7 to 60 days). The keeper now renews it in steps it can afford. Before mainnet, price each contract's
  code rent and decide who pays.
- **The waitlist admin token should be rotated (owner):** the stack-2 deploy script once read it as a seed and printed its value into a
  local session log (fixed; nothing left the machine).
- **The Euro basket is not covered by the fee sponsor (low):** it was made by no factory we trust and was never whitelisted, so the relayer
  would refuse a passkey deposit into it (read 21 Dec). The app does not offer it (its shared list is the Cash Reserve, the Treasury
  Reserve and the World Reserve), and euro baskets wait until that market works (STEP-20 "Not building now"). Whitelist it before
  offering it.
- **Bitcoin's past prices come from free exchange data (owner decision, testnet only):** the engine fetches Coinbase Exchange's free
  public daily closes at run time (never committed) to show a basket's best and worst 12 months. Coinbase's terms allow personal
  or internal use. Before mainnet: one paid market-data licence covering gold, bitcoin and exchange rates that allows showing
  figures to users (STEP-20, "Decided 21 Dec, night").
- **Gold's past prices come from the National Bank of Ukraine's open data:** free to use with attribution, but the NBU builds its
  price from Bloomberg's rate, whose terms were not found. Covered by the same paid licence before mainnet.

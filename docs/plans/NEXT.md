# Next: from "safe USDC vault" to the founding-doc product

> **Superseded on 19 December 2026 by [COHORT-PLAN.md](COHORT-PLAN.md).** Kept as the record of what was built in
> November. The order of work and row 9 (borrowing waits on the Blend team) are out of date.

Written 23 Nov 2026. Source of truth for scope: the founding doc "Constella: Thesis-Driven Baskets of
Stellar's Real-World Assets" (30 Oct 2026) and `docs/build-spec/`. Open bugs: `docs/OPEN-ISSUES.md`.
Every step: red test first, mutation-test new rules, full gate (release build, workspace tests,
clippy -D warnings), commit, update docs and memory, and it must work for real on testnet.

## Where we are
Built and on testnet: registry, policy, multi-sleeve vault (dual NAV, fees, frozen sleeves, caps,
timelocks), private-vault factory, NAV oracle (multi-source, breaker, Reflector, RedStone, ECB feeder),
on-chain Collateral Passport views + collateral oracle, keeper (Soroswap, Blend), passkey accounts,
sponsorship, devices, wallets, AI engine (LLM on, guarded).

The core promise is NOT real yet: the optimiser has one hard-coded profile (Cash Reserve 85/15), so
every thesis becomes the same basket, and a drafted policy cannot become the user's own vault.

## Steps, in order

| # | Step | Why now | Done when |
|---|---|---|---|
| 1 | ✅ DONE 24 Nov: OPEN-ISSUES #1 (device rule can reach recovery) and #3 (policy hash) fixed, live on testnet API/console; factory WASM activation due 25 Nov 19:01 UTC | Safety and correctness; small | Red tests pass; hash == exact on-chain terms |
| 2 | ✅ DONE 24 Nov (D-O): fee model stays D-D; factory vault fees now set by Constella (creator alone gets the default; discounts need Constella's co-signature); new factory live on testnet | Contract change; easier before more vaults exist | Proven on chain: creator-only fee 0 refused |
| 3 | ✅ DONE 24 Nov (live on testnet; see STEP-03-THESIS-TO-VAULT.md): **Thesis -> your own vault, end to end**: draft -> review -> passkey signs -> factory creates a private vault -> `bind_policy` with the user as owner -> deposit | Makes the AI do real work; the first "it's Constella" moment | On testnet, a typed thesis produces a live vault the user owns, enforcing that thesis |
| 4 | ✅ DONE 25 Nov (D-P; live on testnet): **Real thesis-driven optimiser**: profiles out, constraints from the thesis (currency split, liquidity floor, issuer caps, liquidity tiers), HRP default, over every active registry asset | The founding doc's core | Different theses give different, explained baskets; infeasible ones say why |
| 5 | (25 Nov: Soroswap USDC/EURC pool deepened with the owner's faucet EURC to ~263 USDC / ~240 EURC; 3 priced sleeves USDC/EURC/Blend rebalanced live in CDAJDSXB. Larger EURC legs still exceed the 0.5 % slippage cap - fail closed.) Multi-asset sleeves on testnet: EURC sleeve live (needs Soroswap EURC depth), Blend EURC reserve, any real permissionless testnet RWA we can find (research: Etherfuse, Spiko, Franklin testnet tokens) | Baskets need more than USDC to be baskets | >= 3 priced sleeves rebalanced by the keeper |
| 6 | ✅ DONE 25 Nov (live on testnet, hosted keeper; EXECUTION.md): Flow netting: deposits buy underweight sleeves, withdrawals come from overweight ones | Founding doc 4.5; cheaper, fewer trades | Keeper trades only residuals |
| 7 | ✅ DONE 25 Nov (live on the hosted console): Simulation to spec: redemption ladder, depeg, issuer outage, history replay, worst exit time; explain = diff vs thesis | Founding doc 2.2 / 4.7 | Shown before every signature |
| 8 | ✅ DONE 1 Dec (finish proven on testnet on old- and fixed-code accounts; OPEN-ISSUES #2 closed). Account recovery (OPEN-ISSUES #2): guardians setup + recovery, sponsored | Users must not lose funds | Recover an account with a new device on testnet |
| 9 | Collateral Passport live: vault share listed in our Blend pool (needs BLND backstop: ask Blend team) | The headline metric | Borrow USDC against a vault share on testnet |
| 10 | ✅ DONE 25 Nov (functional, decent, prod-launchable; deep UI/UX design is a later owner-led phase): app/ live at https://constella-app-rho.vercel.app (testnet), all 5 browser flows pass with real passkeys; console retired (plan: STEP-10-PRODUCT-APP.md, D-R) Real product app (design from the landing direction; reuse sandbox passkey/chain/wallet code) | Replace the throwaway console | Every live flow above in the real UI |
| 11 | ✅ DONE 1 Dec: Bring USDC from another chain (Circle CCTP V2; STEP-11-BRIDGE-USDC.md) - live on testnet, 1 USDC Base Sepolia -> passkey account in 30 s, script + browser proofs pass | Users with USDC elsewhere stay in the product | 1 USDC from Base Sepolia lands in a passkey account via the app |
| 12 | ✅ DONE 1 Dec: Trust kit (STEP-12-TRUST-KIT.md) - public facts page + /facts.json, backing check per basket, admin powers stated exactly, honest FAQ | Market scan: trust is what treasuries need before depositing | Every contract, rule and power checkable by anyone |
| 13 | 🟡 1 Dec: Collateral Passport go-to-market - per-basket Passport in the app (risk sheet LTV, exit capacity, lender feed, listing status) + copyable lender listing kit, all read from chain. Next: pitch Templar + Blend with the kit; borrowing waits on the Blend backstop (BLND); compliant liquidation route before gated assets (Ascend-style) | The headline metric (share of AUM used as collateral) | A lender lists a Constella basket |
| 14 | 🟡 2 Dec: App redesign (docs/design/REDESIGN-BRIEF.md): every screen in the v2 system and live (Stella chat, onboarding, home, basket, passport, sign-in, bridge journey, account/assets/facts, loading states). Left: owner review; bridge journey not yet run with a real transfer | Instawards showcase | Every screen in the v2 system, all browser flows pass |
| 16 | ✅ LIVE 3 Dec (basket CBDFNYGH… holds USTRY bought by the keeper): Real US Treasury sleeve - Etherfuse USTRY on testnet (STEP-16-STABLEBOND-SLEEVE.md): priced from the bond's value (Etherfuse API feeder; RedStone on mainnet), seeded Soroswap pool, keeper-traded, chosen by Stella. CETES/TESOURO next | Founding doc baskets need real RWAs; Instawards demo; Etherfuse conversation | A basket made with Stella holds USTRY, bought by the keeper within its rules |
| 15 | ⏸ PARKED 2 Dec: Stella Research (docs/plans/STELLA-RESEARCH.md) - agentic research that ends in a basket. Resume after step 14 with a DEEP RESEARCH pass first | Owner: grows use cases and users, interconnected with baskets | Phase 1: Stella answers with cited live data |

## Mainnet track (after the above)
External audit; multisig admin (threshold policy) + KMS keys; SEP-57 gated share class + KYC reuse
(needed for BENJI, USDY, Spiko); issuer mint/redeem adapters; indexing and treasury reporting; partner
SDK (W-addresses: Bell passed 23 Nov 2026 - test a W destination against our sdk-28 vault first); ML-DSA admin
verifier once soroban-sdk 30 is stable; watchdog email; capped mainnet beta. See RESEARCH-UPDATES section 1.

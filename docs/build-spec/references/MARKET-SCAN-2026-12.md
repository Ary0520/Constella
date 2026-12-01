# Market scan - 1 Dec 2026 (what others cracked, what Constella should adopt)

Owner asked (30 Nov - 1 Dec): what can we adopt from Spield and from 2026 products on Stellar and elsewhere. Three research
passes (Stellar ecosystem; market leaders on all chains; Spield site + source). Numbers are as reported by the cited
source on the date given - recheck on the live dashboard before using any in a pitch.

## The gap is real and still open
- Stellar RWAs ~ $3.5-4B; only ~0.1% (~$4.2M) is used as lending collateral, almost all on Templar; Blend holds ~$10K of
  RWA collateral; gated funds (Spiko, BENJI, WisdomTree) sit in no smart contract.
  https://www.redstone.finance/research/next-phase-rwa-stellar-2026/ · https://cryptobriefing.com/stellar-rwas-top-4-billion-defi-low/
- RedStone's list of what's missing: approved liquidators, wrapper/vault-level risk ratings, more SEP-40 feeds - i.e. the
  Collateral Passport. Nobody found does "thesis -> rule-bound RWA basket -> collateral".

## Stellar projects (2026)
| Project | What | Traction (source) | Adopt |
|---|---|---|---|
| Templar | Borrow USDC vs XLM/RWAs (deJAAA, deJTRSY, CETES, USTRY); RWA markets 1 Apr 2026 | $12.3M on Stellar, ~all Stellar RWA collateral (DefiLlama 16 Nov) | First lender to pitch the Passport to; deJAAA ~95% LTV shows tight wrappers get accepted |
| DeFindex (PaltaLabs) | Vault SDK for wallets (Beans, Hana, xPortal, Soroswap) | $18.3M TVL (DefiLlama 17 Nov) | Distribution through other apps' UIs |
| Upshift / Gami Labs | Curated institutional vaults on Blend etc. | Upshift $550M peak multichain, $10M Series A; Gami $23.6M on Stellar | Named curator + live risk monitor + investor reports |
| Ascend (PSG Digital Labs) | Permissioned credit vaults with a Distressed Disposal Facility | SDF $1M investment (May 2026) | A defined liquidation route for gated collateral |
| For Yield | EURC vaults, performance fee, MiCA PSCA filed | SCF #44 $144K; self-reported EUR 7-8M off-chain | Nearest EU competitor for EURC treasuries |
| Wellspring | Business treasury dashboard, idle USDC -> Blend | SCF #41 $100K; no traction reported | Closest to our buyer; yield inside a treasury tool |
| Tezoro | USDC yield aggregator, gas-free rebalancing | SCF #42 ~$144K; testnet | Competes with our keeper |
| Figure YLDS | Regulated yield-bearing stablecoin on Stellar (May 2026) | - | Candidate basket asset |
| Agent hackathon (DoraHacks, ~600 hackers) | Agent Card, PennyAgent, MandateRegistry: "AI proposes, contract policy decides" | zero | Public story matching our design |
Risk lesson: Blend Pools V2 lost $10.97M on 22 Feb 2026 to oracle manipulation of USTRY on a thin order book
(https://defillama.com/protocol/blend-pools-v2). Builder residencies (McLeod Ganj, Goa, Jaipur, Delhi/Pune/Kolkata sprints)
have no published winners we could find.

## Market leaders, all chains
- Tokenized treasuries ~ $14.9B (rwa.xyz, Oct 2026). BUIDL ~$2.3-2.7B, USYC ~$2.5B, USDY $2.15B, Spiko $2.7B AUM + $90M
  raise (largest RWA issuer on Stellar, $1.55B). Why: trusted issuer + regulated wrapper + big allocators.
- Curated vaults: Morpho curators Steakhouse $2.0B, Sentora $2.0B, Gauntlet $1.5B; Coinbase Lend (Morpho + Steakhouse)
  passed $500M in-app; risk tiers "Prime" / "Higher yield". Why: distribution in an app people use + accountable curator.
- Fixed rate: Pendle TVL $13.4B (Sep 2025) -> ~$1.0B (Nov 2026) once points ended. Real fixed-rate demand is smaller
  than incentive-driven demand.
- Company treasuries: Meow, Stable Sea (sweeps into WisdomTree WTGXX), Fireblocks Earn, karpatkey (non-custodial via Safe
  + Zodiac Roles, $191M). Why: automatic sweeps + permissions the client controls.
- AI agents managing money FAILED: Giza shut its agents (TVL < $2M, token -98.7%), Almanak $171M -> ~$220K.
- RWA as collateral works where it exists: BUIDL as exchange collateral (Binance, Deribit), Aave Horizon ~$540M.
- Failures to avoid: AI with discretion over funds; recursive/opaque collateral (Stream Finance $93M loss, ~$284M
  exposure across curators); TVL bought with points.

## Spield (spield.live, source github.com/Suryashish/spield_protocol)
- Pendle-style PT/YT split of Blend yield + a fixed-rate vault. The fixed rate is set by the admin (capped), pre-funded by
  seed capital (deposits refused without capacity); depositors still carry Blend default/liquidity risk; surplus goes to
  the admin. Mainnet series listed in the repo (2-of-3 multisig) although the site says testnet; internal "audit" says
  not ready for unrestricted real value. **No LICENSE file: ideas only, no code reuse.**
- Worth adopting (ideas): quote-first deposits; labelled numbers (live / illustrative / pending); a facts page of every
  address + role + explorer link and a machine-readable stats JSON; an "uncomfortable answers" FAQ; on-chain solvency
  view; rate/oracle sanity bounds with exits that never depend on the oracle; dated payouts for a runway (later).

## Recommended adoptions for Constella (ranked)
1. **Collateral Passport go-to-market**: pitch Templar (and Blend) first; build the RedStone gap list (liquidation route,
   wrapper risk rating, SEP-40 feed) as the Passport spec; Ascend-style disposal route before gated assets.
2. **Trust kit** (cheap, high value): facts page, labelled numbers, solvency view, "uncomfortable answers" FAQ, stats JSON.
3. **Distribution**: an SDK / embed so wallets and treasury dashboards (Beans, Hana, Wellspring-type tools) offer
   Constella baskets; consider DeFindex for the Blend leg.
4. **Named curator + risk tiers**: thesis presets (Prime / Balanced / Extended) with written limits and a named author.
5. **Idle-cash sweep with a runway buffer**: keep $X liquid, sweep the rest into the basket automatically.
6. **Quote-first deposit**: "you put in $X; $Y redeemable instantly, $Z within 24 h" before signing.
7. **Oracle hardening**: max price move per time window on top of the circuit breaker (Blend V2 USTRY lesson).
8. **Runway ladder / dated payouts**: later, only with a credible fixed-maturity asset (T-bills mature naturally); no
   admin-set promised rates.

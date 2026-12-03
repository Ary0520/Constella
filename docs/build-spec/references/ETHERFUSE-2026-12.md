# Etherfuse - research for Constella (3 Dec 2026)

Owner asked (3 Dec): can Constella use / partner with Etherfuse? Did Spield partner with them? Sources at the end.
Everything marked **verified** was checked by us directly (Etherfuse public API, Stellar Horizon/RPC) on 3 Dec 2026.

## What Etherfuse is
Issuer of **Stablebonds**: tokens backed by government bonds held at regulated custodians; each token is a claim on
the bond's net asset value (non-rebasing: the price rises as yield accrues). Joined Stellar in Feb 2025 (announced
at Meridian 2024). CETES custody moved to Anchorage Digital (June 2026). Partnerships: Shinhan (Korea, Jan/Aug 2026),
Tala (Mexico, Nov 2026), Kazakhstan National Bank sandbox (Sept 2026). Audits listed in their FAQ: CNBV statement of
fact, Swiss legal opinion, proof of reserves, AML audit, OtterSec audit of their **Solana** contracts (no Stellar
contract audit named; on Stellar they are classic assets, so there is little contract code to audit).

## The bonds (verified, api.etherfuse.com/lookup/stablebonds, 3 Dec 13:08 UTC)
| Code | Bond | Token price | On Stellar (mainnet supply) |
|---|---|---|---|
| USTRY | US Treasuries (USD) | 1.0824 | 11.51M tokens (~$12.5M) |
| CETES | Mexican T-bills (MXN) | 1.1949 | 53.7M tokens |
| TESOURO | Brazilian treasuries (BRL) | 1.2871 | 1.0M tokens |
| GILTS, EUROB, KTB, MEX | UK, euro, Korea, MXN | - | tiny (under 4k tokens) |

All Stellar bonds: issuer `GCRYUGD5NVARGXT56XEZI5CIFCQETYHAPQQTHO2O3IQZTHDH4LATMYWC` (home domain etherfuse.com),
classic credit_alphanum12 assets with Soroban asset contracts (SAC):
USTRY `CBLV4ATSIWU67CFSQU2NVRKINQIKUZ2ODSZBUJTJ43VJVRSBTZYOPNUR`, CETES `CAL6ER2TI6CTRAY6BFXWNWA7WTYXUXTQCHUBCIBU5O6KM3HJFG6Z6VXV`,
TESOURO `CD6M4R2322BYCY2LNWM74PEBQAQ63SA3DUJLI3L4225U4ZVCLMSCBCIS`.
**Flags (verified):** auth_required **false** (anyone can hold and transfer, no issuer approval), auth_revocable
**true** and clawback **true** (the issuer can freeze and claw back). So: permissionless to hold, KYC to buy/redeem
at NAV through Etherfuse. Mainnet USTRY/USDC order book: ~5-51k USTRY bids within 0.1% of 1.082.

## Who can use it (verified, /lookup/restricted-countries)
Restricted: sanctioned countries plus **United States for individuals (KYC)**; US *businesses* (KYB) are not on the
list. **India is not restricted.** Buying/redeeming through Etherfuse needs KYC (people) or KYB (companies).

## Testnet / sandbox (verified) - this is what makes it usable now
- Sandbox API `https://api.sand.etherfuse.com`, dashboard sandbox.etherfuse.com; KYC/KYB auto-approve; no faucet
  (onramp CETES with simulated SPEI, capped 500 MXN per quote, then swap).
- Sandbox issuer on **Stellar testnet**: `GC3CW7EDYRTWQ635VDIGY6S4ZUF5L6TQ7AA4MWS7LEQDBLUSZXV7UPS4` (home domain
  sand.etherfuse.com), same flags. Testnet SACs: USTRY `CCUGMX7HX6CH6T4XNPALQ7HCVU37RLUNHAYNSAIALTPFHFQVIRIHALBC`,
  CETES `CC72F57YTPX76HAA64JQOEGHQAPSADQWSY5DWVBR66JINPFDLNCQYHIC`, TESOURO `CCKA3OUWLZPX3YT335UNHIFMKSYA37M66VKGD5XZOX4BA4IKTYP4WBEE`.
- Testnet SDEX USTRY / Circle-testnet-USDC book: ~15.5k bid at 1.1082, ~2.6k ask at 1.1088 (we can buy with faucet USDC).
- Testnet Soroswap (factory CDP3HMUH…JTBY): **CETES/USDC pair exists**; USTRY/USDC and TESOURO/USDC do not (we
  could seed one, as we did for EURC).

## Integration surfaces
- **Lookup API** (public, no key): bond list + token price (cached ~5 min), FX, fees, restricted countries.
- **Ramp API** (key; your org must pass KYB): onramp/offramp (MXN SPEI, BRL PIX), swaps, cross-chain; customer
  organisations created under yours; per-quote **partner fee up to 500 bps** paid monthly. Bond entry free, exit 5 bps.
- **Price feeds**: RedStone push feeds for Etherfuse assets on Stellar (per Etherfuse docs) + the Lookup API.
- **MCP server** (docs.etherfuse.com/mcp): **documentation only**; it searches their docs, it does not call the API.
  Useful for building, not a product feature.

## Spield and Etherfuse (owner's question)
No formal partnership found: no announcement, grant or co-marketing in Spield's docs/repos or Etherfuse's channels.
Spield **integrates** USTRY using Etherfuse's public sandbox (a script relays sandbox USTRY NAV into its own SEP-40
oracle) and lists mainnet USTRY series from 27 Nov 2026. Spield's own site says "not audited". So "partnering" here
most likely means building on Etherfuse's public assets and APIs - which needs nobody's permission. The X post the
owner saw was not found by search; check its wording (integration vs signed partnership).

## The warning: YieldBlox exploit, 22 Feb 2026 (~$10.8-11M)
USTRY was collateral in the YieldBlox community pool on Blend. The pool's oracle (Reflector, VWAP over SDEX trades,
adapter returning the latest price, no circuit breaker) read a manipulated trade on the **thin USTRY/USDC SDEX
market**: price $1.06 -> $106.74; attacker borrowed ~1M USDC + 61M XLM. Script3: Blend contracts not vulnerable;
isolated to one asset in one community pool; depositors compensated. Not attributed to Etherfuse.
**Lesson for us:** never price a stablebond from DEX trades. Constella's design already avoids this class of bug
(two independent sources, take the safer, deviation + staleness circuit breaker, fail closed, post-trade check), but
a USTRY sleeve must use NAV sources (Etherfuse API relayed by our feeder + RedStone), never SDEX VWAP.

## Fit with Constella
- It is the asset the founding doc's baskets need and our step 5 already named it ("research: Etherfuse"): a real,
  permissionless, yield-bearing government-bond token on Stellar **testnet today** - USDC + EURC + Blend + USTRY
  (+ CETES/TESOURO for emerging-market theses). This is the first real RWA sleeve beyond cash and lending.
- Collateral Passport: USTRY/CETES are already lendable on Templar (LTV ~90% / ~85%), so a basket holding them fits
  lenders' existing risk frameworks.
- Revenue: as an Etherfuse partner org, onramps/offramps for our users could carry a partner fee (decide against D-D:
  avoid double-charging).

## Update 3 Dec (later): answers, verified on chain
- RedStone mainnet adapter `CA526Y2NQWGWVVQ7RFFPGAZMU66PSYJ3UC2MTVAV4ZU7OM5BOPHDXUSG` serves `USTRY` 1.082406,
  `CETES` 0.060829, `TESOURO` 0.229463 (Etherfuse API: USTRY 1.082414; CETES 1.19489 MXN / 19.6416 = 0.06083 USD):
  RedStone tracks the published bond value. Testnet adapter `CBIHT4…6BK3`: `CETES` 0.060821 (mainnet value), no
  USTRY, no TESOURO.
- Testnet Soroswap CETES/USDC pair `CD2TAYCQZEY7U5CTUOV5QSGWHJNN4ZRPRUSMN2KRM2ZE6ZGX5TNU76H2`: 82.06 USDC /
  4,136.95 CETES -> 0.0198 USDC per CETES, about 1/3 of the real value; unusable without restoring.
- Spield's own post (28 Nov): "Drop in USDC or USTRY", PT/YT, two series (Dec 27, Jan 26), guarded launch with capped
  deposits. It describes using USTRY, not a partnership with Etherfuse.
- Decisions and the build plan: `docs/plans/STEP-16-STABLEBOND-SLEEVE.md`. Outreach: `docs/outreach/2026-12-INSTAWARDS-ETHERFUSE.md`.

## Open questions (before any code)
1. Exit liquidity for a vault: Soroban contracts cannot trade on the SDEX. Need a Soroban pool (Soroswap/Aquarius)
   with depth, or redemption at NAV through Etherfuse's Ramp API by a KYB'd Constella org (custody path must stay
   non-custodial: who receives the USDC?).
2. Price: RedStone's Stellar feed for USTRY (contract, update cadence, testnet?) + Etherfuse API relay = two sources.
3. Issuer can freeze/claw back: registry must record it; issuer-freeze stress test already covers it.
4. Legal: holding a bond token for users through a vault; US persons; whether Etherfuse wants to be named.
5. Partnership ask: what we want from Etherfuse (listing as partner, co-marketing, sandbox support, liquidity).

## Sources
docs.etherfuse.com (llms.txt, overview, mcp-overview, test-environment, fees, price-feeds, guides/chains/stellar,
glossary); api.etherfuse.com/openapi-v2.json and /lookup/*; api.sand.etherfuse.com/lookup/stablebonds; Horizon
mainnet/testnet; Soroban RPC testnet; etherfuse.com/articles/etherfuse-faqs; support.etherfuse.com available
stablebonds; etherfuse.com/articles/tokenized-by-etherfuse-moved-on-stellar-held-by-anchorage; rekt.news/yieldblox-rekt;
redstone.finance/research/next-phase-rwa-stellar-2026; stellar.org blog (government debt on Stellar);
github.com/Suryashish/spield-docs, spield_protocol PR #1; spield.live; github.com/Miracle656/veil issue 1057;
messari.io State of Stellar Q1 2026.

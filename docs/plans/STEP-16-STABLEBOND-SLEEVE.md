# Step 16 - a real US Treasury sleeve: Etherfuse USTRY on testnet (3 Dec 2026)

Goal: a Constella basket that holds **real tokenized US Treasuries** (Etherfuse USTRY), priced from the bond's value,
bought and rebalanced by the keeper, created through Stella, before the Instawards conversation (~2 days).
Research: `docs/build-spec/references/ETHERFUSE-2026-12.md`.

## Decisions (reasoned 3 Dec; owner asked us to decide)

### D-U1. USTRY first, CETES second (both are right for the product, not at once)
- **USTRY** fits every default thesis ("keep runway safe in dollars"): same currency as the vault (USDC), so no
  currency risk; the clearest story ("your basket holds real US Treasuries"); ~$12.5M on Stellar; Templar already
  lends against it (Passport fit). Etherfuse restricts US *individuals*, so the registry blocks US for it.
- **CETES (and TESOURO)** are the "higher yield, with currency risk" choice: Mexican/Brazilian government debt in pesos
  and reais. They need what the product does not have yet: an MXN/BRL currency in the engine (parser, optimizer, the
  currency-split explanation), a currency-risk stress test, and Stella explaining FX risk. On testnet the CETES/USDC
  Soroswap pool exists but is mispriced ~3x and holds ~$82. Next step after Instawards: it shows the thesis engine
  choosing *different* government bonds for *different* goals.

### D-U2. Price = the bond's value, never exchange trades (YieldBlox lesson)
Verified 3 Dec: RedStone's mainnet adapter `CA526Y…XUSG` serves feed `USTRY` = 1.082406, Etherfuse's API says
1.082414: RedStone tracks the published value, not the SDEX.
- **Mainnet:** two independent sources, min 2 valid: RedStone pull (`register_redstone_source`, already built and
  tested against the real adapter, O7c) + a feeder relaying Etherfuse's production Lookup API (`/lookup/stablebonds`,
  `tokenPriceDecimal`), with the feeder's gates (sanity band, jump guard, staleness). Deviation breaker between them.
- **Testnet:** RedStone's testnet adapter `CBIHT4…6BK3` has CETES but **no USTRY** (checked). So USTRY runs on **one
  source** (the Etherfuse production-API feeder) with `min_valid_sources = 1`, tight gates (jump guard 50 bps; a
  bond's value moves ~0.01%/day) and a short staleness limit; any doubt = unpriced = fail closed. Stated on the facts
  page. We price testnet tokens at the **real** mainnet value (production API), not the sandbox's synthetic price.

### D-U3. Exit liquidity (the hard question)
Contracts cannot trade on Stellar's order book, so a sleeve needs a Soroban pool.
- **Testnet now:** buy testnet USTRY on the testnet order book (sandbox market maker asks ~2.5k at 1.1088) with our
  liquidity account's testnet USDC (9,563 held), and seed a **Soroswap USTRY/USDC pool at the bond's value**.
  Capacity at the 0.5% slippage rule (0.3% pool fee): ~0.2% of depth per trade, i.e. ~$5 per trade with ~$2.7k per
  side - fine for demo deposits ($10-20); bigger trades wait, exactly like EURC (the keeper refuses bad prices).
- **Mainnet (the partnership ask):** real depth comes from Etherfuse, not from pools: buying and redeeming at the
  bond's value straight into and out of the vault contract (non-custodial settlement; no Constella wallet in the
  middle). That is the concrete thing to ask Etherfuse for.

### D-U4. Issuer powers are disclosed, not hidden
USTRY's issuer can freeze and claw back (auth_revocable + clawback, verified). Registry records issuer ETHERFUSE
(own 40% issuer cap), sleeve `usd_gov_fund`, liquidity tier 1 (within 24 h), blocked US. Facts page + Stella say it;
the issuer-freeze stress test already covers it.

## Status (3 Dec 2026, evening) - LIVE ON TESTNET
- Correction to D-U2: the oracle contract has a hard floor of 2 valid sources (`MIN_VALID_SOURCES_FLOOR`), so a
  single testnet source was impossible (good). RedStone's gateway now needs an API key (403), so the second testnet
  source relays RedStone's MAINNET USTRY price (`feeder` kind `redstone_mainnet`, own key). Disclosed on the facts page.
- Feeders live on Railway: ETHERFUSE_USTRY (1.0824) + REDSTONE_USTRY (1.0827) -> oracle 1.0826 (sleeve TBILL, 100 bps, 2 sources).
- Registry: USTRY (ETHERFUSE, US gov fund, tier 1, permissionless, US blocked). Engine: IN theses get 25% USTRY; US never.
- Soroswap pool `CDBA6TSDRLM27GRIN6MMLKMBE5EFGCT4SIPZSHSRTW2G7UWLDJJ722EF`: 2,165 USDC / 2,000 USTRY at the bond's value.
- PROOF: basket `CBDFNYGHHU5EOIXUVEKRDKOMO3S5ZVPMOOIAVB5GUCAWPU5CHPTXU34V` made with Stella, $10 deposit; keeper
  rebalanced at 15:13 UTC (2 operations) -> 2.30 USTRY + 6.00 USDC + 1.50 Blend = $9.99.
- Incidents fixed on the way: Stella truncated at 500 tokens; RedStone relay refused a USDC-only move; CORS reset to
  localhost by re-rendering the env (live app cut off ~25 min; default fixed).

## Build order (each: red test -> code -> gate -> commit; many commits)
1. **Feeder**: `ETHERFUSE_USTRY` source - fetch Etherfuse Lookup API, parse `USTRY.tokenPriceDecimal`, gates
   (band 0.9-1.5, jump <= 50 bps, ordering, idempotent). Unit tests on a recorded response; mutation check.
2. **Oracle (testnet)**: register the pushed source with its own feeder key; configure the USTRY sleeve
   (`min_valid_sources = 1`, deviation threshold); run the feeder on Railway (env names only).
3. **Registry (testnet)**: `add_asset` USTRY (SAC `CCUGMX7H…HALBC`), issuer ETHERFUSE, `usd_gov_fund`, tier 1,
   permissionless, blocked [US]. Engine registry sync picks it up; check `/registry`.
4. **Engine**: theses that should include Treasuries do (e.g. "keep runway safe, earn Treasury yield") and US users
   never get it; tests on fixtures + the live engine. Yield: unknown (0) unless computed from the price history
   (no invented yields, audit A3).
5. **Liquidity**: script `testnet/ustry_pool.py`: buy testnet USTRY on the order book, create the Soroswap pair,
   add liquidity at the oracle price; record addresses in `testnet/state`.
6. **Keeper**: a basket with a USTRY sleeve rebalances live (deposit -> buys USTRY within the slippage rule).
7. **App**: name "US Treasuries (USTRY, by Etherfuse)", plain-language reason, Stella's prompt knows the asset,
   Assets page shows it live, facts page lists the source and issuer powers; explainer updated.
8. **Proof**: browser e2e - Stella chat -> basket with USTRY -> deposit -> keeper buys USTRY -> basket page shows it
   within its band. Screenshot + short video for outreach.

## Not now (logged)
CETES/TESOURO (D-U1); mainnet; partner fee (decide against D-D: no double charging); Etherfuse Ramp API onboarding
for users; Spield PT tokens as a fixed-rate sleeve (possible later: Spield already uses USTRY on mainnet).

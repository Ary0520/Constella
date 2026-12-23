<div align="center">

<img src="docs/media/stella-proposes-basket.png" alt="Stella proposing a basket of dollars, US Treasuries, test gold and test bitcoin" width="720">

# Constella

**Own a piece of the world from your wallet.**

Describe a mix of government bonds, gold and bitcoin in your own words. See its best and worst past year before you sign,
then hold it as one token on Stellar. Or join a shared basket and borrow USDC against it instead of selling.

[**Open the app**](https://constella-app-rho.vercel.app/app) ·
[Website](https://constella-app-rho.vercel.app) ·
[Facts you can check](https://constella-app-rho.vercel.app/app/facts)

![Stellar testnet](https://img.shields.io/badge/Stellar-testnet%20live-6A5CE0)
![Status](https://img.shields.io/badge/status-not%20audited%20yet-orange)
![Soroban](https://img.shields.io/badge/contracts-Soroban%20%2F%20Rust-111014)

</div>

> **Status (23 December 2026):** live end to end on **Stellar testnet**. Not audited, not on mainnet, and nothing here is
> financial advice. Testnet assets have no real value. Gold and bitcoin are test stand-ins that we issue.

---

## Why Constella

Stellar already carries tokenized government bonds, gold and bitcoin. But each is a separate token with its own issuer,
price, market and freeze powers. If you hold stablecoins in your own wallet, you can't easily:

- hold a mix of them as one thing;
- see how that mix did in a bad year;
- get cash without selling.

**Who it's for:** people who hold stablecoins in their own wallet and want to spread that money across more than dollars,
without managing five tokens. This is our best guess so far; interviews and user tests are only starting now.

**How it feels:**

1. **Say it.** *"Mostly dollars, 20% in gold and 10% in bitcoin."* Tell **Stella**, our AI assistant, in your own words,
   or pick a shared basket.
2. **See it.** Stella shows the mix, each rule behind it, a stress test, and its best and worst 12 months since December
   2021. Those figures are hypothetical, not a forecast.
3. **Sign once.** One passkey signature (Face ID, Touch ID, Windows Hello) creates **your own basket contract**.
4. **It stays inside your rules.** An automated keeper rebalances, and the contract rejects any trade that breaks them.

**The AI proposes and the contracts decide.** Stella never touches money, and she can only pick assets from a list stored
on chain.

## See it

| Stella shows the past before you sign | Borrow against a shared basket |
|---|---|
| ![Best and worst past 12 months](docs/media/stella-past-range.png) | ![Borrow screen](docs/media/x/d3-borrow.png) |

**Earlier videos:** [58-second demo](docs/media/constella-product-demo.mp4) ·
[24-second launch film](docs/media/constella-launch-film.mp4). Both are from early December, before borrowing, gold,
bitcoin and foreign bonds were added.

## What works today (Stellar testnet)

| Area | Live on testnet |
|---|---|
| **Accounts** | Passkey accounts that need no XLM and pay no network fees, within daily limits. Several devices per account, and recovery through guardians if every passkey is lost. Freighter, xBull, LOBSTR, Albedo and Hana also work; with those you pay your own network fees |
| **Stella (AI)** | Turns a sentence into a basket, explains each part, and answers "can I lose money?" honestly |
| **Your own basket** | Created with one signature. Deposit, withdraw, or see what it holds |
| **Shared baskets** | **Cash Reserve** (dollars and lending), **Treasury Reserve** (adds US Treasuries) and **World Reserve** (dollars, three countries' bonds, test gold and test bitcoin) |
| **Assets** | USDC, USDC lending on Blend, Etherfuse bonds from the US (USTRY), Mexico (CETES) and Brazil (TESOURO), plus test gold (TGOLD) and test bitcoin (TBTC) |
| **Limits** | Part always kept in cash, a maximum per asset and per company (dollars excepted), a maximum trade loss, and 48 hours' notice before rules can be loosened. Stella keeps bitcoin to 15% or less |
| **Borrowing** | Lock part of the Cash or Treasury Reserve and borrow USDC, then repay and unlock. The app stops at 70% of the real limit and tells you when your basket could be sold |
| **Leaving** | Take dollars as fast as the markets allow, or take your share of each asset as it is when dollars run short (newer baskets and all three shared ones). In shared baskets, a new deposit waits a day for that second way out |
| **Freeze powers** | Each basket page says which issuers can freeze their token or take it back |
| **Bridge** | USDC from Base or Ethereum test networks through Circle CCTP V2 |

## Honest limits

- **Not audited, testnet only.**
- **The lending market is our own testnet copy** of Blend v2's published code, and our own account lends the USDC. No bot
  sells unhealthy loans yet.
- **You can't borrow against** the World Reserve or your own private basket yet.
- **The bonds really have one price source.** The contract needs two valid feeds (Etherfuse and RedStone), but both
  follow the issuer's own price.
- **We relay most bond and gold prices ourselves** on testnet, from Etherfuse, RedStone and Reflector.
- **Issuers can freeze their tokens.** Circle can freeze USDC. Etherfuse can freeze its bonds or take them back, and they
  are not available to US persons.
- **Testnet markets are small,** so large trades fill slowly and part of a new basket can wait in cash.
- **Constella runs the shared baskets.** See [who controls what](#who-controls-what).

Known issues are tracked in [docs/OPEN-ISSUES.md](docs/OPEN-ISSUES.md).

## How it works

```mermaid
flowchart LR
    U([You]) -- "plain words" --> S[Stella<br/>AI assistant]
    S --> E[Basket engine<br/>picks, stress-tests<br/>and explains]
    R[(Asset registry<br/>on chain)] --> E
    E -- "mix + rules + past range" --> U
    U -- "one passkey signature" --> F[Basket factory]
    F --> V[Your basket<br/>one token]
    P[Policy contract<br/>your signed rules] --> V
    O[Price oracle<br/>2 valid feeds per asset,<br/>USDC counts as $1] --> V
    K[Keeper] -- "proposes trades" --> V
    V --> A[USDC · bonds · gold · bitcoin]
    SB[Shared basket token] -- "locked as collateral" --> L[Lending market]
    L -- "USDC" --> U
```

- **A closed list of assets:** the AI can only choose assets that are active in the on-chain registry, so an invented
  ticker can't get in.
- **Signed rules:** every trade is checked on chain against the rules you signed. If one check fails, the whole trade is
  undone.
- **Careful pricing:** prices never come from the exchange we trade on. If feeds go stale or disagree, the price stops and
  so does trading in that asset.

### Who controls what

- **Your own basket:** you are its admin.
- **Shared baskets:** Constella is the admin. It has no function to withdraw your money. It can pause a basket for up to 7
  days, and it can change the code or trading route or loosen the rules, but only after 48 hours' public notice.
- **The main basket admin powers** are listed on the [facts page](https://constella-app-rho.vercel.app/app/facts).

More detail: **[Architecture](docs/ARCHITECTURE.md)** · [Build specification](docs/build-spec/README.md)

## Built with Stellar

| Tool | What Constella uses it for |
|---|---|
| **Soroban** (Rust, SDK 28) | Baskets, signed rules, asset registry, price checks, passkey accounts and recovery |
| **OpenZeppelin stellar-contracts** 0.8 | Passkey smart accounts and the basket's token |
| **Etherfuse USTRY, CETES, TESOURO** | US, Mexican and Brazilian government bonds |
| **Blend** | USDC lending inside baskets, and the code behind our lending market |
| **Soroswap** | Where the keeper trades |
| **RedStone and Reflector** | Price feeds: RedStone for bonds, gold and bitcoin; Reflector for gold and bitcoin |
| **Circle USDC and CCTP V2** | Dollars, and the bridge from Base or Ethereum |
| **Stellar Wallets Kit** | Signing in with an existing wallet |
| **Stellar SDKs** | `@stellar/stellar-sdk` 17 in the app, `stellar-sdk` in the Python services |

Passkey users hold no XLM: our relayer pays their network fees, within limits set on chain by the `fee-sponsor` contract.

## Fees

**10% of the profit** a basket earns above its previous high, and never more than **0.20% of the basket a year**. The
basket contract enforces both. There is no deposit or withdrawal fee, and no fee when there is no profit. Borrowing costs
interest at the lending market's rate, which changes.

## Repository

```
app/          React 19 + Vite product app (served at /app) and its tests / e2e flows
contracts/    Soroban smart contracts (Rust): vaults, policy, registry, oracles, accounts, recovery
services/     Python services: thesis API (ai-engine), relayer, keeper, feeder, watchdog
deploy/       One-container deployment (supervisor + proxy) used on Railway
localnet/     One command: a local Stellar network with the core contracts and services
testnet/      Deployment and end-to-end scripts for Stellar testnet
prototypes/   The landing page (served at /)
docs/         Architecture, build spec, plans, audit, media
```

| Contract | What it does |
|---|---|
| `vault-strategy` | The basket vault: shares, deposits/redeems, rebalances checked against the policy, conservative NAV, fees, exit in kind |
| `vault-factory` | Creates a user's own vault and binds its signed policy in one call |
| `policy` | Stores each vault's signed rules (by hash) and validates every proposed rebalance |
| `registry` | The closed, diligenced asset universe the AI may choose from |
| `nav-oracle` | Multi-source prices with staleness and deviation guards |
| `collateral-oracle` | Quotes a basket's token to the lending market at its conservative value |
| `smart-account` | Passkey smart account (OpenZeppelin `stellar-accounts`) |
| `webauthn-verifier` | Shared passkey (secp256r1) signature verifier |
| `account-factory` | Sponsored passkey account creation |
| `device-registry` | One account, several devices |
| `recovery-registry` | Guardian recovery when every passkey is lost |
| `threshold-policy` | M-of-N signer policy for smart accounts |
| `fee-sponsor` | On-chain quotas for sponsored (zero-fee) transactions |

Live testnet addresses are in **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#live-on-testnet)**.

## Run it

**Quickest, about 3 minutes:**

1. Open [the app](https://constella-app-rho.vercel.app/app) and create a passkey account.
2. Tap **Get 100 test USDC** on Home.
3. Put it into **Treasury Reserve**, then tap **Borrow against it**.
4. Or ask Stella: *"Savings for the long run. Mostly dollars, 20% in gold and 10% in bitcoin, at least 20% instantly
   available. Please build it."*

**Locally:** [docs/GETTING-STARTED.md](docs/GETTING-STARTED.md) covers the local network, every service and the app.

## Security

Constella is **not audited** and runs on testnet only. Please report vulnerabilities privately; see
**[SECURITY.md](SECURITY.md)**. Our own review from November, before gold, bitcoin and borrowing were added, is in
[docs/audit](docs/audit/AUDIT-2026-11-15.md).

## What's next

1. A small, capped, invite-only mainnet beta with USDC and US Treasuries, clearly marked as not audited.
2. Two basket options side by side in Stella's chat, and building a basket by hand.
3. Borrowing against baskets that hold gold and bitcoin.
4. An outside audit before any public launch.

<div align="center"><sub>Built on Stellar · Soroban · OpenZeppelin · Etherfuse · Blend · Soroswap · RedStone · Reflector · Circle</sub></div>

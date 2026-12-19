<div align="center">

<img src="docs/media/launch-film.gif" alt="Constella launch film (24 s, silent preview)" width="720">

<sub>The full launch film (silent). <a href="docs/media/constella-launch-film.mp4">Watch it with sound</a>.</sub>

# Constella

**Tell Constella what your savings are for. Get dollars and US Treasuries in one token that keeps to your rules.**

Savings you hold yourself: digital dollars you can take out any day, tokenized US Treasuries, and rules you agree to
once that smart contracts on Stellar enforce. You sign in with your face: no seed phrase, no network fees.

[**Open the app**](https://constella-app-rho.vercel.app/app) ·
[Website](https://constella-app-rho.vercel.app) ·
[Facts you can check](https://constella-app-rho.vercel.app/app/facts) ·
[Watch the demo](docs/media/constella-product-demo.mp4)

![Stellar testnet](https://img.shields.io/badge/Stellar-testnet%20live-6A5CE0)
![Status](https://img.shields.io/badge/status-not%20audited%20yet-orange)
![Soroban](https://img.shields.io/badge/contracts-Soroban%20%2F%20Rust-111014)

</div>

> **Status:** live end to end on **Stellar testnet**. Not audited yet, not on mainnet, and nothing here is financial
> advice. Testnet assets have no real value, and the Treasury token (Etherfuse USTRY) is not available to US persons.

---

## Why Constella

Most people want the same few things from their savings: keep their value, earn something steady, stay reachable,
and stay theirs. For many, that means US dollars or US Treasuries, especially where the local currency keeps losing
value. Today the options are awkward:

- **Buying US Treasuries from outside the US** usually means a foreign brokerage account, paperwork, minimums and
  transfer fees.
- **A dollar stablecoin** holds its value, but pays the person holding it nothing.
- **"Earn" apps** take custody of your money and ask you to trust them with it.

Constella puts digital dollars and tokenized US Treasuries in one place you control, set up from one sentence. How it feels:

1. **Say it.** *"Keep a quarter ready any day. Let the rest earn."* Tell **Stella**, Constella's AI advisor, in your
   own words.
2. **See it.** Stella proposes a basket from a **closed registry** of diligenced assets, shows every rule it implies,
   and explains each choice. You confirm the rules one by one.
3. **Sign once.** One passkey signature (Face ID, Touch ID, Windows Hello) creates **your own vault**. The rules are
   bound on chain by their hash.
4. **It stays that way.** A keeper rebalances only inside the rules you signed. Prices come from at least two
   independent sources. You can withdraw any day, and you never pay network fees.

**The AI proposes; the contracts dispose.** The model never touches money. Only a signed, bounded policy can move
anything, and it can only pick assets that are registered on chain.

## See it

| Tell Stella what the money is for | She proposes a basket with real assets |
|---|---|
| ![Sign in](docs/media/sign-in.png) | ![Stella proposes a basket](docs/media/stella-proposes-basket.png) |
| **Confirm every rule, one by one** | **Sign once with your passkey** |
| ![Rules](docs/media/rules-confirm.png) | ![Passkey signature engraves the rules](docs/media/passkey-engrave.png) |
| **Your basket, inside its rules** | **Home: every basket, one place** |
| ![Basket page](docs/media/basket-page.png) | ![Home](docs/media/home.png) |

**Videos:** [58-second product demo](docs/media/constella-product-demo.mp4) (real testnet footage: sign in, Stella
builds a basket with 25% US Treasuries, sign, funded basket) · [24-second launch film](docs/media/constella-launch-film.mp4)

## What works today (Stellar testnet)

| Area | Live on testnet |
|---|---|
| **Accounts** | Passkey smart accounts with **zero XLM and zero fees** (sponsored); any Stellar wallet (Freighter, xBull, LOBSTR, Albedo, Hana); several devices per account; guardian recovery if every passkey is lost |
| **Stella (AI)** | Chat that learns your goal, writes the thesis, proposes a basket and explains it; promise guard (never "guaranteed" or "risk-free") |
| **Thesis engine** | Parse → retrieve from the on-chain registry → optimise → simulate (redemption ladder, depeg, issuer freeze) → explain → sign |
| **Baskets** | Your **own vault** in one signature, from the Private Vault Factory; deposit, withdraw, redeem; conservative NAV |
| **Assets** | USDC, EURC, **Etherfuse USTRY (US Treasuries)**, Blend USDC lending |
| **Rules enforced on chain** | Instant-cash floor, per-asset cap, per-company cap, rebalance band, max slippage, 48 h notice to change rules |
| **Keeper** | Rebalances via Soroswap within the signed policy; settles claims on frozen sleeves; renews storage rent |
| **Prices** | Multi-source NAV oracle (Reflector, ECB, Etherfuse, RedStone relay), circuit breakers, fail-closed |
| **Borrowing** | Lock a shared basket and borrow USDC without selling it: one confirmation to borrow, one to pay back and unlock. The app stops at 70% of the real limit and says in dollars when the basket could be sold |
| **Bridge** | USDC from Base or Ethereum via Circle CCTP V2 (proven: 1 USDC in ~30 s) |
| **Trust** | Public facts page: every contract, rule and admin power; bounded pause; watchdog monitor |

**Coming, and shown as coming in the app:**
- **Borrowing against your own private basket:** today it works with Constella's shared baskets, because a lending market
  lists each basket token separately.
- **Issuer-gated funds:** Franklin BENJI, Ondo USDY and Spiko, which need issuer partnerships.
- **Mainnet:** after an external audit.

## How it works

```mermaid
flowchart LR
    U([You]) -- "plain English" --> S[Stella<br/>AI advisor]
    S --> E[Thesis engine<br/>parse · retrieve · optimise<br/>simulate · explain]
    R[(Diligence Registry<br/>closed asset universe)] --> E
    E -- "proposed basket + rules" --> U
    U -- "one passkey signature" --> F[Vault Factory]
    F --> V[Your vault<br/>one token]
    P[Policy contract<br/>signed rules, by hash] --> V
    O[NAV oracle<br/>≥ 2 price sources] --> V
    K[Keeper] -- "rebalance proposals" --> V
    V -. "validated against" .-> P
    V --> A[USDC · USTRY · Blend · EURC]
```

- **Non-custodial:** you own your vault shares, and admin keys cannot move user funds.
- **Closed universe:** the AI can only choose assets that are active in the on-chain registry. A made-up ticker
  can't make it into a basket.
- **Signed, bounded rules:** every rebalance is checked against the policy you signed. A trade outside the rules
  fails on chain.
- **Safe pricing:** prices come from the asset's own value through independent sources, never from thin exchange
  trades.

Deeper dive: **[Architecture](docs/ARCHITECTURE.md)** · [Build specification](docs/build-spec/README.md) ·
[Collateral Passport](docs/build-spec/references/COLLATERAL-PASSPORT.md)

## Built with Stellar

| Tool | What Constella uses it for |
|---|---|
| **Soroban** smart contracts (Rust, SDK 28) | Every on-chain piece: vaults, the policy that holds your signed rules, the asset registry, the price oracles, accounts and recovery |
| **Passkey smart wallets** ⭐ | Seedless sign-up with Face ID, Touch ID or Windows Hello: OpenZeppelin `stellar-accounts` smart accounts, a shared WebAuthn (secp256r1) verifier, sponsored creation |
| **Reflector** ⭐ | A live price source in Constella's multi-source NAV oracle (SEP-40 pull feed; EURC on testnet) |
| **OpenZeppelin stellar-contracts** 0.8 | Audited building blocks: `stellar-accounts` for the passkey accounts, `stellar-tokens` for the basket's share token |
| **Fee sponsorship** | Users hold no XLM: Constella's relayer pays every network fee, within quotas enforced on chain by the `fee-sponsor` contract |
| **Etherfuse USTRY** | Tokenized US Treasuries, the basket's Treasury sleeve, priced from the bond's own value |
| **Blend** | The USDC lending sleeve, and the market where a basket can be borrowed against (our own testnet copy of Blend v2's published contracts) |
| **Soroswap** | Where the keeper rebalances baskets, only within each basket's signed rules |
| **Circle USDC, EURC and CCTP V2** | The basket's dollars and euros; USDC bridged in from Base or Ethereum |
| **RedStone** | A second, independent price source for USTRY |
| **Stellar Wallets Kit** | Sign in with Freighter, xBull, LOBSTR, Albedo or Hana instead of a passkey |
| **Stellar SDKs and RPC** | `@stellar/stellar-sdk` 17 in the app, `stellar-sdk` 17 in the Python services |

⭐ The Build Your Bridge hackathon lists these as ecosystem tools.

## Fees

**10% of the profit** a basket earns above its high-water mark, and nothing on principal or when it earns nothing.
There is an **all-in ceiling of 0.20% a year**, enforced by the vault contract. Network fees are paid by Constella.
See the [business model](docs/build-spec/business/BUSINESS-MODEL.md).

## Repository

```
app/          React 19 + Vite product app (served at /app) and its tests / e2e flows
contracts/    Soroban smart contracts (Rust): vaults, policy, registry, oracles, accounts, recovery
services/     Python services: thesis API (ai-engine), relayer, keeper, feeder, watchdog
deploy/       One-container deployment (supervisor + proxy) used on Railway
localnet/     One command: a local Stellar network with every contract and service
testnet/      Deployment and end-to-end scripts for Stellar testnet
prototypes/   The landing page (served at /)
docs/         Architecture, build spec, plans, audit, media
```

| Contract | What it does |
|---|---|
| `vault-strategy` | The basket vault: shares, deposits/redeems, rebalances checked against the policy, conservative NAV, fees |
| `vault-factory` | Creates a user's own vault and binds its signed policy in one call |
| `policy` | Stores each vault's signed rules (by hash) and validates every proposed rebalance |
| `registry` | The closed, diligenced asset universe the AI may choose from |
| `nav-oracle` | Multi-source prices with staleness, deviation and jump guards |
| `collateral-oracle` | Collateral Passport feed: quotes a vault share to lenders at its conservative NAV |
| `smart-account` | Passkey smart account (OpenZeppelin `stellar-accounts`) |
| `webauthn-verifier` | Shared passkey (secp256r1) signature verifier |
| `account-factory` | Sponsored passkey account creation |
| `device-registry` | One account, several devices |
| `recovery-registry` | Guardian recovery when every passkey is lost |
| `threshold-policy` | M-of-N signer policy for smart accounts |
| `fee-sponsor` | On-chain quotas for sponsored (zero-fee) transactions |

Live testnet addresses are in **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#live-on-testnet)**.

## Run it

- **Use it:** [constella-app-rho.vercel.app/app](https://constella-app-rho.vercel.app/app). Create a passkey account
  and get test USDC from the in-app faucet.
- **Develop locally:** **[docs/GETTING-STARTED.md](docs/GETTING-STARTED.md)** covers the local network, every
  service and the app.

## Security

Constella is **not audited yet** and runs on testnet only. Please report vulnerabilities privately; see
**[SECURITY.md](SECURITY.md)**. The internal pre-audit review is in [docs/audit](docs/audit/AUDIT-2026-11-15.md), and
known issues are tracked in [docs/OPEN-ISSUES.md](docs/OPEN-ISSUES.md).

## Roadmap

- **Now:** testnet product and user testing.
- **Coming next (not live yet):** borrowing against your own private basket, and building a basket by hand without the AI.
- **Then:** external audit, KMS-held keys, a multisig admin, then a capped mainnet beta.
- **Later:** issuer-gated Treasury funds, euro and local sovereign sleeves, and partner wallets embedding Constella.

Full roadmap: [docs/build-spec/roadmap/ROADMAP.md](docs/build-spec/roadmap/ROADMAP.md).

<div align="center"><sub>Built on Stellar · Soroban · OpenZeppelin stellar-contracts · Circle CCTP · Etherfuse · Blend · Reflector</sub></div>

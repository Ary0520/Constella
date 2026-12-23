# Constella architecture

A short map of how the pieces fit. The full design lives in the
[build specification](build-spec/README.md), especially
[OVERVIEW](build-spec/architecture/OVERVIEW.md), [VAULT-DESIGN](build-spec/architecture/VAULT-DESIGN.md),
[EXECUTION](build-spec/architecture/EXECUTION.md), [NAV-ORACLE](build-spec/architecture/NAV-ORACLE.md) and
[ACCOUNTS](build-spec/architecture/ACCOUNTS.md).

## Principles

1. **Non-custodial:** users own their vault shares, and no admin function withdraws user funds. Constella is the admin of
   the shared baskets and can change their code, only after 48 hours' public notice. You are the admin of your own basket.
2. **AI proposes, contracts dispose:** the model only drafts. Only a signed, bounded policy, bound on chain by its
   hash, can make anything happen.
3. **Closed universe:** the AI chooses only from assets that are active in the on-chain registry.
4. **No network fees for passkey users:** fees, reserves and storage rent are sponsored, within daily limits.
5. **Conservative pricing:** at least two valid feeds. Lenders and withdrawals use the lowest, deposits the median, and
   stale or disagreeing feeds fail closed. For the bonds, both feeds follow the issuer's own price, so that is really one source.
6. **Built on audited primitives:** OpenZeppelin `stellar-contracts` (accounts, vault maths). Constella's own
   contracts are **not audited yet**.

## System

```mermaid
flowchart TB
    subgraph Client["Browser"]
        L[Landing /] --- APP[App /app<br/>React 19 + Vite]
        APP --- PK[Passkey<br/>WebAuthn]
    end
    subgraph Services["Services (one container on Railway)"]
        API[Thesis API<br/>ai-engine]
        REL[Relayer<br/>sponsor + bridge + recovery mailbox + launch list]
        KEEP[Keeper]
        FEED[Price feeders]
        WD[Watchdog]
    end
    subgraph Chain["Stellar (Soroban)"]
        REG[(Registry)]
        POL[Policy]
        ORA[NAV oracle]
        COL[Collateral oracle]
        FAC[Vault factory]
        V[User vaults]
        ACC[Smart accounts<br/>+ WebAuthn verifier]
        SPON[Fee sponsor]
        RREG[Recovery registry]
    end
    LLM[(LLM via OpenRouter)]
    APP -- "chat / thesis" --> API
    API --> LLM
    API -- "reads" --> REG
    APP -- "signed tx (no XLM)" --> REL
    REL -- "pays fee within quotas" --> SPON
    REL --> FAC
    FAC --> V
    V --> POL
    V --> ORA
    COL --> V
    KEEP -- "rebalance proposals" --> V
    FEED -- "push prices" --> ORA
    WD -. "read-only checks" .-> Chain
    ACC --- RREG
```

## The main flows

**1. From words to a basket**
1. In the app, Stella chats with the user (`POST /chat`) until she can write a one-sentence thesis.
2. The thesis API (`POST /thesis`) runs **parse → retrieve → optimise → simulate → explain**:
   - **retrieve** reads the active assets from the on-chain registry;
   - **simulate** stress-tests a redemption ladder, a depeg and an issuer freeze.
3. It returns the basket, the rules and a **canonical policy** whose hash commits to the owner and to exactly the
   terms enforced on chain.
4. The user confirms each rule. One passkey signature then calls `create_vault_with_policy` on the vault factory,
   which deploys the user's own vault and binds the policy.

**2. Staying inside the rules**
1. Every tick, the keeper reads each vault's holdings and targets. If any holding has drifted outside its band, it
   plans trades on Soroswap.
2. The keeper asks the policy contract to validate the plan, then submits it. The vault re-checks everything on chain:
   - the policy hash;
   - the caps, the floor and the band after the trade;
   - slippage against the oracle price.

   A plan outside the signed rules fails on chain.

**3. Prices**
- The NAV oracle counts USDC as $1 and needs two valid feeds for every other asset: Etherfuse and RedStone for the bonds (USTRY, CETES, TESOURO),
  RedStone and Reflector for test gold and test bitcoin.
- Each pushed source has its own feeder key. Staleness and deviation guards apply on chain; our feeders
  also refuse sudden jumps. Lenders and withdrawals use the **lowest valid price**; deposits and trade checks use the median.
- The collateral oracle quotes a vault share to lenders at its **conservative NAV**. That is the Collateral
  Passport.

**Borrowing against a basket**
- A separate lending market runs Blend v2's published contracts with a test BLND we issue (`testnet/borrow_market.py`). It
  accepts the two shared baskets as collateral only: nobody can borrow the shares someone else has locked.
- It prices baskets through the collateral oracle. If a basket can't value itself, it has no price and borrowing stops.
- The app offers at most 70% of the market's limit, because that limit is also the line where anyone may sell the basket
  to repay the loan. One signature locks and borrows; one pays and unlocks (`app/src/core/borrow.ts`).

**4. Accounts and fees**
- Passkey smart accounts are OpenZeppelin `stellar-accounts`, checked by a shared WebAuthn verifier and created by
  the account factory.
- The relayer pays network fees within on-chain quotas set by the fee sponsor, so users hold no XLM.
- If every passkey is lost, guardians approve a recovery through the recovery registry.
- Any Stellar wallet works too; the user pays their own fees in that case.

**5. Bridging dollars in**
- USDC arrives from Base or Ethereum through **Circle CCTP V2**: the user burns on the EVM chain and the relayer
  completes the mint on Stellar.
- Proven on testnet: 1 USDC in about 30 s.

## Services

| Service | Path | Role |
|---|---|---|
| Thesis API | `services/ai-engine` | Stella chat, thesis engine, explanations; LLM with rule-based fallback and a promise guard |
| Relayer | `services/relayer` | Fee sponsorship, CCTP completion, recovery mailbox, faucet, launch list |
| Keeper | `services/keeper` | Rebalances within signed rules, settles frozen-sleeve claims, renews storage rent |
| Feeder | `services/feeder` | Pushes Constella-derived prices (ECB EURC, Etherfuse and RedStone USTRY) |
| Watchdog | `services/watchdog` | Read-only monitor: oracle freshness, vault health, rent lifetimes; email alerts |

All five run in one container under `deploy/services/supervisor.py`, which restarts any service that exits. The
container sits behind a small path proxy, and `/data` is a persistent volume.

## Live on testnet

There are two sets of contracts. The first holds the Cash and Treasury Reserves. The second, since 21 December 2026, adds gold,
bitcoin and foreign bonds; it holds the World Reserve and every new personal basket. They share the price oracle and accounts.

Network: Stellar **testnet**. Links open in [stellar.expert](https://stellar.expert/explorer/testnet).

| Contract | Address |
|---|---|
| World Reserve (shared basket) | [`CBGYOPIQ…HBGMV3AQ`](https://stellar.expert/explorer/testnet/contract/CBGYOPIQ66PRD3XEJ3UD6C6JHMIS2HYQ2HTXKTBJ3GYBC4F6HBGMV3AQ) |
| Registry, second set | [`CCACF6WR…QXTV3LJZ`](https://stellar.expert/explorer/testnet/contract/CCACF6WRPL27SD3VVTHUVUBIJJ4M24XHBYF6JRADJC7H2Z54QXTV3LJZ) |
| Policy, second set | [`CDSG26KI…4IERWEVU`](https://stellar.expert/explorer/testnet/contract/CDSG26KI37M7XPU6UI3WV23AGZAEML5ANWBQHD25KQAS2VDV4IERWEVU) |
| Vault factory, second set | [`CCOZZT47…HBOFFH7N`](https://stellar.expert/explorer/testnet/contract/CCOZZT47EW76BGESN7HWUUQBABRDUWXVK73QDK3ASBQMJXBWHBOFFH7N) |
| Cash Reserve (shared basket) | [`CD2NXS6S…W5Y5K63R`](https://stellar.expert/explorer/testnet/contract/CD2NXS6SELXXLZLE4AWHG7QWSY3ZQBJZYTDQDR3CI6BS5IN4W5Y5K63R) |
| Registry | [`CDLZ6W2Y…IS66W3`](https://stellar.expert/explorer/testnet/contract/CDLZ6W2YJ7FTEBV4FI2WFCQPKSFHOZG35RM3G44XD4BZ7MYZJYIS66W3) |
| NAV oracle | [`CCQEPZH4…PZAL74`](https://stellar.expert/explorer/testnet/contract/CCQEPZH4HFEBARYSKXBY7TTQXMI4I4OSLDX7XXFD5Y7QNKSGHDPZAL74) |
| Policy | [`CA5OXHLX…M4A4IPP`](https://stellar.expert/explorer/testnet/contract/CA5OXHLX7OZV44VYZ3EXIV3CADVACXJB6ULEK2RLDNBWPG7O7M4A4IPP) |
| Vault factory | [`CCXPHBOI…XK3Q3QOW`](https://stellar.expert/explorer/testnet/contract/CCXPHBOIRWZRSYUQOCPRUPN62GT4WDPSPK3U454ZVGQHLEN2XK3Q3QOW) |
| Collateral oracle | [`CB2FUKPR…MB4LQICJ`](https://stellar.expert/explorer/testnet/contract/CB2FUKPRDTMVHMQR4BTVDEOVIL5YJQQTENP5Q5TNZHHDUVWQMB4LQICJ) |
| Treasury Reserve (shared basket) | [`CDQJJA6D…TP6DWBMI`](https://stellar.expert/explorer/testnet/contract/CDQJJA6DG3KUEZQRSWIBAEXTVYSZOFZ4WQYP7F5PLZDRTUFWTP6DWBMI) |
| Borrowing market (Blend v2 code) | [`CA2ZLL2R…SHMGWHGI`](https://stellar.expert/explorer/testnet/contract/CA2ZLL2RBC22XTH2UQGV3BKWAAJSVRJ6WX2VLHAL4M6QPK72SHMGWHGI) |
| Account factory | [`CA6YQJ4P…637U2DFDC`](https://stellar.expert/explorer/testnet/contract/CA6YQJ4PISBYUXMYTFGCAZPKM6K4XFAMW6MFIOGLWQ6FPSP637U2DFDC) |
| WebAuthn verifier | [`CAXCWYF2…EBZRQPLOP`](https://stellar.expert/explorer/testnet/contract/CAXCWYF2YCVIWYLR2YIEWXVPKHSIQH2AYKW3CST5JMNFDDCEBZRQPLOP) |
| Fee sponsor | [`CBG2TCU6…KZLPSDDP`](https://stellar.expert/explorer/testnet/contract/CBG2TCU6IUEFFXRSJW3GZ6N35RXNM2EY7I73LFEHONFBG5OIKZLPSDDP) |
| Recovery registry | [`CBXKQE4O…YUYF45C`](https://stellar.expert/explorer/testnet/contract/CBXKQE4OV2TFRWE4LFSX33APOUARE5QF6TBGIHUKJMP6Y6VFQYUYF45C) |
| Device registry | [`CCG7K2I7…METMH3FC6S`](https://stellar.expert/explorer/testnet/contract/CCG7K2I7X3VSQPW4CMDOYECCGSQZ7NCONOV5LX6ZTJQUY6METMH3FC6S) |
| Proof basket with USTRY | [`CBDFNYGH…CHPTXU34V`](https://stellar.expert/explorer/testnet/contract/CBDFNYGHHU5EOIXUVEKRDKOMO3S5ZVPMOOIAVB5GUCAWPU5CHPTXU34V) |

The full list, including every admin power, is on the in-app
[facts page](https://constella-app-rho.vercel.app/app/facts), and the deployment record is
`testnet/state/config.json`.

# Deliverable 1: borrow against a basket

**Live on Stellar testnet since 19 December 2026.** Test money only; not audited yet.

Someone who holds a Constella basket can borrow dollars (USDC) against it instead of selling it. They lock part of the basket,
receive the dollars in the same step, and pay back whenever they like. Then the whole basket is theirs again. The basket keeps
its holdings while it is locked. Each step is one fingerprint or face check, and the person pays no network fees.

## Try it

1. Open [constella-app-rho.vercel.app/app](https://constella-app-rho.vercel.app/app) and sign up with a passkey (fingerprint,
   face or device PIN). No wallet app, no seed phrase.
2. On Home, tap **Get 100 test USDC**.
3. Open the shared **Treasury Reserve** basket and put money in.
4. Tap **Borrow against it**. Before you sign, the app shows what you get, what gets locked, the monthly cost and the price at which
   the basket could be sold to repay the loan.
5. Borrow. Home now shows the loan and a **Pay back** button.
6. Tap **Pay all and unlock**. The app adds the interest that has built up, and the basket unlocks.

## Proof on chain

The first loan, by a brand-new passkey account that held no XLM (our relayer paid the network fees):

| Step | Transaction | Network fee, paid by us |
| --- | --- | --- |
| Lock part of the basket and borrow | [`5232adca`](https://stellar.expert/explorer/testnet/tx/5232adcad9fdce82c51d0ce9c2125b160b455544fe25c90b0f74d98d63161274) | 0.38 XLM |
| Pay some back | [`d5c243f9`](https://stellar.expert/explorer/testnet/tx/d5c243f9b1facf2db31c6822a42a892ee3d86473f6ee35d42ca4bb4c5b98ff05) | 0.002 XLM |
| Pay the rest and unlock everything | [`78c1cdad`](https://stellar.expert/explorer/testnet/tx/78c1cdad129b6f20a8c52b669c84de81ba3f1d0bed39e097924a1d82e4672a28) | 0.035 XLM |

- Lending market (Blend v2's own published code, our copy on testnet):
  [`CA2ZLL2R…MGWHGI`](https://stellar.expert/explorer/testnet/contract/CA2ZLL2RBC22XTH2UQGV3BKWAAJSVRJ6WX2VLHAL4M6QPK72SHMGWHGI)
- Treasury Reserve basket (dollars, lending and test US Treasuries):
  [`CDQJJA6D…P6DWBMI`](https://stellar.expert/explorer/testnet/contract/CDQJJA6DG3KUEZQRSWIBAEXTVYSZOFZ4WQYP7F5PLZDRTUFWTP6DWBMI)

## How it was checked

- **Seven contract tests on Blend's real code** (`contracts/vault-strategy/tests/security_regressions.rs`):
  - the price feed values a basket at its cautious price;
  - borrowing stops when a basket can't value itself;
  - only compatible baskets can be listed;
  - every share comes back after repaying;
  - nobody can borrow shares that others have locked;
  - borrowing over the limit is refused;
  - an unhealthy loan is sold and the lender is paid.
- **Refused live on testnet:** borrowing over the limit, unlocking while the loan still needs the basket, and borrowing the
  basket's own shares.
- **A browser test** (`app/e2e/borrow.cjs`) runs a new user through the live app from sign-up to repaid, then takes the money
  back out. It last passed on the live site on 20 December.
- **An independent attack review on 19 December.** Price tricks, donations and moving our small trading pool don't reach the lent
  dollars. It found two weaknesses, both fixed the same day:
  - the relayer had no per-person limit on the actions it pays for;
  - one key did too many jobs on the public server.

## Built-in limits

- **The app offers at most 70% of what the market allows.** That way the basket can lose its whole Treasury part before the
  loan is in danger.
- **No price, no new borrowing:** if a basket can't value itself, the feed returns no price.
- **Basket tokens can be used as collateral only.** Nobody else can borrow them, so an owner can always unlock.
- **Interest starts at once.** A full repayment asks for slightly more than was borrowed, and the market refunds the rest. The
  app never locks the last 1% of a basket, so a borrower can always close their loan.

## Known gaps (before mainnet)

From [OPEN-ISSUES.md](../OPEN-ISSUES.md):

- No bot yet sells unhealthy loans automatically. On testnet our own lender carries that risk.
- One key holds the market's admin, lender and backstop roles. It must be split, with a multisig for the admin.
- Pausing a basket also freezes its locked shares, so we never pause a basket with loans against it.
- Only the two shared baskets can be borrowed against. Deliverables 2 and 3 add baskets holding gold, bitcoin and other
  countries' government bonds, and borrowing against them.

## Video

To be recorded by the owner. It is a screen recording of steps 1 to 6 above in the live app, with captions, under two minutes.

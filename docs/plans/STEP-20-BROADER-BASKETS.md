# Step 20: baskets of the world's assets, not a dollar savings app (plan, 21 December 2026)

**Status: approved by the owner on 21 December (direction, labelled test stand-ins for gold and bitcoin, and grant deliverables
2 and 3). Being attacked by a separate agent. Nothing built.**
Research behind it: `research_notes/Safer higher yield for Constella/`, `research_notes/Broader asset universe/` (local, not in git),
and `reports/Safer higher yield for Constella.md`.

## Why the direction changes
- As a dollar savings app Constella loses: about $8 a year per $1,000, against about $36 for holding a Treasury token alone.
- Nothing pays 6-7% on dollars without a risk someone carries. Every "safe high yield" product that failed paid at least twice the
  Treasury rate. So 6-7% is honest only when the risk is chosen and shown.
- What moved people onto chains in 2026 was access: tokenized-stock wallets went from about 121,000 to 5.2 million, tokenized gold
  passed $5 billion. Sentence-to-portfolio and AI agents with discretion did not move money (Giza, Almanak).
- First users are most likely self-custody stablecoin holders outside the US and EU (Latin America, Nigeria, Turkey, Southeast Asia),
  men 25-40, $100-$5,000. Not decided: test it in interviews. India is not the focus.

## The product
"Own a piece of the world from your wallet." Pick or describe a mix of US and other countries' government bonds, top-rated corporate
loans, gold and bitcoin. Get one token, your own, with limits nobody can break, and see before signing what that mix did in its
**best and worst 12 months** over the past three years. Borrow against it instead of selling.

- Past mixes of mostly Treasuries plus 20-30% gold or stocks returned 7.1-8.8% a year over 3 years and 5.7-6.8% over 5, with a worst
  12 months of -1% to -3%. Gold's 2025 run drove much of that. Show it as the past, never as a promise.
- Stella translates the user's own words into rules from published templates. She does not advise (SEC safe harbour of April 2026
  excludes recommendations; EU needs a licence). Baskets from named authors, copyable, with their bad year and fees. No leaderboards.
- Borrowing becomes sensible: against gold or bitcoin, people borrow rather than sell. Against Treasuries it never was.
- The exit "as it is", live on 22 Dec, matters more here: these assets have thin markets, and a holder can always take the tokens.

## What Stellar has (checked 21 Dec)
| Asset | Can a basket hold it? | Two price feeds? | Sell $50,000 on Stellar | Testnet |
|---|---|---|---|---|
| USTRY, CETES, TESOURO (Etherfuse) | Yes | No: RedStone plus trades | -4 to -5%; TESOURO -47% | Etherfuse sandbox |
| USDY (Ondo) | Yes | No | -4 to -5% | None we trust |
| deJAAA, deJTRSY (Centrifuge) | Yes, can be paused | No | No market | None |
| XAUM gold (Matrixdock) | Yes | **Yes, three** | -97% | None |
| SolvBTC | Yes | BTC: yes | -6% | None |
| BENJI, Spiko, WisdomTree (incl. S&P 500, gold), Janus Henderson, YLDS | Only after the issuer approves | - | - | - |
Every xStocks, Ondo-stock, PAXG and XAUT token found on Stellar is from a fake issuer.

## Plan
**A. Testnet, after the 25 Dec deliverable (estimate 6-8 days)**
1. Assets: Etherfuse sandbox CETES and TESOURO; our own clearly labelled **test stand-ins** for gold and bitcoin, priced from the real
   mainnet feeds (as USTRY is today), with our own test markets.
2. Stella: a risk choice instead of only "how much cash"; every proposal shows its best and worst 12 months and a plain list of who
   could make it lose money; templates with named authors.
3. Borrowing against a gold or bitcoin basket (needs those assets listed in our test lending market).
4. Etherfuse's business ramp in its sandbox: buy and redeem at fund value instead of through thin markets. First question for them:
   who receives the dollars, so we never hold users' money.

**B. Partners (owner sends; Claude drafts)**
1. Etherfuse business ramp (exit at fund value, 5 bps; partner fee possible).
2. Centrifuge deRWA desk (dekyc@centrifuge.io): testnet tokens, a second price feed, direct redemption, a Nasdaq-100 token.
3. Later: Matrixdock (gold minting), Ondo (USDY), WisdomTree / Franklin / Spiko (months).

**C. Mainnet (not before)** a second independent price feed for every asset, deep enough exits or issuer redemption, an outside
audit, a lawyer on passing KYC-gated tokens to users and on the "translation, not advice" posture.

## Owner decisions
1. This direction, instead of dollar savings.
2. Test stand-ins for gold and bitcoin on testnet, labelled as such.
3. Whether deliverables 2 and 3 in the grant form become "baskets of the world's assets" and "borrow against them".

## Log
- **21 Dec:** plan written from seven research agents; approved by the owner the same day. A separate agent is attacking it; its
  findings will be recorded here before any code. Grant draft: https://claude.ai/artifact/TXFccYT7aLUN837NPZAigE


# Step 20: baskets of the world's assets, not a dollar savings app (plan, 21 December 2026)

**Status: approved by the owner on 21 December (direction, labelled test stand-ins for gold and bitcoin, and grant deliverables
2 and 3). Being attacked by a separate agent. Nothing built.**
Research behind it: `research_notes/Safer higher yield for Constella/`, `research_notes/Broader asset universe/` (local, not in git),
and `reports/Safer higher yield for Constella.md`.

## Why the direction changes
- As a dollar savings app Constella loses: about $8 a year per $1,000, against about $36 for holding a Treasury token alone.
- Nothing pays 6-7% on dollars without a risk someone carries. Every "safe high yield" product that failed paid at least twice the
  Treasury rate. So 6-7% is honest only when the risk is chosen and shown.
- What moved people onto chains in 2026 was access: tokenized-stock holders (addresses) went from about 121,000 to 5.2 million, mostly
  for round-the-clock US stocks and pre-IPO names; tokenized gold is about $4.6 billion, 93% of it XAUT and PAXG. **Neither is on
  Stellar.** Retail did not pick bonds (about 86,000 Treasury-token holders). So the evidence points at assets Stellar lacks; bonds
  lead here because they are what Stellar has.
- AI agents that managed money with discretion collapsed (Giza, Almanak). Sentence-to-portfolio is unproven, not failed.
- First users are most likely self-custody stablecoin holders outside the US and EU (Latin America, Nigeria, Turkey, Southeast Asia),
  men 25-40, $100-$5,000. Not decided: test it in interviews. India is not the focus.

## The product
"Own a piece of the world from your wallet." Pick or describe a mix of US and other countries' government bonds, top-rated corporate
loans, gold and bitcoin. Get one token, your own, with limits nobody can break, and see before signing what that mix did in its
**best and worst 12 months** over the past three years. Borrow against it instead of selling.

- **Mixes Stellar can hold** (Treasuries, gold, bitcoin; recomputed from Yahoo and Binance prices by the attacking agent, monthly
  rebalancing): 70/15/15 returned 8.3% a year over 3 years, worst 12 months -7.6% (and -12.4% in 2022); 80/10/10 returned 7.0%,
  worst -3.9% (-7.9% in 2022). Without gold's 2025 run, 70/15/15 falls to 6.4%. Show 5 years including 2022, as the past, never
  as a promise. (Mixes with stocks or corporate loans did better, but part A doesn't build those.)
- Stella translates the user's own words into rules from published templates. **This wording is not a legal shield:** the SEC's
  April 2026 statement covers broker-dealer status only and lapses for valuations, handling funds, routing orders and fees that are
  not fixed charges; our keeper, NAV and 10% fee probably fall outside it, and the EU needs a licence. The vault, keeper and fee
  design go to a lawyer before mainnet. Baskets from named authors, copyable, with their bad year and fees. No leaderboards.
- Borrowing becomes sensible: against gold or bitcoin, people borrow rather than sell. Against Treasuries it never was.
- The exit "as it is", live on 22 Dec, matters more here: these assets have thin markets, and a holder can always take the tokens.
- **Who can freeze what** is shown for every asset: Etherfuse and Ondo can freeze and claw back; XAUM's issuer can block and force
  transfers and upgrade its contract; SolvBTC can pause, blacklist and burn. Our own admin can upgrade a basket after 48 hours' notice.
  So "limits nobody can break" means "limits the contract enforces", with these named exceptions.

## What Stellar has (checked 21 Dec)
Selling $50,000: our vault can only trade through Soroswap today (vault-strategy route check). On mainnet Soroswap there is no USDC
market for XAUM, SolvBTC or USDY, and USTRY loses 52%. The column below is Aquarius, which the vault can't reach yet; one Stellar
order-book maker bids near fair value for wallets, which contracts can't use.

| Asset | Can a basket hold it? | Two price feeds? | Sell $50,000 on Aquarius | Testnet |
|---|---|---|---|---|
| USTRY, CETES, TESOURO (Etherfuse) | Yes | No: RedStone plus trades | -4 to -5%; TESOURO -47% | Etherfuse sandbox |
| USDY (Ondo) | Yes | No | -4 to -5% | None we trust |
| deJAAA, deJTRSY (Centrifuge) | Yes, can be paused | No | No market | None |
| XAUM gold (Matrixdock) | Yes; issuer can block and force transfers | **Yes, three** | -97% | None |
| SolvBTC | Yes; issuer can pause, blacklist, burn | BTC: yes | -6% | None |
| BENJI, Spiko, WisdomTree (incl. S&P 500, gold), Janus Henderson, YLDS | Only after the issuer approves | - | - | - |
Every xStocks, Ondo-stock, PAXG and XAUT token found on Stellar is from a fake issuer.

## Plan
**First: five conversations with likely users before part A** (owner). Part A changes if they say otherwise.

**A. Testnet (estimate about two weeks, re-estimated after the attack review; fits the grant's 30-day sprint from 4 Jan)**
Work the first estimate missed: the registry has no gold or bitcoin type and the registry and policy can't be upgraded, so both are
redeployed; volatile holdings carry a 100% haircut today, so their borrow limit is 0 and the market can't list them (new haircuts
and limits are a rule-6 safety decision); adding collateral to the live market needs a week's notice, or a new market; the parser
doesn't know bitcoin; the simulator has no price history; default caps (25% per asset, 30% per issuer) block "mostly Treasuries"
with one Treasury issuer on testnet; a 2% gap between price sources pauses an asset until an admin clears it; a vault code change
waits 48 hours.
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

**C. Mainnet (not before)** a second independent price feed for every asset; an Aquarius route in the vault, or issuer redemption,
for exits; an outside audit; a lawyer on passing KYC-gated tokens to users, on the vault, keeper and fee design, and on the law in
the first users' countries (Brazil, Nigeria, Turkey, Southeast Asia).

## Owner decisions
1. This direction, instead of dollar savings.
2. Test stand-ins for gold and bitcoin on testnet, labelled as such.
3. Whether deliverables 2 and 3 in the grant form become "baskets of the world's assets" and "borrow against them".

## Log
- **21 Dec:** plan written from seven research agents; approved by the owner the same day. A separate agent is attacking it; its
  findings will be recorded here before any code. Grant draft: https://claude.ai/artifact/TXFccYT7aLUN837NPZAigE
- **21 Dec, attack review** (separate agent, verdict "fix"): seven claims corrected above (the backtest used mixes part A can't
  build; the vault can't reach the deeper market; issuers' freeze powers; access demand is for assets Stellar lacks; the legal
  posture; the estimate). Added: interviews before part A; safety settings for volatile holdings need the owner (rule 6).


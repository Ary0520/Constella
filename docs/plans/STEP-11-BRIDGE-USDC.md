# Step 11 - "Bring USDC from another chain" (Circle CCTP V2 -> Stellar)

Plan written 1 Dec 2026 before any code (hard rule). Owner idea (30 Nov): people with USDC on other chains should not
have to leave Constella. Research: Circle docs (references/stellar, references/stellar-contracts, quickstart
transfer-usdc-stellar-arc, concepts/supported-chains-and-domains, concepts/fees, concepts/finality-and-block-confirmations,
concepts/forwarding-service), developers.stellar.org/docs/tokens/cross-chain-transfers. CCTP live on Stellar since 19 May 2026.

## Scope (decision D-S, proposed)
- **USDC only, via Circle CCTP V2** (burn on the source chain, Circle attests, native USDC minted on Stellar). No
  wrapped tokens, no third-party bridge risk. Other tokens (ETH, SOL, USDT) would need a swap + third-party bridge:
  out of scope. Issuer-gated RWAs (BENJI, USDY, Spiko) can never be bridged by us.
- Sources first: Base and Ethereum (testnet: Base Sepolia domain 6, Ethereum Sepolia domain 0). Stellar is domain 27.
- Honest friction: the user signs ONE transaction in their EVM wallet and pays that chain's gas (we cannot sponsor
  it). Everything on Stellar is ours: the relayer completes the mint (zero XLM for the user), then one passkey tap (or
  an opt-in auto-deposit) puts it in a basket.

## Facts that shape the design
| Fact | Source |
|---|---|
| Stellar testnet CctpForwarder `CA66Q2WFBND6V4UEB7RD4SAXSVIWMD6RA4X3U32ELVFGXV5PJK4T4VSZ` (TokenMessengerMinter `CDNG7HXA…`, MessageTransmitter `CBJ6MTCK…`) | references/stellar-contracts |
| Testnet USDC SAC = `CBIELTK6…` = the USDC our vaults already use | stellar.org cross-chain page |
| EVM burn: `depositForBurnWithHook(amount, 27, mintRecipient=forwarder, burnToken, destinationCaller=forwarder, maxFee, minFinalityThreshold, hookData)`; TokenMessengerV2 testnet `0x8FE6B999…DAA` | references/stellar, contract-addresses |
| hookData: 24 zero bytes + uint32 version 0 + uint32 length + forward recipient strkey (UTF-8); **C… contract recipients allowed** | references/stellar "Hook format" |
| mintRecipient and destinationCaller MUST both be the forwarder, else funds are **permanently stuck** | quickstart |
| Stellar side: `CctpForwarder.mint_and_forward(message, attestation)`, publicly callable, atomic | references/stellar |
| Attestation: `GET https://iris-api-sandbox.circle.com/v2/messages/{srcDomain}?transactionHash=…` until `status: complete`; decoded fields are null for Stellar destinations (parse raw); 40 req/s, 429 = 5-min block | quickstart |
| Amount is 6-decimal in the message; Stellar mints x10 (7 decimals) | references/stellar |
| Fast transfer (finality 1000): ~8 s Base / ~20 s Ethereum, small fee from `GET /v2/burn/USDC/fees/{src}/27`; Standard (2000) free, ~15-19 min | fees, finality |
| Circle's Forwarding Service does NOT list Stellar as a destination; CctpForwarder is the supported route | supported-chains table, forwarding-service page |

## Design
1. **App (browser):** "Bring USDC from another chain" on Portfolio / a basket. Connect an EVM wallet (EIP-1193:
   MetaMask, Rabby, Coinbase Wallet), pick chain + amount, choose Fast (fee shown from Circle's fee API) or Standard
   (free, ~15 min). The app builds hookData with the user's Stellar address (passkey C… or wallet G…), then the user
   approves USDC and signs the burn. A pure module (`core/cctp.ts`) builds every byte; red tests pin the hook layout,
   the strkey -> bytes32 conversion, the forwarder as BOTH recipient and caller (refuse anything else: stuck funds),
   and the 6 -> 7 decimal amounts.
2. **Relayer `/bridge/complete {source_domain, tx_hash}`:** fetches the attestation from Iris (backoff, respects the
   rate limit), checks the raw message really targets domain 27 + the forwarder + a forward recipient, then submits
   `mint_and_forward` itself (sponsored; the user pays nothing on Stellar). Idempotent: a message already received is
   reported as done. Persisted so a pending transfer survives restarts; the app polls status.
3. **Arrival:** USDC appears in the user's account; the app offers "Deposit into <basket>" (one passkey tap), with an
   opt-in "deposit automatically when it arrives" later.
4. **Safety:** never let the user send to anything but the forwarder; cap amounts on testnet; show the source-chain
   gas and the Circle fee before signing; explain Fast vs Standard; link both explorers.

## Live proof needed
An EVM testnet wallet with Base Sepolia ETH (gas) and Circle testnet USDC (faucet.circle.com). I generate the key
locally (kept outside the repo); the owner funds it from the faucets (captcha). Proof: burn 1 USDC on Base Sepolia ->
relayer completes -> 1.0000000 USDC lands in a passkey smart account (C…) -> deposited into a basket.

## Slices
11.1 core/cctp.ts (red tests, mutants) · 11.2 relayer /bridge/complete (red tests with real CCTP message bytes) ·
11.3 testnet proof script (Base Sepolia -> Stellar, needs funded EVM key) · 11.4 app UI (EVM wallet, fee, status,
deposit) · 11.5 browser e2e + docs.

## Status - 1 Dec 2026
- 11.1 done: `app/src/core/cctp.ts` (7 mutants killed). 11.2 done: relayer `bridge.py` + `/bridge/complete` +
  `bridge_mint` (8 mutants killed); the message must be addressed to Stellar's TokenMessengerMinter with the
  forwarder as mint recipient AND destination caller and a valid forward hook. Testnet: CctpForwarder probed live
  (`mint_and_forward` exists), whitelisted on the fee-sponsor, `BRIDGE_ENABLED=1` on the hosted relayer (verified).
- 11.4 done: app screen /bring (deployed). 11.3 + 11.5 written, waiting on funds: `testnet/e2e_bridge.py` and
  `app/e2e/bridge.cjs` need the testnet EVM key `0xd16eEDe4a5871b4A8f8195078219Ad72565E5c83` funded with Base Sepolia
  ETH (gas) + Circle testnet USDC (faucet.circle.com). Key kept outside the repo (~/.config/constella/testnet).

## Done - 1 Dec 2026
Live on testnet, both proofs PASS:
- script: 1 USDC Base Sepolia -> Stellar in 30 s (fast), +0.99987 USDC in a new Constella account (Circle fee 0.00013);
  burn 0x95f529e7..., Stellar mint 58ded573....
- browser (`npm run e2e:bridge`, injected test wallet, hosted app): sign in -> connect -> bring 1 USDC -> "arrived".
Circle's fee API allows browser calls (CORS *). Next options: auto-deposit on arrival; Ethereum Sepolia proof; mainnet
addresses (Circle's mainnet forwarder) when mainnet launches.

## 11.6 Bring straight into a basket - done 1 Dec 2026
Pick the basket on /bring (or "Bring USDC into this basket" on a basket's page). On arrival the app deposits exactly
the amount that arrived, with one passkey confirmation. A transfer in flight is kept in the browser; reopening /bring
finishes the mint and the deposit. Proven on the hosted app twice (once with a reload mid-transfer). A new account's
first deposit costs ~0.114 XLM of storage rent, so the relayer's deposit/redeem cap is 0.3 XLM.
Not yet: a zero-tap deposit (needs the deposit signed before the USDC exists; Stellar cannot simulate it without the
balance) - later, with a pre-built authorization.

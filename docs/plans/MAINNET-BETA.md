# The grant sprint: a guarded mainnet beta (plan)

**24 Dec: the grant program is reported paused for months, so the 30 Dec start is on hold until the owner decides.**

**Status: plan only. Nothing here is built before the sprint starts (suggested 30 Dec 2026).** Written 23 Dec 2026. The grant form
(version 3) was sent to the mentor on 23 Dec; if the mentor changes the scope, change this file too. Asset status and known gaps are
in [OPEN-ISSUES](../OPEN-ISSUES.md), "Mainnet: which assets are ready".

## What the form promises (30 days, $3,000)
1. **Mainnet contracts with limits:** a repeatable deployment, deposit caps (proposed 50 USDC per account, 1,000 per basket), two of
   three admin keys, an hourly price-move limit, no upgrade while exits are paused, a public register.
2. **The app:** invites and a "not audited" consent, Send and Receive, adding USDC, Stella's beta mode, one settings file per
   network. On testnet, with every asset: Stella's option cards (finish and release) and building a basket by hand.
3. **Safety:** alerts that reach a person, storage renewal, an exit without our services, a risk page, incident steps, an
   independent review, audit documents.

Mainnet starts with USDC and USTRY (one price source, owner's decision). CETES is a bonus if its connector and second price are ready.

## The network switch: testnet and mainnet in one app (owner, 23 Dec)
**Why.** Gold, bitcoin, the Mexican and Brazilian bonds, borrowing and personal baskets aren't ready for mainnet. With a simple switch
in the app, people still see all of it working on testnet instead of not seeing it at all.

**It is not in the form that was sent.** It fits deliverable 2's settings per network, so it needs no new promise or money.

**How it should work (proposed)**
- A small switch in the header: **Testnet (test money)** or **Mainnet (real money)**. The choice is remembered on the device.
- Testnet shows everything. Mainnet shows what is live; the rest appears as "Try it on testnet", which switches over.
- Until the beta is public, people without an invite start on testnet. Mainnet asks for the invite and the consent.

**Rules, because mixing up test and real money is the main danger**
- The network is always visible: its own colour and label on every screen, and in words on every screen that signs or moves money.
- Balances, baskets and history never mix. Going to mainnet asks for confirmation once per visit.
- No switching while something is being signed or sent.
- The test-money button exists only on testnet; the bridge, explorer links and addresses come from the chosen network's settings.
- Each network has its own services, keys and limits. A testnet fault can't touch mainnet.
- A build check refuses mainnet settings that hold a testnet address or lack a value.

**To check before building**
- Whether one passkey can serve both networks. The account address will differ per network, so the app must say these are two
  separate accounts. Both must be on `get-constella.xyz`, because passkeys are tied to the web address.
- What is saved on the device today (accounts, answers to Stella) must be kept per network.

**Order:** settings file per network, then the build check, then the switch on testnet with mainnet locked, then mainnet opens to
invited people.

**Done when** a new user switches both ways on a phone and always knows which money they are looking at, a test proves no testnet
address is used on mainnet (and the reverse), and a separate agent has tried to make the app show or sign on the wrong network.

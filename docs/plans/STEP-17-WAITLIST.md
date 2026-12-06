# Step 17 - launch list with pledges (6 Dec 2026)

Why: testnet cannot produce real users (no real money at risk). It can produce PROOF OF DEMAND: who wants this, for
what, and how much they would put in at launch. That number is what partners (Etherfuse, wallets), angels and
grant reviewers respond to. See the go-to-market pathway discussed 6 Dec.

## What the visitor sees
A short form on the landing page (near the final call to action) and in the app (Account page):
- email (required); who it is for (just me / my company);
- what the money is for (idle USDC earning Treasury yield / company runway / savings / exploring);
- roughly how much they would put in at launch (under $1k / $1k-10k / $10k-100k / $100k+ / not sure);
- country (optional); a consent checkbox with a one-line privacy note; a hidden honeypot field.
Confirmation in place ("You're on the list"). No email is sent yet (no mail provider; watchdog SMTP still pending).

## Where it is stored
Relayer service (always on, already has rate limiting and CORS): `POST /waitlist` appends one JSON line per sign-up
to `WAITLIST_FILE` on a persistent volume. Validation: email format and length, enums only, consent required,
honeypot must be empty, 1 sign-up per email (later ones update the entry), per-IP rate limit, 4 KB body.
Owner export: `GET /waitlist/export` with `Authorization: <WAITLIST_ADMIN_TOKEN>` returns CSV; plus
`testnet/waitlist_export.py`. Nothing about sign-ups is public. IPs are not stored (only used for rate limiting).

## Blocker found while planning
Railway has NO persistent volume: `/data` is wiped on every deploy. That already affects the relayer's recovery
mailbox, bridge state and rate limits (on-chain state is unaffected; CCTP mints cannot repeat). A Railway volume
mounted at `/data` fixes the waitlist AND those (small monthly cost: owner approval needed).

## Privacy
Collect only the fields above; purpose: contacting people about Constella's launch; deletion on request (needs a
contact address); not shared or sold. India DPDP / GDPR: consent checkbox + purpose + deletion route.

## Build order (TDD)
1. relayer `waitlist.py` store + validation (tests: valid, each invalid field, honeypot, dedupe, rate limit, export auth)
2. routes in `server.py` (+ CORS), env names in render_env, supervisor unchanged
3. landing form + app form, privacy note; e2e: sign up -> export contains it
4. Railway volume at /data (after owner approval); verify a redeploy keeps the list

## Status (6 Dec 2026) - LIVE
- Railway volume `constella-services-volume` mounted at `/data` (owner approved). Proof: sign-up 11:35:25 UTC, relayer
  restarted 11:35:54, entry still exported afterwards.
- `POST /relayer/waitlist` and owner-only export live from `main` (PR #3, merge ca4f25b); landing form deployed.
- Owner tools: `testnet/waitlist_export.py` (counts in the terminal, emails in a private CSV) and
  `testnet/waitlist_delete.py EMAIL` (deletion on request; route ships with PR #4).

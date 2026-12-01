# Step 12 - Trust kit (facts page, backing check, honest FAQ, facts.json)

Plan written 1 Dec 2026 before any code. Sources: docs/build-spec/references/MARKET-SCAN-2026-12.md (Spield's
"verify, don't trust" pages; curated-vault reporting at Upshift/Gami; AI-agent products that lost trust), AGENT-RULES
Rule 10 (no unlabeled simulated numbers), landing copy rules (never "audited", "guaranteed", "safe").

| # | Slice | Done when |
|---|---|---|
| 12.1 | `core/facts.ts`: every deployed contract key -> name + plain role (+ explorer link); the rules (fee D-D, caps, timelocks, admin powers) as data | a test fails if any contract in the config has no documented role |
| 12.2 | `/facts.json` generated at build from the network config + the facts data (addresses, roles, rules; live numbers are read from chain, never baked in) | file published with the app; schema test |
| 12.3 | Backing check per basket: booked vs held per holding (token balance of the vault; Blend positions shown as booked with the vault's post-trade check noted) | live read on testnet vaults matches |
| 12.4 | `/facts` page (public, signed in or out): addresses + roles + links, rules, admin powers, live numbers labelled Live / Rule / Example, the honest FAQ | screenshot + e2e |
| 12.5 | Links: welcome screen, the rail, each basket page ("Check its backing") | deployed |

## Done - 1 Dec 2026
Live: https://constella-app-rho.vercel.app/facts (public) and /facts.json. Every deployed contract has a documented role
(test-enforced), rules say where they are enforced, live numbers are labelled, backing check on /facts and every basket
page, honest FAQ. e2e `npm run e2e:facts` PASS (21 contracts). Writing it surfaced two real problems: OPEN-ISSUES #5
(a pause blocks every exit with no time limit) and the activity feed reaching only ~2.8 of the 7 days it claimed (fixed).

# Security policy

## Status

Constella runs on **Stellar testnet** only. Its contracts have **not been externally audited yet**; an outside audit
comes before any public launch. A small, capped, invite-only mainnet beta, marked as not audited, may come first. Testnet assets have no real value. The internal pre-audit review is in
[docs/audit](docs/audit/AUDIT-2026-11-15.md), and known issues are in [docs/OPEN-ISSUES.md](docs/OPEN-ISSUES.md).

## Reporting a vulnerability

Please report security issues **privately**, through GitHub:
**[Report a vulnerability](https://github.com/Ary0520/Constella/security/advisories/new)** (Security tab → Report a
vulnerability). Please don't open a public issue for a security problem.

Include what you found, the steps to reproduce, and its impact. We'll acknowledge the report, keep you updated, and
credit you if you'd like.

## Scope

In scope:
- the Soroban contracts in `contracts/`;
- the services in `services/` (relayer, keeper, thesis API, feeders, watchdog);
- the app in `app/`.

Especially:
- anything that lets someone move or freeze user funds;
- bypassing a signed policy;
- manipulating prices;
- abusing fee sponsorship;
- taking over a passkey account.

Out of scope: third-party protocols we integrate with (Blend, Soroswap, Circle, Etherfuse, Reflector). Report those
to them directly.

## Design safeguards

The model only drafts. Only a signed policy, bound on chain by its hash, can move funds:
- the AI can choose only from the on-chain registry;
- prices other than USDC (counted as $1) need at least two valid feeds and fail closed (for the bonds, both follow the issuer's own price);
- no admin function withdraws user funds. Constella can change a shared basket's code or loosen its rules, only after 48 hours' public notice.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

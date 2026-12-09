# Contributing

Thanks for your interest in Constella. It's an early product on Stellar testnet, and issues and ideas are very
welcome.

- **Bugs and ideas:** open an issue with what you expected, what happened, and the steps to reproduce.
- **Security problems:** never in a public issue. See [SECURITY.md](SECURITY.md).
- **Code:** start from [docs/GETTING-STARTED.md](docs/GETTING-STARTED.md).

## How we work

- **Tests first.** Every change comes with a test that fails without it. For logic that touches money, we also check
  that a deliberately broken version of the code fails the tests.
- **Small commits** that say what changed and why.
- **Testnet first.** A feature counts as done when it works for real on Stellar testnet, not just in a unit test.
- **Safety rules don't bend:**
  - non-custodial;
  - the AI only proposes;
  - the closed asset universe;
  - conservative prices;
  - no promises of returns in the product copy.
- **Keep secrets out of the repo.** Keys live in `~/.config/constella/`.

## Before opening a pull request

```bash
(cd contracts && cargo test)
for s in services/*; do (cd $s && python -m pytest -q); done
(cd app && npx tsc --noEmit && npm test)
```

# Getting started

**Just want to try it?** Open [constella-app-rho.vercel.app/app](https://constella-app-rho.vercel.app/app), create a
passkey account (no seed phrase, no fees), and get test USDC from the in-app faucet. Everything is on Stellar
testnet.

The rest of this page is for developers.

## Prerequisites

| Tool | Version | For |
|---|---|---|
| Docker | recent, with Compose | local Stellar network, release contract builds |
| Rust | stable (Soroban SDK 28) | contract tests |
| Python | 3.11+ | services |
| Node.js | 20+ | app |

## 1. Contracts (Rust / Soroban)

```bash
cd contracts
cargo test            # every contract's test suite (no stellar-cli needed)
```

Release `.wasm` builds need stellar-cli v25.2+, so use the pinned Docker image. Build it once:

```bash
docker build -f docker/stellar-build.Dockerfile -t constella-stellar-build:30.0.1 docker
```

Then build every contract from the repository root:

```bash
docker run --rm -v "$(pwd):/work" -w /work/contracts \
  -e CARGO_TARGET_DIR=/work/contracts/target \
  -v constella-cargo-registry:/usr/local/cargo/registry \
  constella-stellar-build:30.0.1 stellar contract build --locked
```

Details: [docker/README-stellar-build.md](../docker/README-stellar-build.md).

## 2. Everything on a local network (one command)

After building the release WASMs:

```bash
./localnet/up.sh      # local Stellar node + every contract + relayer, keeper, watchdog, thesis API, mail sink
cd app && npm install && npm run dev:local   # http://localhost:5180
./localnet/down.sh    # stop it
```

Ports: RPC `:8000`, relayer `:8787`, thesis API `:8790`. Logs:
`docker compose -f localnet/docker-compose.yml logs -f`.

## 3. Services (Python)

Each service is its own package with its own tests:

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e "services/relayer[dev]" -e "services/keeper[dev]" -e "services/feeder[dev]" -e "services/watchdog[dev]"
pip install -e services/ai-engine          # the thesis API (includes its test deps)
for s in ai-engine relayer keeper feeder watchdog; do (cd services/$s && python -m pytest -q); done
```

Each service reads its configuration from environment variables. Its README lists them:

| Service | README |
|---|---|
| Relayer | [services/relayer](../services/relayer/README.md) |
| Keeper | [services/keeper](../services/keeper/README.md) |
| Feeder | [services/feeder](../services/feeder/README.md) |
| Watchdog | [services/watchdog](../services/watchdog/README.md) |

The thesis API runs with `python -m src.api` from `services/ai-engine` (default `127.0.0.1:8790`). It uses an LLM only when `LLM_ENABLED=1` and
an OpenRouter key are set; otherwise it uses the rule-based engine.

## 4. App (React + Vite)

```bash
cd app
npm install
npm run dev          # against Stellar testnet (config.testnet.json)
npm test             # unit tests (vitest)
npm run e2e          # browser flows against the live testnet: sign-in, vault, basket, pairing, recovery, facts
```

The production build puts the app under `/app` and the landing page (`prototypes/landing`) at `/`; see
`app/deploy.sh`.

## 5. Testnet deployment

`testnet/deploy.py` deploys the contracts, and `testnet/render_env.py` writes the services' environment.
`testnet/push_railway_env.py` pushes that environment to the hosted container, which is defined in
`deploy/services/`. Keys live outside the repository, in `~/.config/constella/testnet/`; never commit them.
`--only KEY[,KEY...]` (exact names, or a prefix ending in `*`) pushes just those keys. Use it whenever a value is overridden on
Railway by hand, so a push doesn't undo it: during testnet's rent spike (22 Dec 2026) the relayer's raised caps are such an
override, and only `--only KEEPER_*,WATCHDOG_*` is pushed (see OPEN-ISSUES). After any push, check that the live app still
reaches `/api` and `/relayer`.

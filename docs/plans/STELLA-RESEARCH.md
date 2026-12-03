# Stella Research - agentic research that ends in a basket (PARKED, 2 Dec 2026)

Status: **parked** by the owner until the app redesign is done. When resumed: run a deep research pass first
(market, competitors, data sources and their licences, advice regulation in EU/India/US), then a step plan per the
hard rule (plan + fresh research before code).

## The idea (owner, 2 Dec 2026)
A place inside Constella to research markets with real data, connected to the decision of creating a basket.
"Like a financial advisor, but not one" (clearly marketed as information, not advice). Agentic: proprietary pipelines
that pull and compute real data, not "call a web search and show it in chat". Goal: more use cases, more users, all
interconnected with baskets.

## Why it fits Constella
Funded peers end in a report (YC 2026: Kimpton AI, Soria, WithAI, Trata, Volaren; infra: Financial Datasets; earlier:
Linq). Constella's research can end in a **basket with signed rules that code enforces**:
research -> thesis -> basket -> monitoring -> back to Stella. That loop is the differentiator.

## Stellar Raven (checked 2 Dec 2026)
Not a market-research agent: a hosted MCP server for Stellar developers (raven.stellar.org/mcp; docs
raven.stellar.org/docs; code stellar-experimental/stellar-raven). Combines Stellar docs, Stellar skills, Lumen Loop,
Stellar Light, Algolia indexes; uses Parallel and Perplexity in its research pipeline. Use: one tool for Stella to
explain the Stellar ecosystem (Blend, issuers, anchors). Check its terms and rate limits before relying on it.

## Proposed phases
1. **Stella gets real data tools** (days): live chain facts (Blend rates and utilisation, pool depth, our oracle
   prices, peg history, basket state) + free official sources (ECB, US Treasury, FX). Every number cited and checked
   by the existing grounding code (thesis_llm.check_summary pattern). Raven for ecosystem questions.
2. **Research briefs**: multi-step agent (plan -> fetch -> compute -> draft -> verify every number against its source)
   -> a short cited brief with "Build a basket from this" handing the brief to Stella.
3. **Stella watches for you**: peg wobble, rate change, drift -> she messages the user and proposes a rule change the
   user signs (risk-reducing amendments immediate, risk-adding wait >= 48 h, per D-L).

## Risks to settle in the deep research
- **Advice regulation**: a disclaimer is not enough; a *personal recommendation* is regulated advice (EU MiFID II,
  India SEBI IA regulations, US). Stella stays at information and options; the user decides.
- **Made-up numbers**: every figure needs a source and an automatic check, or it is not shown.
- **Cost**: a research brief ~ $0.01-0.05 of model use vs ~ $0.0003 per chat turn; paid market data costs money
  (owner is cost-sensitive: start with free sources). Needs its own budget guard like CHAT_DAILY_BUDGET_USD.
- **Data licences**: redistribution terms of any market-data API.

## Recommendation (2 Dec)
Finish the redesign for the Instawards demo first, then Phase 1 (cheap, makes Stella visibly smarter in the demo,
commits to nothing bigger).

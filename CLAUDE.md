# Constella: read this first

1. **The plan in force is [docs/plans/COHORT-PLAN.md](docs/plans/COHORT-PLAN.md).** Read it at the start of every session,
   before proposing or building anything. Pick up the first unfinished step. Update its status and log in the same commit
   as the work.
2. **Known bugs are in [docs/OPEN-ISSUES.md](docs/OPEN-ISSUES.md).** Check it before telling anyone the product does something.
3. **Try to prove yourself wrong.** Before building on research, give the claim to a separate agent whose job is to break
   it. Check code, chain state and official docs live; older documents here can be stale (the plan lists which).
4. **Test first, then prove it on live testnet** as a new user. No mocks of our own contracts.
5. **Never merge to `main` or open a pull request without the owner's yes.** `main` deploys the services. The app is deployed
   separately with `app/deploy.sh`.
6. **Never loosen a safety rule to make something pass** (slippage, caps, price checks).
7. After any services env push, check that the live app still reaches `/api` and `/relayer` (CORS).

#!/usr/bin/env python3
"""Push ~/.config/constella/testnet/services.env to the Railway service.

Merges (variableCollectionUpsert): variables set only on Railway (e.g.
LLM_ENABLED, OPENROUTER_API_KEY, LLM_RUN_BUDGET_USD) are kept. Secrets are
read from local files and never printed. Railway redeploys the service.

Inputs: ~/.config/constella/railway.env (RAILWAY_API_TOKEN),
~/.config/constella/testnet/railway_ids.json ({project, environment, service}).

    python testnet/push_railway_env.py                          # every variable in services.env
    python testnet/push_railway_env.py --only KEEPER_*,WATCHDOG_*   # only these (exact names, or a prefix ending in *)

`--only` (22 Dec 2026): while a value is overridden on Railway by hand - the relayer's deposit/redeem caps during testnet's rent
spike (OPEN-ISSUES) - a full push would put it back. Push only the keys you changed.
"""
import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Optional


def read_env(path: str) -> dict:
    out = {}
    for line in Path(os.path.expanduser(path)).read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"')
    return out


def select(variables: dict, only: Optional[str]) -> dict:
    """All of `variables`, or only the names in `only` ("A,B" or "PREFIX_*"). A name or prefix that matches nothing is refused:
    nothing is sent."""
    if only is None:
        return dict(variables)
    out = {}
    for name in (n.strip() for n in only.split(",") if n.strip()):
        hits = [k for k in variables if (k.startswith(name[:-1]) if name.endswith("*") else k == name)]
        if not hits:
            raise SystemExit(f"--only {name}: not in services.env; nothing sent")
        out.update({k: variables[k] for k in hits})
    return out


def railway_ids() -> dict:
    return json.loads(Path(os.path.expanduser("~/.config/constella/testnet/railway_ids.json")).read_text())


def main(argv=None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    only = None
    if argv:
        if argv[0] != "--only" or len(argv) != 2:
            raise SystemExit("usage: push_railway_env.py [--only KEY[,KEY...]]")
        only = argv[1]
    token = read_env("~/.config/constella/railway.env")["RAILWAY_API_TOKEN"]
    ids = railway_ids()
    variables = select(read_env("~/.config/constella/testnet/services.env"), only)
    body = {"query": "mutation($i:VariableCollectionUpsertInput!){variableCollectionUpsert(input:$i)}",
            "variables": {"i": {"projectId": ids["project"], "environmentId": ids["environment"],
                                "serviceId": ids["service"], "variables": variables}}}
    req = urllib.request.Request("https://backboard.railway.com/graphql/v2", json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "Authorization": "Bearer " + token,
                                  "User-Agent": "constella-deploy"})
    with urllib.request.urlopen(req, timeout=60) as r:
        res = json.load(r)
    if res.get("errors"):
        raise SystemExit("railway: " + "; ".join(e.get("message", "?") for e in res["errors"]))
    print(f"pushed {len(variables)} variables (names only): {', '.join(sorted(variables))}")


if __name__ == "__main__":
    main()

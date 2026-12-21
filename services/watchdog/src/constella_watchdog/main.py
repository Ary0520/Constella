"""
Watchdog loop: run every check, decide notices (alerts.transitions), email
them, and write the current status as JSON (WATCHDOG_STATUS_FILE) for any
dashboard. Read-only towards the chain.

Env (21 Dec 2026: WATCHDOG_DEPOSIT_FEES "label:vault,..." + WATCHDOG_DEPOSIT_FROM, an account holding USDC: a $1 deposit's fee
against the relayer's cap from RELAYER_FN_MAX_FEE): CONSTELLA_RPC_URL, CONSTELLA_NETWORK_PASSPHRASE, WATCHDOG_NETWORK (label),
WATCHDOG_SOURCE (any existing account, for simulations), WATCHDOG_VAULTS,
WATCHDOG_ACCOUNTS ("label:G...:min_xlm,..."), RELAYER_HEALTH_URL,
WATCHDOG_URLS ("label=https://...,..."; pages that must load and say Constella),
WATCHDOG_INTERVAL_SECONDS (300), WATCHDOG_ONCE, WATCHDOG_STATE_FILE,
WATCHDOG_STATUS_FILE, WATCHDOG_REMIND_HOURS (6), WATCHDOG_CLAIM_MAX_HOURS (72),
WATCHDOG_KNOWN_OFF_TARGET (baskets whose mix alarm is already being dealt with), WATCHDOG_OFF_TARGET_HOURS (1: a basket away from its mix, without progress), WATCHDOG_TOKENS ("label:account:asset:minimum,..."), WATCHDOG_POOLS ("label:pair:asset,..."; our
markets, with WATCHDOG_USDC, WATCHDOG_ORACLE, WATCHDOG_POOL_MAX_BPS (200)), WATCHDOG_TTL_MIN_DAYS (30: one day above the contracts' own 29-day self-extension); email: ALERT_SMTP_HOST, ALERT_SMTP_PORT (587),
ALERT_SMTP_TLS (starttls|ssl|none), ALERT_SMTP_USER, ALERT_SMTP_PASSWORD,
ALERT_FROM, ALERT_TO (comma-separated). Without ALERT_SMTP_HOST notices are
only logged.
"""
from __future__ import annotations

from stellar_sdk import scval

import json
import os
import sys
import time
from typing import Dict, List

from constella_watchdog.alerts import Finding, Smtp, deliver, transitions
from constella_watchdog.checks import (Reader, addr, check_balance, check_deposit_fee, check_pool, check_relayer, check_token,
                                       check_url, check_vault)


# A read or a page load can fail once for no reason: three in a row (15 minutes at the default pace) is a problem.
READ_CONFIRM = 3


def log(**kw) -> None:
    print(json.dumps(kw, default=str), flush=True)


def _load(path: str) -> Dict:
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(path: str, data: Dict) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def parse_accounts(spec: str):
    out = []
    for part in filter(None, (p.strip() for p in spec.split(","))):
        label, account, min_xlm = part.split(":")
        out.append((label, account, float(min_xlm)))
    return out


def vaults_to_watch(read, static: List[str], factories: List[str]) -> List[str]:
    """The static vaults plus every basket each factory created (vault_count /
    vault_at), each once; a factory that cannot count (older version) is skipped."""
    out = list(dict.fromkeys(static))
    for f in factories:
        try:
            n = int(read(f, "vault_count"))
        except Exception:
            continue
        for i in range(n):
            try:
                v = addr(read(f, "vault_at", scval.to_uint32(i)))
            except Exception:  # one failed read: this basket is checked again next time
                continue
            if v not in out:
                out.append(v)
    return out


def deposit_fee_cap(env) -> int:
    """What the relayer pays at most for a deposit: its per-function cap, else its general cap (its own default 0.1 XLM)."""
    for part in filter(None, (p.strip() for p in env.get("RELAYER_FN_MAX_FEE", "").split(","))):
        fn, _, stroops = part.partition(":")
        if fn.strip() == "deposit":
            return int(stroops)
    return int(env.get("RELAYER_MAX_FEE_STROOPS", "1000000"))


def run_checks(env, reader: Reader, state: Dict, now: float) -> List[Finding]:
    findings: List[Finding] = []
    for label, account, min_xlm in parse_accounts(env.get("WATCHDOG_ACCOUNTS", "")):
        try:
            findings.append(check_balance(reader, label, account, min_xlm))
        except Exception as e:
            findings.append(Finding(f"balance:{label}", False, f"{label} balance unreadable ({type(e).__name__})",
                                    confirm=READ_CONFIRM))
    static = [x.strip() for x in env.get("WATCHDOG_VAULTS", "").split(",") if x.strip()]
    factories = [x.strip() for x in env.get("WATCHDOG_FACTORIES", "").split(",") if x.strip()]
    known = {x.strip() for x in env.get("WATCHDOG_KNOWN_OFF_TARGET", "").split(",") if x.strip()}
    for v in vaults_to_watch(reader.read, static, factories):
        try:
            findings += (f for f in check_vault(reader, v, state, now, float(env.get("WATCHDOG_CLAIM_MAX_HOURS", "72")),
                                    float(env.get("WATCHDOG_TTL_MIN_DAYS", "30")), float(env.get("WATCHDOG_OFF_TARGET_HOURS", "1")))
                         if not (v in known and f.key.startswith("mix:")))
            findings.append(Finding(f"vault:{v}", True, f"vault {v[:8]}... is readable"))  # clears an earlier failure
        except Exception as e:
            findings.append(Finding(f"vault:{v}", False, f"vault {v[:8]}... unreadable ({type(e).__name__})", str(e)[:300],
                                    confirm=READ_CONFIRM))
    for part in filter(None, (p.strip() for p in env.get("WATCHDOG_TOKENS", "").split(","))):
        label, account, asset, minimum = part.split(":")
        try:
            findings.append(check_token(reader, label, account, asset, float(minimum)))
        except Exception as e:
            findings.append(Finding(f"token:{label}", False, f"{label} unreadable ({type(e).__name__})", confirm=READ_CONFIRM))
    for part in filter(None, (p.strip() for p in env.get("WATCHDOG_POOLS", "").split(","))):
        label, pair, asset = part.split(":")
        try:
            findings.append(check_pool(reader, label, pair, asset, env["WATCHDOG_USDC"], env["WATCHDOG_ORACLE"],
                                       int(env.get("WATCHDOG_POOL_MAX_BPS", "200"))))
        except Exception as e:
            findings.append(Finding(f"pool:{label}", False, f"{label} market unreadable ({type(e).__name__})", confirm=READ_CONFIRM))
    # 21 Dec 2026: price a $1 first-time deposit into each shared basket ("label:vault,...") from an account holding USDC.
    for part in filter(None, (p.strip() for p in env.get("WATCHDOG_DEPOSIT_FEES", "").split(","))):
        label, vault = (x.strip() for x in part.rsplit(":", 1))
        try:
            findings.append(check_deposit_fee(reader, label, vault, env["WATCHDOG_DEPOSIT_FROM"], deposit_fee_cap(env)))
        except Exception as e:
            findings.append(Finding(f"fee:{label}", False, f"{label} deposit fee unreadable ({type(e).__name__})", str(e)[:300],
                                    confirm=READ_CONFIRM))
    if env.get("RELAYER_HEALTH_URL"):
        findings.append(check_relayer(env["RELAYER_HEALTH_URL"]))
    for part in filter(None, (p.strip() for p in env.get("WATCHDOG_URLS", "").split(","))):
        label, url = part.split("=", 1)
        findings.append(check_url(label, url))
    return findings


def cli() -> None:
    env = os.environ
    for k in ("CONSTELLA_RPC_URL", "CONSTELLA_NETWORK_PASSPHRASE", "WATCHDOG_SOURCE"):
        if not env.get(k):
            sys.exit(f"missing {k}")
    reader = Reader(env["CONSTELLA_RPC_URL"], env["CONSTELLA_NETWORK_PASSPHRASE"], env["WATCHDOG_SOURCE"])
    smtp = None
    if env.get("ALERT_SMTP_HOST"):
        smtp = Smtp(env["ALERT_SMTP_HOST"], int(env.get("ALERT_SMTP_PORT", "587")), env["ALERT_FROM"],
                    [x.strip() for x in env["ALERT_TO"].split(",") if x.strip()], env.get("ALERT_SMTP_USER"),
                    env.get("ALERT_SMTP_PASSWORD"), env.get("ALERT_SMTP_TLS", "starttls"))
    network = env.get("WATCHDOG_NETWORK", "network")
    state_file = env.get("WATCHDOG_STATE_FILE", "watchdog_state.json")
    status_file = env.get("WATCHDOG_STATUS_FILE", "watchdog_status.json")
    while True:
        state = _load(state_file)
        now = time.time()
        findings = run_checks(env, reader, state, now)
        notices = transitions(findings, state.setdefault("alerts", {}), now, float(env.get("WATCHDOG_REMIND_HOURS", "6")))
        send = smtp.send if smtp else (lambda subject, body: log(action="would-email", subject=subject))
        deliver(notices, send, network, log)
        _save(state_file, state)
        _save(status_file, {"checked_at": now, "ok": all(f.ok for f in findings),
                            "checks": [{"key": f.key, "ok": f.ok, "summary": f.summary} for f in findings]})
        log(action="checked", total=len(findings), failing=sum(not f.ok for f in findings), notices=len(notices))
        if env.get("WATCHDOG_ONCE") == "1":
            return
        time.sleep(int(env.get("WATCHDOG_INTERVAL_SECONDS", "300")))

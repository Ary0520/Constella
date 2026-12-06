"""Step 17: the launch list with pledges.

One JSON line per sign-up in an append-only file (a persistent volume in
production). Only the fields below are kept; the client IP is used for rate
limiting by the server and never stored. The latest answer per email wins.
Export (owner only) is CSV with spreadsheet formulas neutralised.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import threading
import time

from .gateway import Rejected

WHO = frozenset({"individual", "company"})
PURPOSE = frozenset({"treasury_yield", "runway", "savings", "exploring"})
AMOUNT = frozenset({"under_1k", "1k_10k", "10k_100k", "100k_plus", "not_sure"})
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[A-Za-z]{2,}$")
COUNTRY = re.compile(r"^[A-Z]{2}$")
FIELDS = ("time", "email", "who", "purpose", "amount", "country")


def _bad(detail: str) -> Rejected:
    return Rejected("INVALID_PARAMS", detail)


class Waitlist:
    def __init__(self, path: str, clock=time.time):
        self.path, self.clock = path, clock
        self._lock = threading.Lock()

    def add(self, body: dict) -> dict:
        if str(body.get("website") or "").strip():  # bot trap: a hidden field people never fill
            return {"ok": True}
        email = str(body.get("email") or "").strip().lower()
        if len(email) > 254 or not EMAIL.match(email):
            raise _bad("a valid email is required")
        for key, allowed in (("who", WHO), ("purpose", PURPOSE), ("amount", AMOUNT)):
            if body.get(key) not in allowed:
                raise _bad(f"{key} must be one of {sorted(allowed)}")
        country = str(body.get("country") or "").strip().upper()
        if country and not COUNTRY.match(country):
            raise _bad("country must be a two-letter code")
        if body.get("consent") is not True:
            raise _bad("consent is required")
        row = {"time": int(self.clock()), "email": email, "who": body["who"], "purpose": body["purpose"],
               "amount": body["amount"], "country": country}
        self._append(row)
        return {"ok": True}

    def delete(self, email: str) -> dict:
        """Deletion on request: a tombstone line removes every earlier answer for this email."""
        email = str(email or "").strip().lower()
        if not any(r["email"] == email for r in self.rows()):
            return {"deleted": False}
        self._append({"time": int(self.clock()), "email": email, "deleted": True})
        return {"deleted": True}

    def _append(self, row: dict) -> None:
        with self._lock:
            os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
                f.flush(); os.fsync(f.fileno())

    def rows(self) -> list[dict]:
        latest: dict[str, dict] = {}
        try:
            with open(self.path, encoding="utf-8") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                        if r.get("deleted"):
                            latest.pop(r["email"], None)
                        else:
                            latest[r["email"]] = r
                    except (ValueError, KeyError, TypeError):
                        continue  # a torn last line is skipped, never fatal
        except FileNotFoundError:
            return []
        return sorted(latest.values(), key=lambda r: r["time"])

    def export_csv(self) -> str:
        out = io.StringIO()
        w = csv.DictWriter(out, fieldnames=FIELDS)
        w.writeheader()
        for r in self.rows():
            w.writerow({k: _cell(r.get(k, "")) for k in FIELDS})
        return out.getvalue()


def _cell(v) -> str:
    s = str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@") else s

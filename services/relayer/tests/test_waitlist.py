"""Step 17: the launch list with pledges. Stored by the relayer, exported only by the owner."""
import csv
import io
import json

import pytest

from constella_relayer.gateway import Rejected
from constella_relayer.waitlist import Waitlist

OK = {"email": "Asha@Example.com", "who": "company", "purpose": "treasury_yield", "amount": "10k_100k",
      "country": "IN", "consent": True, "website": ""}


def wl(tmp_path, t=1_796_000_000.0):
    return Waitlist(str(tmp_path / "waitlist.jsonl"), clock=lambda: t)


def test_a_valid_signup_is_stored_with_a_normalised_email(tmp_path):
    w = wl(tmp_path)
    assert w.add(OK) == {"ok": True}
    rows = w.rows()
    assert len(rows) == 1 and rows[0]["email"] == "asha@example.com" and rows[0]["amount"] == "10k_100k"
    assert "website" not in rows[0] and "ip" not in rows[0]  # no trap field, no IP stored


@pytest.mark.parametrize("field,value", [
    ("email", ""), ("email", "not-an-email"), ("email", "a@b"), ("email", "x" * 250 + "@ex.com"),
    ("who", "alien"), ("purpose", "moon"), ("amount", "1000000"), ("country", "India!"), ("consent", False),
])
def test_bad_input_is_refused(tmp_path, field, value):
    with pytest.raises(Rejected) as e:
        wl(tmp_path).add({**OK, field: value})
    assert e.value.code == "INVALID_PARAMS"


def test_country_is_optional(tmp_path):
    w = wl(tmp_path); w.add({**OK, "country": ""})
    assert w.rows()[0]["country"] == ""


def test_the_bot_trap_accepts_silently_but_stores_nothing(tmp_path):
    w = wl(tmp_path)
    assert w.add({**OK, "website": "http://spam"}) == {"ok": True}
    assert w.rows() == []


def test_one_entry_per_email_the_latest_answer_wins(tmp_path):
    w = wl(tmp_path)
    w.add(OK); w.add({**OK, "email": "asha@example.com", "amount": "100k_plus"})
    rows = w.rows()
    assert len(rows) == 1 and rows[0]["amount"] == "100k_plus"


def test_it_survives_a_restart(tmp_path):
    wl(tmp_path).add(OK)
    assert len(wl(tmp_path).rows()) == 1


def test_export_is_csv_and_neutralises_spreadsheet_formulas(tmp_path):
    w = wl(tmp_path)
    w.add({**OK, "email": "=cmd@ex.com"})
    out = list(csv.DictReader(io.StringIO(w.export_csv())))
    assert out[0]["email"] == "'=cmd@ex.com"  # a leading = + - @ would run as a formula in Excel/Sheets
    assert set(out[0]) == {"time", "email", "who", "purpose", "amount", "country"}


# ---------------------------------------------------------------- over HTTP
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from constella_relayer.accounts import RateLimiter
from constella_relayer.server import make_handler


class NoRelayer:
    keypairs = []


def serve(tmp_path, token="s3cret-admin-token-value", per_ip=2):
    w = wl(tmp_path)
    h = make_handler(NoRelayer(), cors_origin="https://constella-app-rho.vercel.app", waitlist=w, waitlist_token=token,
                     waitlist_limiter=RateLimiter(per_ip, 100))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}", w


def call(url, body=None, headers=None, method=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "Origin": "https://constella-app-rho.vercel.app", **(headers or {})},
                                 method=method or ("POST" if body is not None else "GET"))
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read().decode(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(), dict(e.headers)


def test_signup_route_stores_and_is_rate_limited_per_ip(tmp_path):
    srv, base, w = serve(tmp_path, per_ip=2)
    try:
        s, body, h = call(base + "/waitlist", OK)
        assert s == 200 and json.loads(body) == {"ok": True}
        assert h.get("Access-Control-Allow-Origin") == "https://constella-app-rho.vercel.app"
        call(base + "/waitlist", {**OK, "email": "b@ex.com"})
        assert call(base + "/waitlist", {**OK, "email": "c@ex.com"})[0] == 429
        assert len(w.rows()) == 2
    finally:
        srv.shutdown()


def test_export_needs_the_owner_token(tmp_path):
    srv, base, w = serve(tmp_path)
    try:
        call(base + "/waitlist", OK)
        assert call(base + "/waitlist/export")[0] == 401
        assert call(base + "/waitlist/export", headers={"Authorization": "wrong"})[0] == 401
        s, body, h = call(base + "/waitlist/export", headers={"Authorization": "s3cret-admin-token-value"})
        assert s == 200 and "asha@example.com" in body and h.get("Content-Type", "").startswith("text/csv")
    finally:
        srv.shutdown()


def test_export_is_off_without_a_strong_token(tmp_path):
    srv, base, _ = serve(tmp_path, token="short")
    try:
        assert call(base + "/waitlist/export", headers={"Authorization": "short"})[0] == 404
    finally:
        srv.shutdown()


def test_an_entry_can_be_deleted_on_request_and_stays_deleted(tmp_path):
    w = wl(tmp_path)
    w.add(OK); w.add({**OK, "email": "b@ex.com"})
    assert w.delete("ASHA@example.com") == {"deleted": True}
    assert [r["email"] for r in w.rows()] == ["b@ex.com"]
    assert [r["email"] for r in wl(tmp_path).rows()] == ["b@ex.com"]  # after a restart too
    assert w.delete("nobody@ex.com") == {"deleted": False}
    w.add(OK)  # signing up again later is a fresh, consented entry
    assert len(w.rows()) == 2


def test_delete_route_needs_the_owner_token(tmp_path):
    srv, base, w = serve(tmp_path)
    try:
        call(base + "/waitlist", OK)
        assert call(base + "/waitlist/delete", {"email": "asha@example.com"})[0] == 401
        s, body, _ = call(base + "/waitlist/delete", {"email": "asha@example.com"}, headers={"Authorization": "s3cret-admin-token-value"})
        assert s == 200 and json.loads(body) == {"deleted": True} and w.rows() == []
    finally:
        srv.shutdown()

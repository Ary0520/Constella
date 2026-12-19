"""An alarm that cries wolf is ignored (live 12-19 Dec 2026: 274 notices from single failed reads, none of them real).

Causes: one failed read alerted at once; nothing ever marked that basket readable again, so it was "reminded" for ever;
and a failed read while listing baskets crashed the process (12 and 17 Dec)."""
import http.server
import threading

import pytest

from constella_watchdog.alerts import Finding, transitions
from constella_watchdog.checks import check_url
from constella_watchdog.main import run_checks, vaults_to_watch
from tests.test_rent_checks import R, V

ENV = {"WATCHDOG_VAULTS": V}


class Flaky(R):
    def __init__(self, fail): super().__init__(40, 40); self.fail = fail

    def read(self, c, fn, *a):
        if self.fail:
            raise RuntimeError("SorobanRpcErrorResponse")
        return super().read(c, fn, *a)


def tick(fail, st, now):
    return [(n.kind, n.finding.key) for n in transitions(run_checks(ENV, Flaky(fail), {}, now), st, now, 6)]


def test_one_failed_read_is_not_an_alarm():
    st = {}
    assert tick(True, st, 0) == [] and tick(True, st, 300) == []
    assert tick(False, st, 600) == [] and st == {}          # it recovered: nothing was ever sent


def test_a_basket_that_stays_unreadable_is_an_alarm_and_then_resolves():
    st = {}
    assert [tick(True, st, t) for t in (0, 300)] == [[], []]
    assert tick(True, st, 600) == [("ALERT", f"vault:{V}")]
    assert tick(True, st, 900) == []
    assert tick(False, st, 1200) == [("RESOLVED", f"vault:{V}")]  # this never happened before
    assert tick(False, st, 10 ** 6) == []                         # and no reminders for a healthy basket


def test_a_count_starts_again_after_a_good_read():
    st = {}
    assert [tick(f, st, i * 300) for i, f in enumerate((True, True, False, True, True))] == [[]] * 5


def test_real_findings_still_alert_at_once():
    assert [n.kind for n in transitions([Finding("paused:x", False, "vault is PAUSED")], {}, 0, 6)] == ["ALERT"]


def test_a_failed_read_while_listing_baskets_does_not_crash():
    def read(c, fn, *a):
        if fn == "vault_count":
            return 2
        raise RuntimeError("SorobanRpcErrorResponse")
    assert vaults_to_watch(read, [V], ["CFACTORY"]) == [V]


@pytest.fixture
def site():
    page = {"status": 200, "body": b"<title>Constella</title>"}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(page["status"]); self.end_headers(); self.wfile.write(page["body"])

        def log_message(self, *a): pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield page, f"http://127.0.0.1:{srv.server_address[1]}/app"
    srv.shutdown()


def test_the_app_itself_is_checked(site):
    page, url = site
    assert check_url("app", url).ok
    page["status"] = 500                                      # live 19 Dec: Vercel returned 500 for a while
    bad = check_url("app", url)
    assert not bad.ok and bad.confirm == 3 and "500" in bad.summary
    page.update(status=200, body=b"This page is unavailable")  # a 200 that isn't our page
    assert not check_url("app", url).ok
    found = {f.key: f.ok for f in run_checks({"WATCHDOG_URLS": f"app={url}"}, R(), {}, 0)}
    assert found == {"url:app": False}

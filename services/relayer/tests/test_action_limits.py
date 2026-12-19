"""A stranger can't burn the day's fee budget (security review, 19 Dec 2026): /submit and /prepare had no limit per client, only
a quota per signer, and signers are free. Also: the client address can't be forged."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from constella_relayer.accounts import RateLimiter
from constella_relayer.server import make_handler
from dataclasses import dataclass


@dataclass
class Sent:
    hash: str = "h"


class Relay:
    keypairs = []
    def __init__(self): self.prepared = self.submitted = 0
    def prepare(self, func): self.prepared += 1; return {"auth": []}
    def submit(self, func, auth): self.submitted += 1; return Sent()


def serve(submits=3, prepares=5, total=100):
    r = Relay()
    h = make_handler(r, trust_proxy=True, submit_limiter=RateLimiter(submits, total, what="actions"), prepare_limiter=RateLimiter(prepares, total, what="actions"))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}", r


def post(url, **headers):
    req = urllib.request.Request(url, b'{"func":"x","auth":[]}', {"Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in headers.items()}})
    try:
        with urllib.request.urlopen(req) as x:
            return x.status, json.loads(x.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_one_client_is_stopped_and_others_are_not():
    srv, base, r = serve(submits=3)
    try:
        assert [post(base + "/submit", X_Real_IP="1.1.1.1")[0] for _ in range(5)] == [200, 200, 200, 429, 429]
        assert r.submitted == 3, "a refused call must cost nothing"
        assert post(base + "/submit", X_Real_IP="2.2.2.2")[0] == 200
        code, body = post(base + "/submit", X_Real_IP="1.1.1.1")
        assert body["error"] == "RATE_LIMITED" and "actions" in body["detail"]
    finally:
        srv.shutdown()


def test_simulations_are_limited_too():
    srv, base, r = serve(prepares=2)
    try:
        assert [post(base + "/prepare", X_Real_IP="1.1.1.1")[0] for _ in range(3)] == [200, 200, 429] and r.prepared == 2
    finally:
        srv.shutdown()


def test_everyone_together_has_a_ceiling():
    srv, base, r = serve(submits=10, total=4)
    try:
        assert [post(base + "/submit", X_Real_IP=f"1.1.1.{i}")[0] for i in range(6)].count(200) == 4
    finally:
        srv.shutdown()


def test_a_forged_address_does_not_help():
    """The platform edge sets X-Real-IP itself; X-Forwarded-For may carry what the caller wrote."""
    srv, base, r = serve(submits=2)
    try:
        assert [post(base + "/submit", X_Real_IP="1.1.1.1", X_Forwarded_For=f"9.9.9.{i}, 1.1.1.1")[0] for i in range(4)] == [200, 200, 429, 429]
    finally:
        srv.shutdown()

"""Basket names come from what the person said, not a fixed default. Every basket used to be called cRUNWAY
(signer default; found 6 Dec 2026), which read wrong for savers and yield-seekers."""
import pytest

from src.signer import basket_name_for


@pytest.mark.parametrize("text,name", [
    ("Keep 18 months of runway safe in dollars, at least 10% instant cash; lend a little.", "cRUNWAY"),
    ("Cover payroll for the next year", "cRUNWAY"),
    ("Savings I will not touch for years, in dollars, at least 20% instant cash; no lending.", "cSAVINGS"),
    ("Keep a quarter ready. Let the rest earn.", "cYIELD"),
    ("Put my idle USDC to work in US Treasuries and a little lending", "cYIELD"),
    ("A reserve I may need any time, in dollars, at least 50% instant cash; lend a little.", "cRESERVE"),
    ("Emergency fund, mostly cash", "cRESERVE"),
    ("A safe reserve I can reach any time", "cRESERVE"),  # "safe" alone is not runway
    ("something vague", "cBASKET"),
    ("", "cBASKET"),
])
def test_named_from_the_words(text, name):
    assert basket_name_for(text) == name


def test_runway_only_when_the_person_says_it():
    for t in ("Keep a quarter ready. Let the rest earn.", "Savings, no lending", "A reserve I may need any time"):
        assert basket_name_for(t) != "cRUNWAY"


def test_the_api_names_a_signed_basket_from_its_thesis():
    import json, threading, urllib.request
    from http.server import ThreadingHTTPServer
    from src.api import Engine, make_handler
    from tests.fixtures import fixture_registry
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(Engine(fixture_registry), "http://localhost:5173"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        body = {"text": "Savings I will not touch for years, in dollars, at least 20% instant cash; no lending.",
                "jurisdiction": "DE", "investor_class": "retail", "owner": "GCFIRY65OQE7DFP5KLNS2PF2LVZMUZYJX4OZIEQ36N2IQANUB5XVYOJR"}
        req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/thesis", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req) as r:
            out = json.loads(r.read())
        assert out["policy"]["basket_name"] == "cSAVINGS"
    finally:
        srv.shutdown()

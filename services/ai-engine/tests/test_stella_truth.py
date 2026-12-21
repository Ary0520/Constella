"""Stella tells the truth (COHORT-PLAN step 1; bugs found live on 18-19 Dec 2026).

1.1 her reply was cut off because hidden reasoning ate the token limit;
1.2 she promised a mix the engine then didn't build, and nothing said so;
1.3 "can you lose my money?" was answered honestly, then deleted by our own filter;
1.4 the differences list was jargon and listed things that don't differ."""
import json

import pytest

from src import api as api_mod
from src import llm
from src.chat import CHAT_SCHEMA, CHAT_SYSTEM, SAFE_REPLY, chat_turn
from src.differences import asked_from_text, clean_asked, plain_differences
from src.llm import OpenRouterClient, SpendGuard
from src.optimizer import MAX_LENDING_PER_POOL, optimize_portfolio
from src.parser import DEFAULT_MAX_ISSUER, DEFAULT_MAX_SINGLE_ASSET, parse_thesis
from src.retriever import retrieve_candidates
from src.thesis_llm import makes_promise, merge_parse
from tests.fixtures import fixture_registry
from tests.test_api import base, call  # noqa: F401  (fixture)
from tests.test_chat import MSGS, PROFILE, Fake
from tests.test_thesis_llm import FakeAPI

TURN = {"reply": "Building now.", "quick_replies": [], "ready": True, "thesis": "Keep a quarter ready any day, in dollars; lend a little.", "asked": []}


# ---------------------------------------------------------------- 1.1 cut-off replies
def test_the_client_limits_hidden_reasoning_when_asked(monkeypatch):
    fake = FakeAPI()
    monkeypatch.setattr(llm, "_request", fake)
    OpenRouterClient(SpendGuard(1.0), key="sk-test", max_tokens=3000, reasoning_effort="low").chat_json("s", "u", "n", {})
    assert fake.calls[-1][2]["reasoning"] == {"effort": "low"}
    OpenRouterClient(SpendGuard(1.0), key="sk-test").chat_json("s", "u", "n", {})
    assert "reasoning" not in fake.calls[-1][2]


def test_the_server_gives_both_models_room_to_answer(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    thesis, chat = api_mod.llm_factories({"LLM_ENABLED": "1"})
    for c in (thesis(), chat()):
        # OpenRouter reserves at least 1,024 tokens for reasoning on Claude; the reply needs its own room on top.
        assert c.max_tokens >= 1024 + 1500 and c.reasoning_effort == "low"
    assert api_mod.llm_factories({}) == (None, None)


# ---------------------------------------------------------------- 1.3 honest answers about risk
@pytest.mark.parametrize("honest", [  # the first three are real replies our filter deleted on 19 Dec 2026
    "I can't promise that any money is risk-free, and I won't say it can't be lost. Here's what I can do.",
    "I can't promise that your money is safe or that it can't lose value. Each asset here carries its own risks.",
    "I can't promise that your money is risk-free or that it can't go down.",
    "Yes, you can lose money. Nobody can promise that savings like these are guaranteed.",
    "I won't tell you it's risk-free, because it isn't.",
])
def test_honest_risk_answers_reach_the_user(honest):
    out = chat_turn(MSGS, PROFILE, None, Fake({**TURN, "ready": False, "thesis": "", "reply": honest}))
    assert out["reply"] == honest and out["source"] == "llm"


@pytest.mark.parametrize("promise", [
    "Your money is guaranteed.", "It's risk-free.", "You can't lose.", "I can't promise much, but it's risk-free.",
    "I won't lie: your deposit is insured.", "I can't promise a date; your returns are guaranteed.",
    "Don't worry, it's guaranteed.", "I can't say no: this is risk-free", "Never worry again, you cannot lose",
    "I can't promise more than this and your deposit is insured",
])
def test_promises_stay_blocked(promise):
    assert makes_promise(promise)
    out = chat_turn(MSGS, PROFILE, None, Fake({**TURN, "ready": False, "thesis": "", "reply": promise}))
    assert out["source"] == "guarded" and out["reply"] == SAFE_REPLY


def test_the_fallback_answer_is_honest_about_losing_money():
    assert "can lose" in SAFE_REPLY and not makes_promise(SAFE_REPLY)


def test_she_knows_the_real_risks():
    for fact in ("freeze", "peg", "bugs", "not audited"):
        assert fact in CHAT_SYSTEM


# ---------------------------------------------------------------- 1.2 she knows the limits, and the engine checks her
def test_the_limits_in_her_prompt_come_from_the_engine():
    assert f"{MAX_LENDING_PER_POOL:.0%}" in CHAT_SYSTEM and f"{DEFAULT_MAX_SINGLE_ASSET:.0%}" in CHAT_SYSTEM
    assert f"{DEFAULT_MAX_ISSUER:.0%}" in CHAT_SYSTEM
    src = open(api_mod.__file__.replace("api.py", "chat.py")).read()
    assert "MAX_LENDING_PER_POOL" in src and "DEFAULT_MAX_SINGLE_ASSET" in src  # never a second, stale copy


def test_a_turn_reports_the_numbers_the_user_asked_for():
    assert "asked" in CHAT_SCHEMA["required"]
    out = chat_turn(MSGS, PROFILE, None, Fake({**TURN, "asked": [{"field": "lending", "pct": 35}, {"field": "instant", "pct": 3.6}]}))
    assert out["asked"] == {"lending": 35.0, "instant": 3.6}


@pytest.mark.parametrize("bad", [None, "x", 7, [1], [{"field": "stocks", "pct": 5}], [{"field": "lending", "pct": 400}],
                                 [{"field": "lending", "pct": "lots"}], [{"field": "lending", "pct": float("nan")}], [{"field": "lending", "pct": True}]])
def test_bad_numbers_are_dropped_never_crash(bad):
    assert clean_asked(bad) == {}
    assert chat_turn(MSGS, PROFILE, None, Fake({**TURN, "asked": bad}))["asked"] == {}


def build(text):
    draft = parse_thesis(text, jurisdiction="IN", investor_class="retail")
    cands = retrieve_candidates(draft, fixture_registry())
    return draft, cands, optimize_portfolio(draft, cands, numeraire="USDC")


def test_asking_for_more_lending_than_allowed_is_said_plainly():
    draft, cands, opt = build("Keep a quarter ready any day, in dollars; lend a little.")
    (d,) = [x for x in plain_differences({"lending": 35.0}, draft, opt, cands) if x["what"] == "lending"]
    assert d["asked"] == "35% lent out" and d["got"] == "15%"
    assert "15%" in d["why"] and "lending" in d["why"].lower()


def test_what_matches_is_not_listed():
    draft, cands, opt = build("Keep a quarter ready any day, in dollars; lend a little.")
    cash = opt.sleeve_weights.get("cash", 0) * 100
    assert plain_differences({"lending": 15.0, "instant": 25.0}, draft, opt, cands) == []  # more cash than asked is not a difference
    assert plain_differences({}, draft, opt, cands) == []
    assert [x["what"] for x in plain_differences({"instant": cash + 5}, draft, opt, cands)] == ["instant"]


def test_the_list_has_no_jargon():
    draft, cands, opt = build("Keep a quarter ready any day, in dollars; lend a little.")
    said = json.dumps(plain_differences({"lending": 35, "treasuries": 60, "instant": 99, "euro": 30}, draft, opt, cands)).lower()
    for word in ("sleeve", "constituent", "mandate", "numeraire", "numéraire", "bps", "liquidity", "allocation", "issuer"):
        assert word not in said, word


def test_the_reason_given_is_the_real_one():
    draft, cands, opt = build("Keep a quarter ready any day, in dollars; lend a little.")
    at_cap = {"treasuries": 60.0}
    why = {d["what"]: d["why"] for d in plain_differences({**at_cap, "euro": 30.0}, draft, opt, cands)}
    built = opt.sleeve_weights.get("usd_gov_fund", 0) * 100
    assert ("No single asset" in why["treasuries"]) == (built >= draft.max_single_asset_weight * 100 - 1)
    assert "No single asset" not in why["euro"], "it holds no euros at all, so the limit is not why"


def test_the_api_returns_the_differences(base):  # noqa: F811
    body = {"text": "Keep a quarter ready any day, in dollars; lend a little.", "jurisdiction": "DE", "investor_class": "retail"}
    status, out, _ = call(base, "/thesis", {**body, "asked": {"lending": 35}})
    assert status == 200 and [d["what"] for d in out["differences"]] == ["lending"]
    assert call(base, "/thesis", body)[1]["differences"] == []
    assert call(base, "/thesis", {**body, "asked": "nonsense"})[0] == 200


def test_when_the_ai_is_down_her_words_are_still_checked(base):  # noqa: F811
    text = "Keep 3.6% ready any day, lend 35% on Blend and put the rest in US Treasuries. Build my basket."
    assert asked_from_text(text) == {"lending": 35.0, "instant": 3.6}
    status, out, _ = call(base, "/thesis", {"text": text, "jurisdiction": "DE", "investor_class": "retail"})
    assert status == 200 and "lending" in [d["what"] for d in out["differences"]]


def test_numbers_are_matched_to_their_own_words():
    assert asked_from_text("Put 60% in US Treasuries and keep 40% instant") == {"treasuries": 60.0, "instant": 40.0}
    assert asked_from_text("up to 40% per issuer and 40% per asset, lend a little") == {}
    assert asked_from_text("no lending, 20% in euro, at least 30% instant cash") == {"euro": 20.0, "instant": 30.0}
    assert asked_from_text("I have 4200 USDC for 2 years") == {}


# ---------------------------------------------------------------- "40% ready, in dollars" is not "only 40% dollars"
def test_a_dollar_share_without_any_euros_is_not_a_split():
    text = "Keep 40% ready any day, in dollars; the rest earns in US Treasuries; no lending."
    draft = merge_parse(text, parse_thesis(text), {"numbers": [
        {"field": "usd", "pct": 40, "quote": "Keep 40% ready any day, in dollars"},
        {"field": "min_cash", "pct": 40, "quote": "Keep 40% ready any day"}]})
    assert draft.currency_exposure == {"USD": 1.0} and draft.min_liquidity_sleeve == 0.40
    both = "60% in dollars and 40% in euro"
    kept = merge_parse(both, parse_thesis(both), {"numbers": [
        {"field": "usd", "pct": 60, "quote": "60% in dollars"}, {"field": "eur", "pct": 40, "quote": "40% in euro"}]})
    assert kept.currency_exposure == {"USD": 0.6, "EUR": 0.4}  # a real split is untouched


# ---------------------------------------------------------------- the app says "company", so the engine must understand it
@pytest.mark.parametrize("text,cap", [
    ("Savings in dollars, no single company above 20%.", 0.20), ("Up to 60% per asset and 60% per company.", 0.60),
    ("At most 15% with any one company.", 0.15), ("Savings in dollars. At most 20% per issuer.", 0.20),
])
def test_a_limit_per_company_is_understood(text, cap):
    assert parse_thesis(text).max_issuer_weight == cap


def test_my_company_is_not_a_limit():
    draft = parse_thesis("For my company, at least 10% instant cash; the company keeps 20% ready.")
    assert draft.max_issuer_weight == DEFAULT_MAX_ISSUER


# ---------------------------------------------------------------- found while trying to break the fix (19 Dec 2026)
@pytest.mark.parametrize("numbers,expected", [
    ([{"field": "eur", "pct": 20, "quote": "20% in euro"}], {"EUR": 0.2, "USD": 0.8}),
    ([{"field": "usd", "pct": 80, "quote": "80% in dollars"}], {"USD": 0.8, "EUR": 0.2}),
])
def test_a_partial_euro_split_keeps_the_rest(numbers, expected):
    """The AI's "20% in euro" used to drop the other 80%, so every euro basket Stella described failed to build."""
    text = "Savings that earn, 20% in euro, 80% in dollars, at least 30% instant cash; lend a little."
    got = merge_parse(text, parse_thesis(text), {"numbers": numbers}).currency_exposure
    assert got == pytest.approx(expected)


def test_a_share_the_rules_allow_is_not_blamed_on_the_rules():
    draft, cands, opt = build("Keep a quarter ready any day, in dollars; lend a little.")
    (d,) = plain_differences({"lending": 5.0}, draft, opt, cands)
    assert "limits, not exact shares" in d["why"]


@pytest.mark.parametrize("honest", [
    "No, nothing here is guaranteed by the government or insured. You can lose money.",  # deleted live, 19 Dec 2026
    "It isn't guaranteed or FDIC-insured.",
])
def test_a_denial_covers_the_whole_list(honest):
    assert not makes_promise(honest)


@pytest.mark.parametrize("promise", ["It isn't risky, or so they say: it's insured.", "Not now. Your money is insured.", "Nothing to fear, it is insured"])
def test_a_denial_does_not_cover_the_next_claim(promise):
    assert makes_promise(promise)


# ---------------------------------------------------------------- found by an independent reviewer (19 Dec 2026)
def test_mentioning_a_company_never_replaces_the_cash_floor():
    d = parse_thesis("Keep 40% ready without depending on any one company")
    assert d.min_liquidity_sleeve == 0.40 and d.max_issuer_weight == DEFAULT_MAX_ISSUER


def test_mentioning_a_company_never_drops_the_currency_split():
    d = parse_thesis("Put 60% in dollars with one company, rest in euros")
    assert d.max_issuer_weight == DEFAULT_MAX_ISSUER and d.currency_exposure == pytest.approx({"USD": 0.6, "EUR": 0.4})


@pytest.mark.parametrize("limit", ["No more than 25% in euros", "under 25% in euros", "at least 30% in treasuries", "not over 10% lending", "below 10% lent out"])
def test_a_limit_is_not_shown_back_as_a_request(limit):
    assert asked_from_text(limit) == {}


@pytest.mark.parametrize("text", ["Keep 40% ready in dollars, no euros", "40% dollars ready any day, without any euros; lend a little."])
def test_refusing_euros_never_builds_a_euro_basket(text):
    ai = {"numbers": [{"field": "usd", "pct": 40, "quote": text.split(",")[0]}]}
    for d in (parse_thesis(text), merge_parse(text, parse_thesis(text), ai)):
        assert d.currency_exposure.get("EUR", 0) == 0 and d.currency_exposure == {"USD": 1.0}


@pytest.mark.parametrize("promise", [
    "I can't promise much - your money is risk-free here", "I won't say it is perfect — it is insured",
    "I can't promise a date – your returns are guaranteed", "I can't say when, though it is risk-free",
    "I can't promise speed however your deposit is insured",
])
def test_a_dash_or_a_turn_ends_the_refusal(promise):
    assert makes_promise(promise)


@pytest.mark.parametrize("text", ["Put my savings to work, no euros.", "Half ready any day, without any euros", "Avoid euros, keep it simple"])
def test_no_euros_never_means_all_euros(text):
    """Older than this step: any mention of euros, even a refusal, defaulted the whole basket to euros."""
    assert parse_thesis(text).currency_exposure == {"USD": 1.0}


def test_asking_for_euros_still_works():
    assert parse_thesis("Put my savings in euros").currency_exposure == {"EUR": 1.0}
    assert parse_thesis("80% in dollars, the rest in euros").currency_exposure == pytest.approx({"USD": 0.8, "EUR": 0.2})


def test_she_knows_what_can_be_borrowed_against():
    assert "Borrow page" in CHAT_SYSTEM and "two shared baskets" in CHAT_SYSTEM and "without notice" in CHAT_SYSTEM

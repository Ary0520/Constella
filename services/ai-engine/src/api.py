"""
HTTP API for the thesis engine (used by the sandbox console and, later, the
real frontend). stdlib only.

  POST /thesis   {"text", "jurisdiction", "investor_class", "owner"?, "use_llm"?, "asked"?}
  POST /chat     {"messages": [{"role": "user"|"stella", "text"}], "profile"?, "context"?}  (Stella; 503 = fall back to /thesis)
       -> draft, allocation, simulation, explanation (+ optional AI summary),
          the exact on-chain bind_policy terms, and - only when `owner` (the
          signing G/C address) is given - the canonical policy + its hash.
          422 {"error": "INFEASIBLE", "reasons", "nearest"?} when the rules
          cannot all hold (the optimizer fails closed).
  GET  /registry?jurisdiction=..&investor_class=..  -> assets + why not eligible
  GET  /yields   -> live rates read from the chain
  GET  /health

Config (env): CONSTELLA_RPC_URL, CONSTELLA_NETWORK_PASSPHRASE, REGISTRY_ID,
ORACLE_ID, READ_SOURCE (any existing account, for simulations), API_HOST
(127.0.0.1), API_PORT (8790), API_CORS_ORIGIN (comma-separated browser origins; http://localhost:5173),
LLM_ENABLED=1 to allow "use_llm" (then OPENROUTER_API_KEY and
LLM_RUN_BUDGET_USD, default 0.05 for the whole process).
"""
from __future__ import annotations

import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, Dict, Optional
from urllib.parse import parse_qs, urlparse

from src import eligibility
from src.differences import asked_from_text, clean_asked, plain_differences
from src.explainer import generate_explanation
from src.optimizer import InfeasibleAllocation, choose_numeraire, optimize_portfolio
from src.parser import parse_thesis, wants_euros
from src.models import PolicyDraft
from src.retriever import AssetRegistry, retrieve_candidates
from src.signer import assemble_canonical_policy, basket_name_for, compute_policy_hash, onchain_terms, validate_owner
from src.simulator import simulate_portfolio

MAX_BODY = 16 * 1024


# Only used to derive preview terms; never hashed or returned (see Engine.thesis).
_PREVIEW_OWNER = "CAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABSC4"


class DailyGuard:
    """Stella chat's own spend budget, reset each UTC day (kept apart from the
    thesis engine's budget so chatting can never starve basket building)."""

    def __init__(self, budget_usd: float, today: Callable[[], str] = lambda: time.strftime("%Y-%m-%d", time.gmtime())):
        self.budget_usd, self.today = budget_usd, today
        self._day, self._guard = None, None

    def guard(self):
        from src.llm import SpendGuard
        if self._day != self.today():
            self._day, self._guard = self.today(), SpendGuard(self.budget_usd)
        return self._guard


OFF_NAMES = {"EURC": "digital euros (EURC)", "USTRY": "US Treasuries (USTRY)"}
NO_EUROS = {"what": "euro", "asked": "euros", "got": "0%",
            "why": "Euros can't be bought at a fair price on this network right now, so that part stays in dollars."}
# Step 20 (review 2): stack 2's baskets hold no euros at all.
NO_EUROS_HERE = dict(NO_EUROS, why="These baskets don't hold euros, so that part is in dollars.")


class Engine:
    def __init__(self, load_registry: Callable[[], AssetRegistry], llm_factory: Optional[Callable] = None,
                 live_yields: Optional[Callable] = None, cache_seconds: float = 60.0,
                 vault_numeraires: tuple = ("USDC",), chat_factory: Optional[Callable] = None,
                 assets_off: tuple = (), stack: int = 1, history: Optional[Callable] = None, rates: Optional[Callable] = None):
        if stack not in (1, 2):
            raise ValueError(f"unknown contract stack {stack!r}")
        # Step 20: which contract stack this engine serves (its registry); every draft carries it, so the app creates the
        # basket on that stack's factory.
        self.stack = stack
        # Step 20 P2-F: the past (best and worst 12 months, each holding's worst year); None = not configured.
        self.history = history
        # Stella v2 S2V-1: today's rates, display only (never the optimizer); None = not configured.
        self.rates = rates
        self.load_registry, self.llm_factory, self.live_yields = load_registry, llm_factory, live_yields
        self.chat_factory = chat_factory
        # Step 19: assets that can't be bought right now (a drained market). Nothing new is built with them, and people are told.
        self.assets_off = tuple(assets_off)
        # Step 4: vault currencies the chain can price today - the NAV oracle's
        # base (vault-factory refuses any other, NumeraireNotOracleBase).
        self.vault_numeraires = tuple(vault_numeraires)
        self.cache_seconds = cache_seconds
        self._reg, self._at = None, 0.0

    def registry(self) -> AssetRegistry:
        if self._reg is None or time.time() - self._at > self.cache_seconds:
            reg = self.load_registry()
            for asset_id in self.assets_off:
                reg.remove(asset_id)
            if self.live_yields:
                try:
                    reg.apply_yields(self.live_yields(reg.list_assets()))
                except Exception as e:  # no live rate = unknown, never a guess
                    sys.stderr.write(f"live yields unavailable: {type(e).__name__}\n")
            self._reg, self._at = reg, time.time()
        return self._reg

    def chat(self, body: Dict) -> tuple[int, Dict]:
        """One Stella turn. 503 CHAT_UNAVAILABLE = the app falls back to sending
        the user's words straight to /thesis (rule-based reading)."""
        from src.chat import ChatInputError, chat_turn
        from src.llm import BudgetExceeded, LLMError
        if not self.chat_factory:
            return 503, {"error": "CHAT_UNAVAILABLE", "detail": "AI chat is off"}
        last: Optional[Exception] = None
        for attempt in (1, 2):  # one retry for a hiccup (live 2 Dec: a single LLMError broke a conversation)
            try:
                return 200, chat_turn(body.get("messages"), body.get("profile"), body.get("context"), self.chat_factory(),
                                      unavailable=[OFF_NAMES.get(a, a) for a in self.assets_off], stack=self.stack)
            except ChatInputError as e:
                return 400, {"error": "INVALID_CHAT", "detail": str(e)}
            except LLMError as e:  # messages never carry the key (llm._request)
                last = e
                sys.stderr.write(f"chat attempt {attempt} failed: {type(e).__name__}: {str(e)[:200]}\n")
                if isinstance(e, BudgetExceeded):
                    break
        return 503, {"error": "CHAT_UNAVAILABLE", "detail": type(last).__name__}

    def _who(self, body: Dict):
        """(owner, jurisdiction, class) from the request, or an error reply. Jurisdiction and class come from onboarding only."""
        owner = body.get("owner")
        if owner is not None:
            try:
                validate_owner(owner)
            except ValueError:
                return None, (400, {"error": "INVALID_OWNER", "detail": "a G account or C smart-account address"})
        jur = str(body.get("jurisdiction", "")).strip()
        cls = str(body.get("investor_class", "retail")).strip()
        if not jur:
            return None, (400, {"error": "JURISDICTION_REQUIRED", "detail": "from onboarding, never from the text"})
        return (owner, jur, cls), None

    def _read(self, text: str, body: Dict, jur: str, cls: str, known):
        source, ai_note = "rules", None
        if body.get("use_llm") and self.llm_factory:
            from src.thesis_llm import parse_thesis_llm
            draft, source = parse_thesis_llm(text, self.llm_factory(), jurisdiction=jur, investor_class=cls, known_exposures=known)
        else:
            draft = parse_thesis(text, jurisdiction=jur, investor_class=cls, known_exposures=known)
            if body.get("use_llm"):
                ai_note = "AI reading is disabled on this server; used the rule-based parser."
        return draft, source, ai_note

    def _euros(self, draft: PolicyDraft, text: str, known):
        no_euros = "EURC" in self.assets_off and draft.currency_exposure.get("EUR", 0) > 0
        # Step 20: a registry with no euros (stack 2) - a euro share, or euros wanted without a number, goes to dollars and is said.
        euros_absent = "EUR" not in known and (draft.currency_exposure.get("EUR", 0) > 0 or wants_euros(text))
        no_euros = no_euros or euros_absent
        if no_euros:
            # Only the euro share moves to dollars (review 21 Dec: resetting to all dollars wiped the gold share too).
            # Dollars fill everything that isn't gold, bitcoin or a foreign bond: on stack 1 that is all dollars, as before
            # (review 2, 21 Dec: adding only the euro share left "70% dollars, 20% euros" at 90% and the basket failed).
            cur = {k: v for k, v in draft.currency_exposure.items() if k not in ("EUR", "USD")}
            cur["USD"] = round(1.0 - sum(cur.values()), 4)
            draft = draft.model_copy(update={"currency_exposure": cur})
        return draft, no_euros, euros_absent

    def thesis(self, body: Dict) -> tuple[int, Dict]:
        text = body.get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > 4000:
            return 400, {"error": "INVALID_TEXT", "detail": "1-4000 characters"}
        who, err = self._who(body)
        if err:
            return err
        owner, jur, cls = who
        reg = self.registry()
        # Step 20: the exposures this registry holds (stack 2: gold, bitcoin, pesos, reais); the readers use only these.
        known = {c.currency.upper() for c in reg.list_assets()}
        draft, source, ai_note = self._read(text, body, jur, cls, known)
        draft, no_euros, euros_absent = self._euros(draft, text, known)
        return self._build(text, draft, body, owner, jur, cls, reg, source, ai_note, no_euros, euros_absent)

    def _build(self, text: str, draft: PolicyDraft, body: Dict, owner, jur: str, cls: str, reg, source: str, ai_note,
               no_euros: bool, euros_absent: bool, summary_ok: bool = True) -> tuple[int, Dict]:
        cands = retrieve_candidates(draft, reg)
        ids = [c.asset_id for c in cands]
        wanted = choose_numeraire(draft, cands)
        numeraire = wanted if wanted in self.vault_numeraires else next((n for n in self.vault_numeraires if n in ids), None)
        note = ([f"a {wanted} vault needs a price feed based on {wanted} on chain (coming); your vault currency is "
                 f"{numeraire} - euro holdings are kept within your caps"] if wanted and wanted != numeraire else [])
        try:
            opt = optimize_portfolio(draft, cands, numeraire=numeraire)
        except InfeasibleAllocation as e:
            return 422, {"error": "INFEASIBLE", "reasons": note + e.reasons, "relaxed": e.relaxed,
                         "nearest": e.nearest.model_dump() if e.nearest else None, "draft": draft.model_dump()}
        except ValueError as e:
            return 422, {"error": "INFEASIBLE", "reasons": [str(e)], "draft": draft.model_dump()}
        sim = simulate_portfolio(opt.weights, cands, draft)
        exp = generate_explanation(text, draft, opt, cands)
        # The numbers the user said: from the chat, else read from this text (the AI was down).
        asked = clean_asked(body.get("asked")) or asked_from_text(text)
        summary = None
        if summary_ok and body.get("use_llm") and self.llm_factory:
            from src.thesis_llm import explain_llm
            summary, ai_note = explain_llm(draft, opt, exp, cands, self.llm_factory())
        # OPEN-ISSUES #3: the hash commits to the real owner and to exactly the
        # terms enforced on chain. Without an owner the response is a preview:
        # the same terms, but no signable hash.
        canonical = assemble_canonical_policy(draft, opt, cands, basket_name_for(text), owner=owner or _PREVIEW_OWNER)
        hex_hash = compute_policy_hash(canonical)[0] if owner else None
        return 200, {
            "parse_source": source, "ai_note": ai_note, "draft": draft.model_dump(), "allocation": opt.model_dump(),
            "simulation": sim.model_dump(), "explanation": exp.model_dump(), "ai_summary": summary,
            "differences": ([dict(NO_EUROS_HERE if euros_absent else NO_EUROS,
                                  asked=f"{asked['euro']:g}% in euros" if "euro" in asked else "euros")] if no_euros else [])
            + plain_differences({k: v for k, v in asked.items() if not (no_euros and k == "euro")}, draft, opt, cands,
                                {c.currency.upper() for c in eligibility.eligible_assets(reg.list_assets(), jur, cls)}),
            "policy": json.loads(canonical.model_dump_json()) if owner else None, "policy_hash": hex_hash,
            "signable": bool(owner), "bind_policy": onchain_terms(canonical),
            "numeraire_contract": next(c.contract_address for c in cands if c.asset_id == opt.numeraire),
            "ineligible": reg.eligibility(jur, cls), "stack": self.stack,
            "history": self._history(opt.weights),
            "rates_now": self._rates(opt.weights),
        }

    def options(self, body: Dict) -> tuple[int, Dict]:
        """Stella v2 S2V-2: "as you said" and "same mix, half the swings", built from the person's own answers, plus what-if chips
        applied to those answers (structured, never a rewritten sentence)."""
        from src.options import CHIP_IDS, apply_chip, chips_for, half_swings
        who, err = self._who(body)
        if err:
            return err
        owner, jur, cls = who
        reg = self.registry()
        known = {c.currency.upper() for c in reg.list_assets()}
        text = body.get("text")
        if isinstance(text, str) and text.strip():
            if len(text) > 4000:
                return 400, {"error": "INVALID_TEXT", "detail": "1-4000 characters"}
            draft, source, ai_note = self._read(text, body, jur, cls, known)
        elif isinstance(body.get("answers"), dict):
            try:
                draft = PolicyDraft.model_validate(body["answers"])
            except ValueError:
                return 400, {"error": "INVALID_ANSWERS", "detail": "answers must be a draft the engine returned"}
            text, source, ai_note = "", "answers", None
        else:
            return 400, {"error": "INVALID_TEXT", "detail": "text, or answers from an earlier reply"}
        # Never from the client's answers: jurisdiction and class come from onboarding, as for /thesis.
        draft = draft.model_copy(update={"jurisdiction": jur, "investor_class": cls})
        edit = body.get("edit")
        if edit is not None:
            if edit not in CHIP_IDS:
                return 400, {"error": "INVALID_EDIT", "detail": f"one of {', '.join(CHIP_IDS)}"}
            try:
                draft = apply_chip(draft, edit, known)
            except ValueError as e:
                return 422, {"error": "CHIP_UNAVAILABLE", "detail": str(e)}
        draft, no_euros, euros_absent = self._euros(draft, text, known)
        status, first = self._build(text, draft, body, owner, jur, cls, reg, source, ai_note, no_euros, euros_absent)
        extra = {"answers": draft.model_dump(), "chips": chips_for(draft, known)}
        if status != 200:
            return status, {**first, **extra}
        out = [dict(first, id="as_said", title="As you said")]
        steadier = half_swings(draft)
        if steadier is not None:
            d2, freed = steadier
            s2, second = self._build(text, d2, body, owner, jur, cls, reg, source, ai_note, no_euros, euros_absent, summary_ok=False)
            if s2 == 200:
                for d in second["differences"]:
                    if d["what"] in ("gold", "bitcoin", "mexico_bonds", "brazil_bonds"):
                        d["why"] = "Halved on purpose in this option; the difference is kept as instant dollars."
                out.append(dict(second, id="half_swings", title="Same mix, half the swings",
                                subtitle=f"Gold, bitcoin and foreign bonds halved; {freed * 100:g} points more kept as instant dollars."))
        return 200, {"options": out, **extra}

    def _rates(self, weights: Dict[str, float]) -> Optional[Dict]:
        if not self.rates:
            return None
        from src.rates import rates_for
        return rates_for(weights, self.rates())

    def _history(self, weights: Dict[str, float]) -> Optional[Dict]:
        h = self.history() if self.history else None
        if h is None:
            return None
        out = h.best_worst(weights)
        out["stress"] = h.stress(weights)
        return out


# Room for hidden reasoning (OpenRouter reserves at least 1,024 tokens for it on Claude) plus the answer itself.
LLM_MAX_TOKENS = 3000
LLM_REASONING = "low"


def llm_factories(env) -> tuple[Optional[Callable], Optional[Callable]]:
    """(thesis client, chat client) factories, or (None, None) when the AI is off."""
    if env.get("LLM_ENABLED") != "1":
        return None, None
    from src.llm import OpenRouterClient, SpendGuard
    guard = SpendGuard(float(env.get("LLM_RUN_BUDGET_USD", "0.05")))  # shared by every request
    # Stella chat: its own daily budget (default $0.30/day), so chatting can never starve basket building.
    daily = DailyGuard(float(env.get("CHAT_DAILY_BUDGET_USD", "0.30")))
    return (lambda: OpenRouterClient(guard, max_tokens=LLM_MAX_TOKENS, reasoning_effort=LLM_REASONING),
            lambda: OpenRouterClient(daily.guard(), max_tokens=LLM_MAX_TOKENS, timeout=30.0, reasoning_effort=LLM_REASONING))


def make_handler(engine: Engine, cors_origin: str):
    # Comma-separated allow-list of browser origins (the console, the app).
    allowed = frozenset(o.strip().rstrip("/") for o in (cors_origin or "").split(",") if o.strip())

    class Handler(BaseHTTPRequestHandler):
        server_version = "constella-thesis-api"

        def log_message(self, fmt, *args):  # never log request bodies (theses are private)
            sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

        def _reply(self, status: int, body: Dict) -> None:
            data = json.dumps(body, default=str).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Vary", "Origin")
            origin = (self.headers.get("Origin") or "").rstrip("/")
            if origin in allowed:  # answer only a listed caller origin
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_OPTIONS(self):
            self._reply(204, {})

        def do_GET(self):
            url = urlparse(self.path)
            try:
                if url.path == "/health":
                    return self._reply(200, {"ok": True, "llm": engine.llm_factory is not None, "stack": engine.stack})
                if url.path == "/registry":
                    q = parse_qs(url.query)
                    reg = engine.registry()
                    out = {"assets": [a.model_dump() for a in reg.list_assets()]}
                    if q.get("jurisdiction"):
                        out["ineligible"] = reg.eligibility(q["jurisdiction"][0], q.get("investor_class", ["retail"])[0])
                    return self._reply(200, out)
                if url.path == "/yields":
                    reg = engine.registry()
                    return self._reply(200, {a.asset_id: a.current_yield_pct for a in reg.list_assets() if a.current_yield_pct > 0})
                return self._reply(404, {"error": "NOT_FOUND"})
            except Exception as e:
                sys.stderr.write(f"internal error: {type(e).__name__}: {e}\n")
                return self._reply(500, {"error": "INTERNAL", "detail": type(e).__name__})

        def do_POST(self):
            route = urlparse(self.path).path
            if route not in ("/thesis", "/chat", "/options"):
                return self._reply(404, {"error": "NOT_FOUND"})
            try:
                n = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                n = -1
            if n <= 0 or n > MAX_BODY:
                return self._reply(400, {"error": "INVALID_PARAMS", "detail": "body size"})
            try:
                body = json.loads(self.rfile.read(n))
                assert isinstance(body, dict)
            except Exception:
                return self._reply(400, {"error": "INVALID_PARAMS", "detail": "JSON object expected"})
            try:
                handler = {"/chat": engine.chat, "/options": engine.options}.get(route, engine.thesis)
                status, out = handler(body)
                return self._reply(status, out)
            except ValueError as e:  # e.g. unknown investor class
                return self._reply(400, {"error": "INVALID_PARAMS", "detail": str(e)[:200]})
            except Exception as e:
                sys.stderr.write(f"internal error: {type(e).__name__}: {e}\n")
                return self._reply(500, {"error": "INTERNAL", "detail": type(e).__name__})

    return Handler


def _rates_provider(env) -> Optional[Callable]:
    if env.get("RATES_NOW", "1") != "1":
        return None
    from src.rates import rate_provider
    return rate_provider()


def history_provider(env) -> Callable:
    """The past for P2-F: the committed open series at once; bitcoin fetched in the background (free endpoint, testnet only;
    owner decision 21 Dec 2026), added when it arrives. Until then a basket holding bitcoin shows no figure and says why."""
    import threading
    from pathlib import Path
    from src.btc_history import SOURCE as BTC_SOURCE, load_or_fetch
    from src.history import History, load_open
    try:
        frame = load_open()
    except Exception as e:  # a missing or broken data file must never stop the engine: no history, said plainly
        sys.stderr.write(f"history unavailable: {type(e).__name__}: {str(e)[:200]}\n")
        return lambda: None
    sources = ["US Treasury (public domain)", "Banco de Mexico (banxico.org.mx)", "Banco Central do Brasil (ODbL)",
               "National Bank of Ukraine open data (bank.gov.ua/en/open-data)"]
    state = {"h": History(frame, sources)}

    def fetch():
        cache = Path(env.get("HISTORY_CACHE", "/data/btc_month_ends.json" if Path("/data").is_dir() else "/tmp/btc_month_ends.json"))
        btc = load_or_fetch(cache, str(frame.index[0]), str(frame.index[-1]))
        if btc:
            f = frame.copy()
            f["btc_usd"] = [btc.get(str(m)) for m in f.index]
            if f["btc_usd"].notna().all():
                state["h"] = History(f, sources + [BTC_SOURCE])
    if env.get("HISTORY_BTC", "1") == "1":
        threading.Thread(target=fetch, daemon=True).start()
    return lambda: state["h"]


def cli() -> None:
    env = os.environ
    rpc, pas, src = env["CONSTELLA_RPC_URL"], env["CONSTELLA_NETWORK_PASSPHRASE"], env["READ_SOURCE"]
    load = lambda: AssetRegistry.from_chain(rpc, pas, env["REGISTRY_ID"], src)
    yields = None
    if env.get("ORACLE_ID"):
        from src.yields import live_lending_yields
        yields = lambda cands: live_lending_yields(rpc, pas, src, env["ORACLE_ID"], cands)
    llm, chat = llm_factories(env)
    off = tuple(a.strip() for a in env.get("ASSETS_OFF", "").split(",") if a.strip())
    engine = Engine(load, llm, yields, chat_factory=chat, assets_off=off, stack=int(env.get("STELLA_STACK", "1")),
                    history=history_provider(env), rates=_rates_provider(env))
    host, port = env.get("API_HOST", "127.0.0.1"), int(env.get("API_PORT", "8790"))
    sys.stderr.write(f"constella thesis API on {host}:{port} (stack {engine.stack}, LLM {'on' if llm else 'off'})\n")
    ThreadingHTTPServer((host, port), make_handler(engine, env.get("API_CORS_ORIGIN", "http://localhost:5173"))).serve_forever()


if __name__ == "__main__":
    cli()

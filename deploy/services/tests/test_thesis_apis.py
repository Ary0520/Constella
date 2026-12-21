"""Step 20 P2-C (21 Dec 2026): a second thesis API reads stack 2's registry and is served at /api2. Stella's paid model runs in
ONE of the two engines (LLM_STACK, default 1), so its spend caps (LLM_RUN_BUDGET_USD, CHAT_DAILY_BUDGET_USD) never double."""
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


sup = load("supervisor")
proxy = load("proxy")
BASE = {"REGISTRY_ID": "CREG1", "API_PORT": "8790", "LLM_ENABLED": "1", "LLM_RUN_BUDGET_USD": "1.00", "READ_SOURCE": "GREAD"}


def test_only_stack_one_without_a_stack_two_registry():
    [(name, cmd, cwd, env)] = sup.thesis_apis(dict(BASE))
    assert name == "thesis-api" and env["REGISTRY_ID"] == "CREG1" and env["LLM_ENABLED"] == "1"
    assert cmd == ["python", "-m", "src.api"] and cwd == "/app/services/ai-engine"


def test_stack_two_engine_reads_its_own_registry_on_its_own_port():
    one, two = sup.thesis_apis(dict(BASE, S2_REGISTRY_ID="CREG2"))
    assert two[0] == "thesis-api-2"
    assert (two[3]["REGISTRY_ID"], two[3]["API_PORT"], two[3]["STELLA_STACK"]) == ("CREG2", "8791", "2")
    assert (one[3]["REGISTRY_ID"], one[3]["API_PORT"]) == ("CREG1", "8790"), "stack 1 is unchanged"
    assert two[3]["READ_SOURCE"] == "GREAD", "everything else is shared"


def test_the_paid_model_runs_in_one_engine_only():
    one, two = sup.thesis_apis(dict(BASE, S2_REGISTRY_ID="CREG2"))
    assert (one[3]["LLM_ENABLED"], two[3]["LLM_ENABLED"]) == ("1", "0"), "default: stack 1 keeps Stella's model"
    one, two = sup.thesis_apis(dict(BASE, S2_REGISTRY_ID="CREG2", LLM_STACK="2"))
    assert (one[3]["LLM_ENABLED"], two[3]["LLM_ENABLED"]) == ("0", "1"), "moving Stella to stack 2 turns stack 1's model off"


def test_a_disabled_model_stays_disabled_everywhere():
    one, two = sup.thesis_apis(dict(BASE, S2_REGISTRY_ID="CREG2", LLM_ENABLED="0", LLM_STACK="2"))
    assert (one[3]["LLM_ENABLED"], two[3]["LLM_ENABLED"]) == ("0", "0")


def test_stack_two_has_its_own_switched_off_assets():
    # Review 21 Dec: copying ASSETS_OFF=EURC made engine 2's "no euros" reset turn "20% euros, 20% gold" into all dollars.
    one, two = sup.thesis_apis(dict(BASE, S2_REGISTRY_ID="CREG2", ASSETS_OFF="EURC"))
    assert one[3]["ASSETS_OFF"] == "EURC" and two[3]["ASSETS_OFF"] == ""
    one, two = sup.thesis_apis(dict(BASE, S2_REGISTRY_ID="CREG2", ASSETS_OFF="EURC", S2_ASSETS_OFF="TBTC"))
    assert two[3]["ASSETS_OFF"] == "TBTC"


def test_the_base_environment_is_never_changed():
    base = dict(BASE, S2_REGISTRY_ID="CREG2", LLM_STACK="2")
    sup.thesis_apis(base)
    assert base["LLM_ENABLED"] == "1" and base["REGISTRY_ID"] == "CREG1" and base["API_PORT"] == "8790"


def test_proxy_routes_api2_to_the_second_engine_and_api_still_to_the_first():
    route = lambda path: proxy.route(path)
    assert route("/api2/chat") == (("127.0.0.1", 8791), "/chat")
    assert route("/api2") == (("127.0.0.1", 8791), "/")
    assert route("/api/chat") == (("127.0.0.1", 8790), "/chat")
    assert route("/api") == (("127.0.0.1", 8790), "/")
    assert route("/apix/chat") == (None, None)
    assert route("/relayer/health") == (("127.0.0.1", 8787), "/health")


def test_health_reports_the_second_engine_only_when_it_is_configured():
    seen = []
    ok = lambda host, port, path: seen.append(port) or True
    assert "thesis_api2" not in proxy.health({}, ok)
    h = proxy.health({"S2_REGISTRY_ID": "CREG2"}, ok)
    assert h["thesis_api2"] is True and 8791 in seen and h["thesis_api"] is True and h["relayer"] is True


def test_engine_one_is_always_stack_one():
    # Review 2: engine 1 inherited STELLA_STACK; set to 2 on Railway, stack-1 drafts would be labelled stack 2.
    [(_, _, _, env)] = sup.thesis_apis(dict(BASE, STELLA_STACK="2"))
    assert env["STELLA_STACK"] == "1"


def test_the_model_never_ends_up_nowhere():
    # Review 2: LLM_STACK=2 with no stack-2 registry turned the model off in every engine.
    [(_, _, _, env)] = sup.thesis_apis(dict(BASE, LLM_STACK="2"))
    assert env["LLM_ENABLED"] == "1"

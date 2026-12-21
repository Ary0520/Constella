"""Step 20 P2-D (21 Dec 2026): Stella on stack 2 knows its assets (who issues them, who can freeze them, that gold and bitcoin
are test stand-ins, that the bonds move with the peso and the real). Stack 1's Stella is unchanged."""
from src.api import Engine
from src.chat import CHAT_SYSTEM, chat_turn
from tests.test_stack2_assets import stack2_registry


class Capture:
    def __init__(self, reply="Got it. How much would you like in gold?"):
        self.reply, self.system, self.schema = reply, None, None

    def chat_json(self, system, user, name, schema):
        self.system, self.schema = system, schema
        return {"reply": self.reply, "quick_replies": ["10%", "20%"], "ready": False, "thesis": "", "asked": []}


HELLO = [{"role": "user", "text": "I want some gold and a little bitcoin with my savings."}]


def asked_fields(schema):
    return set(schema["properties"]["asked"]["items"]["properties"]["field"]["enum"])


def test_stack_one_stella_is_unchanged():
    c = Capture()
    chat_turn(HELLO, None, None, c)
    assert c.system == CHAT_SYSTEM
    assert asked_fields(c.schema) == {"instant", "treasuries", "lending", "euro"}


def test_stack_two_stella_knows_its_assets_and_is_honest_about_them():
    c = Capture()
    chat_turn(HELLO, None, None, c, stack=2)
    p = c.system.lower()
    for word in ("gold", "bitcoin", "mexican", "brazilian", "test stand-in", "etherfuse", "peso", "real", "freeze"):
        assert word in p, word
    assert "bitcoin, stocks, gold, is not available" not in p
    assert "lending" in p and "euro" in p  # says plainly they aren't in these baskets
    assert asked_fields(c.schema) == {"instant", "treasuries", "gold", "bitcoin", "mexico_bonds", "brazil_bonds"}


def test_a_promise_is_still_blocked_on_stack_two():
    out = chat_turn(HELLO, None, None, Capture(reply="Gold is risk-free, you can't lose."), stack=2)
    assert out["source"] == "guarded" and "risk-free" not in out["reply"]


def test_the_engine_gives_stella_its_own_stack():
    c = Capture()
    eng = Engine(stack2_registry, chat_factory=lambda: c, stack=2)
    status, out = eng.chat({"messages": HELLO})
    assert status == 200 and "test stand-in" in c.system.lower()


def test_every_example_sentence_in_the_prompt_builds_what_it_says():
    import re
    from src.chat import CHAT_SYSTEM_2
    examples = re.findall(r'^\s+"([^"]+\.)"$', CHAT_SYSTEM_2, re.M)
    assert len(examples) == 3
    eng = Engine(stack2_registry, stack=2)
    words = {"gold": "TGOLD", "bitcoin": "TBTC", "Mexican": "CETES", "Brazilian": "TESOURO"}
    for text in examples:
        status, out = eng.thesis({"text": text, "jurisdiction": "DE", "investor_class": "retail"})
        assert status == 200, (text, out)
        w = out["allocation"]["weights_bps"]
        for clause in re.split(r";", text):
            pct = re.search(r"(\d+)% in", clause)
            for word, asset in words.items():
                if pct and word in clause:
                    want = int(pct.group(1)) * 100
                    got = w.get(asset, 0)
                    assert (got <= want) if "at most" in clause else abs(got - want) <= 50, (text, asset, got)
        floor = re.search(r"at least (\d+)% instant", text)
        assert out["draft"]["min_liquidity_sleeve"] == int(floor.group(1)) / 100
        assert not out["differences"], (text, out["differences"])


def test_stack_two_stella_states_the_bitcoin_limit():
    c = Capture()
    chat_turn(HELLO, None, None, c, stack=2)
    assert "bitcoin at most 15%" in c.system.lower()


def test_stack_two_stella_is_plain_and_factual():
    # Owner, 21 Dec 2026: "with no particular tone, only factual".
    c = Capture()
    chat_turn(HELLO, None, None, c, stack=2)
    assert "warm" not in c.system.lower() and "plain and factual" in c.system.lower()

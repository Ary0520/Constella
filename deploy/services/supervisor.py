"""Run every Constella service in one container and restart any that exits
(exponential backoff, capped). The feeder runs once every FEEDER_INTERVAL
seconds (ECB publishes on business days). Logs are prefixed per service."""
import json
import os
import subprocess
import sys
import threading
import time

SERVICES = {
    "proxy": (["python", "/app/proxy.py"], "/app"),
    "relayer": (["constella-relayer"], "/app"),
    "keeper": (["constella-keeper"], "/data"),
    "watchdog": (["constella-watchdog"], "/data"),
}
THESIS_CMD, THESIS_CWD = ["python", "-m", "src.api"], "/app/services/ai-engine"


def thesis_apis(base):
    """The thesis API for stack 1 (/api, port 8790) and, when S2_REGISTRY_ID is set, a second one on stack 2's registry
    (/api2, port 8791; step 20 P2-C). Stella's paid model runs in ONE of them (LLM_STACK, default 1): the other gets
    LLM_ENABLED=0, so the model's spend caps never double."""
    llm = base.get("LLM_STACK", "1")
    if llm == "2" and not base.get("S2_REGISTRY_ID"):
        sys.stdout.write("[supervisor] LLM_STACK=2 but S2_REGISTRY_ID is not set; the model stays on stack 1\n")
        llm = "1"
    one = dict(base)
    one["STELLA_STACK"] = "1"  # never inherited: a stack-1 draft must say stack 1
    if llm != "1":
        one["LLM_ENABLED"] = "0"
    out = [("thesis-api", THESIS_CMD, THESIS_CWD, one)]
    if base.get("S2_REGISTRY_ID"):
        two = dict(base)
        # Its own switched-off assets (S2_ASSETS_OFF): stack 1's ASSETS_OFF=EURC made its "no euros" reset wipe other shares.
        two.update(REGISTRY_ID=base["S2_REGISTRY_ID"], API_PORT="8791", STELLA_STACK="2", ASSETS_OFF=base.get("S2_ASSETS_OFF", ""))
        if llm != "2":
            two["LLM_ENABLED"] = "0"
        out.append(("thesis-api-2", THESIS_CMD, THESIS_CWD, two))
    return out


def pump(name, stream):
    for line in iter(stream.readline, b""):
        sys.stdout.write(f"[{name}] {line.decode(errors='replace')}")
    stream.close()


def run_forever(name, cmd, cwd, env=None):
    delay = 2
    while True:
        started = time.time()
        p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
        pump(name, p.stdout)
        code = p.wait()
        if time.time() - started > 60:
            delay = 2  # it ran fine for a while: restart quickly
        sys.stdout.write(f"[supervisor] {name} exited ({code}); restarting in {delay}s\n")
        time.sleep(delay)
        delay = min(delay * 2, 300)


def feeder_loop(tag, interval, env):
    """Run one feeder every `interval` seconds while its secret is set."""
    while True:
        if env.get("FEEDER_SECRET"):
            p = subprocess.run(["constella-feeder"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd="/data", env=env)
            for line in p.stdout.decode(errors="replace").splitlines():
                sys.stdout.write(f"[{tag}] {line}\n")
        time.sleep(interval)


def feeders():
    """ECB_EURC (FEEDER_*) and, when configured, the Etherfuse USTRY source (step 16),
    each with its OWN key and source id (oracle O7a: one key per source)."""
    base = dict(os.environ)
    out = [("feeder", int(base.get("FEEDER_INTERVAL", "21600")), base)]
    if base.get("USTRY_FEEDER_SECRET"):
        env = {k: v for k, v in base.items() if not k.startswith("FEEDER_")}
        env.update(FEEDER_KIND="etherfuse", ETHERFUSE_SYMBOL="USTRY", FEEDER_SECRET=base["USTRY_FEEDER_SECRET"],
                   FEEDER_SOURCE_ID=base.get("USTRY_SOURCE_ID", "ETHERFUSE_USTRY"))
        out.append(("feeder-ustry", int(base.get("USTRY_FEEDER_INTERVAL", "1800")), env))
    if base.get("USTRY_RS_FEEDER_SECRET"):
        # Testnet only: RedStone's mainnet USTRY price relayed by its own key (no USTRY feed on testnet).
        env = {k: v for k, v in base.items() if not k.startswith("FEEDER_")}
        env.update(FEEDER_KIND="redstone_mainnet", REDSTONE_FEED="USTRY", FEEDER_SECRET=base["USTRY_RS_FEEDER_SECRET"],
                   FEEDER_SOURCE_ID=base.get("USTRY_RS_SOURCE_ID", "REDSTONE_USTRY"))
        out.append(("feeder-ustry-rs", int(base.get("USTRY_FEEDER_INTERVAL", "1800")), env))
    return out + extra_feeders(base)


def extra_feeders(base):
    """Step 20: more relays from EXTRA_FEEDERS, a JSON list of {tag, interval, source, secret, env}. `secret` NAMES the env var
    that holds the relay's key, so no secret ever sits in the list; a relay whose key is not set is not started."""
    out = []
    for f in json.loads(base.get("EXTRA_FEEDERS") or "[]"):
        extra = {str(k): str(v) for k, v in f.get("env", {}).items()}
        if any("SECRET" in k for k in extra):
            raise ValueError(f"{f.get('tag')}: a secret may not sit in EXTRA_FEEDERS; name its env var in 'secret'")
        secret = base.get(f["secret"])
        if not secret:
            sys.stdout.write(f"[supervisor] {f['tag']}: {f['secret']} is not set; not started\n")
            continue
        env = {k: v for k, v in base.items() if not k.startswith("FEEDER_")}
        env.update(extra)
        env.update(FEEDER_SECRET=secret, FEEDER_SOURCE_ID=f["source"])
        out.append((f["tag"], int(f.get("interval", 1800)), env))
    return out


if __name__ == "__main__":
    enabled = os.environ.get("SERVICES", ",".join(list(SERVICES) + ["thesis-api"])).split(",")
    for name, (cmd, cwd) in SERVICES.items():
        if name in enabled:
            threading.Thread(target=run_forever, args=(name, cmd, cwd), daemon=True).start()
    if "thesis-api" in enabled:
        for name, cmd, cwd, env in thesis_apis(dict(os.environ)):
            threading.Thread(target=run_forever, args=(name, cmd, cwd, env), daemon=True).start()
    if "feeder" in os.environ.get("SERVICES", "feeder"):
        for tag, interval, env in feeders():
            threading.Thread(target=feeder_loop, args=(tag, interval, env), daemon=True).start()
    while True:
        time.sleep(3600)

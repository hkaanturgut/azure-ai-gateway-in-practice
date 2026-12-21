#!/usr/bin/env python3
"""How many tokens per minute does the model really serve? A 10-minute ramp through the gateway (on the VM).

    python3 agensh/loadtest.py                 # 1, 2, 4, 8 and 16 parallel callers, 2 minutes each

Uses the codex-1 run's gateway key (~/.pbench-upstream-codex-1.env). Raise the per-key token limit first
(README, "Run the team-size round"), or this measures the gateway's limit instead of the model's.
Prompts share a long prefix, so most input is cached, as it is for agents. Stops early at --max-usd.
Writes ~/loadtest.json, which round.sh requires. Standard library only; never prints the key.
"""
from __future__ import annotations

import argparse
import json
import random
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from sweep import RUNS, cost_usd

NEED = {1: 0.3e6, 2: 0.6e6, 4: 1.2e6, 8: 2.3e6}  # tokens/min at the solo agent's pace in run 2 (estimate)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--callers", default="1,2,4,8,16")
    ap.add_argument("--step-seconds", type=float, default=120)
    ap.add_argument("--prompt-words", type=int, default=25000)
    ap.add_argument("--max-usd", type=float, default=5)
    ap.add_argument("--env", type=Path, default=Path.home() / ".pbench-upstream-codex-1.env")
    ap.add_argument("--out", type=Path, default=Path.home() / "loadtest.json")
    a = ap.parse_args()
    env = dict(x.split("=", 1) for x in a.env.read_text().splitlines() if "=" in x)
    rng = random.Random(1)
    prefix = " ".join(rng.choices("red box line arrow round corner shadow text grid color scale edge".split(),
                                  k=a.prompt_words))
    lock, calls, spent, stop = threading.Lock(), [], [0.0], threading.Event()

    def call(n: int) -> None:
        body = json.dumps({"model": "chat", "input": f"{prefix}\nCall {n}. Count from 1 to 50.",
                           "max_output_tokens": 300}).encode()
        req = urllib.request.Request(env["LLM_UPSTREAM"] + "/v1/responses", data=body, headers={
            "Authorization": f"Bearer {env['LLM_UPSTREAM_TOKEN']}", "Content-Type": "application/json"})
        start, tokens, usd = time.time(), 0, 0.0
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                status, u = r.status, json.load(r).get("usage") or {}
            cached = (u.get("input_tokens_details") or {}).get("cached_tokens", 0)
            tokens = u.get("input_tokens", 0) + u.get("output_tokens", 0)
            usd = cost_usd(u.get("input_tokens", 0), cached, u.get("output_tokens", 0))
        except urllib.error.HTTPError as e:
            status = e.code
        except (OSError, ValueError):
            status = 0
        with lock:
            calls.append((time.time(), status, tokens, time.time() - start))
            spent[0] += usd
            if spent[0] >= a.max_usd:
                stop.set()
        if status != 200:
            stop.wait(1)

    steps = []
    for callers in map(int, a.callers.split(",")):
        begin = time.time()
        end = begin + a.step_seconds

        def loop(i: int) -> None:
            while time.time() < end and not stop.is_set():
                call(i)

        threads = [threading.Thread(target=loop, args=(i,)) for i in range(callers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        took, mine = time.time() - begin, [c for c in calls if c[0] >= begin]
        ok = sorted(c[3] for c in mine if c[1] == 200)
        steps.append({"callers": callers, "calls": len(mine), "ok": len(ok),
                      "throttled_429": sum(c[1] == 429 for c in mine),
                      "other_errors": sum(c[1] not in (200, 429) for c in mine),
                      "tokens_per_min": round(sum(c[2] for c in mine) / took * 60),
                      "p50_seconds": round(ok[len(ok) // 2], 1) if ok else None})
        print(steps[-1], flush=True)
        if stop.is_set():
            print(f"stopped: reached ${a.max_usd}")
            break
    best = max(s["tokens_per_min"] for s in steps)
    limited = any(s["throttled_429"] for s in steps)
    a.out.write_text(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "tokens_per_min": best,
                                 "reached_limit": limited, "stopped_at_max_usd": stop.is_set(),
                                 "cost_usd": round(spent[0], 2), "steps": steps}, indent=2))
    print(f"\nbest: {best:,} tokens/min, ${spent[0]:.2f}" + ("" if limited else " (no 429 seen: the real limit is higher)"))
    if not best:
        raise SystemExit("no call succeeded: check the key and the gateway before a round")
    for n in RUNS.values():
        verdict = "fits" if NEED[n] <= best else "expect throttling" if limited else "unknown, above what was tested"
        print(f"  {n} agent(s) need about {NEED[n] / 1e6:.1f}M/min: {verdict}")


if __name__ == "__main__":
    main()

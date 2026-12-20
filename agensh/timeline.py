#!/usr/bin/env python3
"""Collect a replay timeline for the three runs of one round (run on the VM with sudo).

Usage: timeline.py <run-id-suffix e.g. 20261220T201050Z> > timeline.json
Per run: model requests (t, agent, status, input, output tokens) from data-root/usage/usage.jsonl,
agent tool calls and git pushes from data-root/acp/*/events.jsonl, and commits on main from the
team's Gitea repo. Times are seconds since the earliest event across all three runs.
"""
import json
import subprocess
import sys
from pathlib import Path

SUFFIX = sys.argv[1]
TASK = "stathissideris__ditaa.f2286c4"
HOME = Path("/home/azureuser")
out = {}
for run in ("solo", "team-codex", "team-copilot"):
    hits = sorted(HOME.glob(f"pbench-trajectories/{TASK}.single-node.{run}-{SUFFIX[:9]}*"))
    data = hits[0] / "data-root"
    reqs = []
    for line in (data / "usage/usage.jsonl").open():
        e = json.loads(line)
        u = e.get("usage") or {}
        reqs.append([e["ts"], e["agent"], e["status"], u.get("input_tokens", 0), u.get("output_tokens", 0)])
    tools, pushes = [], []
    for f in sorted((data / "acp").glob("*/events.jsonl")):
        for line in f.open(errors="replace"):
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get("event") == "tool.begin" and "at_ms" in e:
                tools.append([e["at_ms"] / 1000, e["agent"]])
                if "git push" in str(e.get("tool", "")):
                    pushes.append([e["at_ms"] / 1000, e["agent"]])
    repo = data / "gitea/git/repositories/pbench/main.git"
    log = subprocess.run(["git", f"--git-dir={repo}", "log", "--first-parent", "main", "--format=%ct|%an|%s"],
                         capture_output=True, text=True).stdout.splitlines()
    commits = [[int(c), a, s] for c, a, s in (x.split("|", 2) for x in log) if a != "chairman"]
    out[run] = {"requests": reqs, "tools": tools, "pushes": pushes, "commits": commits}

t0 = min(x[0] for r in out.values() for k in ("requests", "tools") for x in r[k])
for r in out.values():
    for k in ("requests", "tools", "pushes", "commits"):
        r[k] = sorted([[round(x[0] - t0, 2), *x[1:]] for x in r[k]])
json.dump({"t0": t0, "runs": out}, sys.stdout)

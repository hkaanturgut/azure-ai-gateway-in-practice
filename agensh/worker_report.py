#!/usr/bin/env python3
"""Per-worker activity from an Agensh trajectory (run on the VM, sudo).
Usage: worker_report.py <trajectory-dir>
Prints tool calls, git pushes, gh/tea PR calls, board claims, language of files written, and
the first and last tool call times (minutes after the first event)."""
import json
import re
import sys
from collections import Counter
from pathlib import Path

root = Path(sys.argv[1]) / "data-root" / "acp"
t0 = None
rows = []
for f in sorted(root.glob("*/events.jsonl")):
    ev = []
    for line in f.open(errors="replace"):
        try:
            ev.append(json.loads(line))
        except ValueError:
            pass
    ev.sort(key=lambda e: e.get("seq", 0))
    rows.append((f.parent.name, ev))
    starts = [e["at_ms"] for e in ev if "at_ms" in e]
    if starts:
        t0 = min(t0 or starts[0], starts[0])

for agent, ev in rows:
    tools = [e for e in ev if e.get("event") == "tool.begin"]
    text = [str(e.get("tool", "")) for e in tools]
    kinds = Counter()
    for t in text:
        if "git push" in t: kinds["git push"] += 1
        if re.search(r"\bgit commit\b", t): kinds["git commit"] += 1
        if "/pulls" in t or "pr create" in t or "pull request" in t.lower(): kinds["PR api"] += 1
        if "/opt/pbench/executable" in t: kinds["run reference"] += 1
        if re.search(r"\b(javac|java)\b", t): kinds["java"] += 1
        if re.search(r"\bpython3?\b", t): kinds["python"] += 1
        if "mattermost" in t.lower() or "/api/v4/posts" in t: kinds["chat api"] += 1
        if "board" in t.lower(): kinds["board"] += 1
    mins = [(e["at_ms"] - t0) / 60000 for e in tools if "at_ms" in e]
    pushes = [(e["at_ms"] - t0) / 60000 for e in tools if "git push" in str(e.get("tool", "")) and "at_ms" in e]
    other = Counter(e.get("event") for e in ev)
    print(f"{agent}: {len(tools)} tool calls, first {min(mins, default=0):.0f}m last {max(mins, default=0):.0f}m, "
          f"pushes at {[round(p) for p in pushes]}")
    print(f"   {dict(kinds)}")
    print(f"   events {dict(other.most_common(8))}")

#!/usr/bin/env python3
"""Run on the VM during a run: list agent tool calls that touch the reference jar.
Reads live Agensh event logs under /opt/agensh/.claude-team-data/<profile>/acp/*/events.jsonl."""
import json
from pathlib import Path

hits = {}
for f in Path("/opt/agensh/.claude-team-data").glob("pbench-single-node-ditaa-*/acp/*/events.jsonl"):
    run = f.parts[4].removeprefix("pbench-single-node-ditaa-")
    calls = 0
    for line in f.open(errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("event") != "tool.begin":
            continue
        calls += 1
        tool = str(e.get("tool", ""))
        if "_embed" in tool or ".jar" in tool:
            hits.setdefault(run, []).append(f"{e.get('agent')}: {tool[:200]}")
    hits.setdefault(run, [])
    print(f"{run} {f.parent.name}: {calls} tool calls")
for run, h in hits.items():
    print(f"== {run}: {len(h)} jar-related calls")
    for x in h[:5]:
        print("  ", x.replace("\n", " | "))

#!/usr/bin/env python3
"""Compare ProgramBench eval results across the three runs (run on the VM).

Reads ~/pbench-trajectories/<task>.single-node.<run-id>/out/<task>.eval.json for each
run id in ~/run-id-<run>, prints pass counts and the failing test names, and writes
~/results.json. Use pbench_score_report.py for the canonical (deduplicated) score.
"""
import json
from collections import Counter
from pathlib import Path

TASK = "stathissideris__ditaa.f2286c4"
HOME = Path.home()
out = {}
for run in ("solo", "team-codex", "team-copilot"):
    rid = (HOME / f"run-id-{run}").read_text().strip()
    f = HOME / "pbench-trajectories" / f"{TASK}.single-node.{rid}" / "out" / f"{TASK}.eval.json"
    if not f.exists():
        out[run] = {"run_id": rid, "status": "no eval yet"}
        continue
    ev = json.loads(f.read_text())
    rows = ev.get("test_results") or []
    status = Counter(r.get("status") for r in rows)
    failing = sorted({r.get("full_name") or r.get("name") for r in rows if r.get("status") != "passed"})
    out[run] = {"run_id": rid, "rows": len(rows), "status": dict(status), "failing": failing}

(HOME / "results.json").write_text(json.dumps(out, indent=2))
for run, r in out.items():
    print(run, r.get("status"), r.get("rows"))
    for t in r.get("failing", []):
        print("   x", t)

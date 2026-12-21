#!/usr/bin/env python3
"""Team-size round: record, export and compare Codex runs with 1, 2, 4 and 8 agents (on the VM).

  sweep.py record <run>   while a run is live: log every change of the team's main branch
  sweep.py export <run>   after it: one submission per 15-minute checkpoint, printed as directories
  sweep.py report         after scoring: ~/round/report.json and a Markdown table on stdout

A checkpoint is what the team had merged to main at that minute, counted from its first model call.
The recorder notes when main moved, because commit times say when code was written, not merged.
`round.sh` runs all of this in order. Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RUNS = {"codex-1": 1, "codex-2": 2, "codex-4": 4, "codex-8": 8}
MINUTES = 45
CHECKPOINTS = (15, 30)  # minute 45 is the submission Agensh exports itself
TASK = os.environ.get("TASK", "stathissideris__ditaa.f2286c4")
HOME = Path.home()
AGENSH = Path(os.environ.get("AGENSH", "/opt/agensh"))
ROUND = HOME / "round"
REPO = "gitea/git/repositories/pbench/main.git"
# USD per 1M tokens, gpt-5.4-mini Global Standard, East US 2 (Azure Retail Prices API, 2026-12-21).
PRICE_INPUT, PRICE_CACHED, PRICE_OUTPUT = 0.75, 0.075, 4.50
CONFLICT = re.compile(r"\bgit\b[^|;&]*\b(rebase|merge(?!-base)|cherry-pick|mergetool)\b|<<<<<<<|CONFLICT")


def run_id(run: str) -> str:
    return (HOME / f"run-id-{run}").read_text().strip()


def trajectory(run: str) -> Path:
    return HOME / "pbench-trajectories" / f"{TASK}.single-node.{run_id(run)}"


def main_log(run: str) -> Path:
    return ROUND / run_id(run) / "main.tsv"


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    for line in path.open(errors="replace"):
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass  # a line cut off when the stack stopped
    return rows


# ---- record ----------------------------------------------------------------------------------

def record(run: str) -> None:
    short = TASK.split("__")[1].split(".")[0]
    repo = AGENSH / ".claude-team-data" / f"pbench-single-node-{short}-{run}" / REPO
    log = main_log(run)
    log.parent.mkdir(parents=True, exist_ok=True)
    last = None
    while True:  # run.sh stops it
        p = subprocess.run(["sudo", "-n", "git", f"--git-dir={repo}", "rev-parse", "--verify", "-q", "refs/heads/main"],
                           capture_output=True, text=True)
        sha = p.stdout.strip()
        if p.returncode == 0 and sha != last:
            with log.open("a") as f:
                f.write(f"{time.time():.0f}\t{sha}\n")
            last = sha
        time.sleep(10)


# ---- export ----------------------------------------------------------------------------------

def main_at(log: list[tuple[float, str]], t0: float, when: float) -> str | None:
    """The commit main pointed at at `when`; None while it still held what the team started from at t0."""
    seed = [sha for t, sha in log if t <= t0][-1]
    sha = [sha for t, sha in log if t <= when][-1]
    return sha if sha != seed else None


def export(run: str) -> None:
    traj, out = trajectory(run), ROUND / run_id(run)
    t0 = min(r["ts"] for r in read_jsonl(traj / "data-root/usage/usage.jsonl"))
    log = [(float(t), sha) for t, sha in (x.split("\t") for x in main_log(run).read_text().splitlines())]
    if not log:
        sys.exit(f"{run}: the recorder saw no main branch")
    # The seed commit is main before the first model call. Without it, a checkpoint can't be told from the seed.
    if log[0][0] > t0:
        sys.exit(f"{run}: the recorder started after the first model call; checkpoints would be wrong")

    index: dict[str, dict] = {}
    final = out / "m45" / TASK
    final.mkdir(parents=True, exist_ok=True)
    (final / "submission.tar.gz").write_bytes((traj / "out/submission.tar.gz").read_bytes())
    index["45"] = {"dir": "m45", "sha": log[-1][1]}
    exported: dict[str, str] = {}
    for minute in CHECKPOINTS:
        sha = main_at(log, t0, t0 + minute * 60)
        if sha is None:
            index[str(minute)] = {"dir": None, "sha": None}  # nothing merged yet: scores 0
            continue
        if sha not in exported:
            exported[sha] = f"m{minute}"
            with tempfile.TemporaryDirectory() as tmp:
                clone = Path(tmp) / "repo"
                subprocess.run(["git", "clone", "-q", "--no-checkout", str(traj / "data-root" / REPO), str(clone)],
                               check=True)
                subprocess.run(["git", "-C", str(clone), "checkout", "-q", "--detach", sha], check=True)
                # Agensh's own exporter, so a checkpoint is packed exactly like the final submission.
                subprocess.run([sys.executable, str(AGENSH / "tasks/programbench/scripts/pbench_submission.py"),
                                "export", "--from-dir", str(clone), "--task", TASK,
                                "--out-dir", str(out / f"m{minute}")], check=True, stdout=sys.stderr)
        index[str(minute)] = {"dir": exported[sha], "sha": sha}
    (out / "checkpoints.json").write_text(json.dumps(index, indent=2))
    for d in sorted({c["dir"] for c in index.values() if c["dir"]}):
        print(out / d)


# ---- report ----------------------------------------------------------------------------------

def cost_usd(tokens_in: int, cached: int, tokens_out: int) -> float:
    return ((tokens_in - cached) * PRICE_INPUT + cached * PRICE_CACHED + tokens_out * PRICE_OUTPUT) / 1e6


def refused_seconds(calls: list[tuple[float, str, int]]) -> float:
    """Agent-seconds between a refused model call (429 or 503) and that agent's next answered one.

    Approximate: Agensh's proxy retries some refusals itself and logs only the last status, and a call is
    logged when it ends, so the next answer's own duration is included.
    """
    total, since = 0.0, {}
    last: dict[str, float] = {}
    for ts, agent, status in sorted(calls):
        last[agent] = ts
        if status in (429, 503):
            since.setdefault(agent, ts)
        elif status < 400 and agent in since:
            total += ts - since.pop(agent)
    return total + sum(last[a] - t for a, t in since.items())


def merge_seconds(events: list[dict]) -> tuple[int, float]:
    """Count and total duration of one agent's tool calls that merge, rebase or resolve a conflict."""
    open_calls: dict[tuple, float] = {}
    count, total = 0, 0.0
    for e in events:
        key = (e.get("session"), e.get("call"))
        if e.get("event") == "tool.begin" and CONFLICT.search(f"{e.get('tool', '')} {e.get('input', '')}"):
            count += 1
            open_calls[key] = e["at_ms"]
        elif e.get("event") == "tool.end" and key in open_calls:
            total += (e["at_ms"] - open_calls.pop(key)) / 1000
    return count, total


def read_score(directory: Path) -> dict:
    gate = directory / "gate.txt"
    if not gate.exists() or not gate.read_text().startswith("PASS"):
        return {"error": gate.read_text().strip() if gate.exists() else "no integrity gate result"}
    f = directory / "score.txt"
    text = f.read_text() if f.exists() else "not scored"
    m = re.search(r"CANONICAL-KEPT\s+(\d+)/(\d+)", text)
    if not m:
        return {"error": text.strip()[-200:]}
    passed, tests = int(m[1]), int(m[2])
    return {"passed": passed, "tests": tests, "score": round(100 * passed / tests, 2)}


def report_run(run: str) -> dict:
    data, out = trajectory(run) / "data-root", ROUND / run_id(run)
    ledger = read_jsonl(data / "usage/usage.jsonl")
    use = [r.get("usage") or {} for r in ledger]
    tin, cached, tout = (sum(u.get(k, 0) for u in use) for k in ("input_tokens", "cached_input_tokens", "output_tokens"))
    merges = [merge_seconds(read_jsonl(f)) for f in sorted((data / "acp").glob("*/events.jsonl"))]
    index = json.loads((out / "checkpoints.json").read_text())
    scores = {m: read_score(out / c["dir"]) if c["dir"] else {"passed": 0, "score": 0.0, "nothing_merged": True}
              for m, c in index.items()}
    cost, passed = cost_usd(tin, cached, tout), scores["45"].get("passed")
    return {
        "agents": RUNS[run], "run_id": run_id(run), "scores": scores,
        "calls": len(ledger), "refused_429": sum(r["status"] == 429 for r in ledger),
        "refused_503": sum(r["status"] == 503 for r in ledger),
        "input_tokens": tin, "cached_input_tokens": cached, "output_tokens": tout,
        "cost_usd": round(cost, 2), "cost_per_passed_test_usd": round(cost / passed, 4) if passed else None,
        "waiting_agent_minutes": round(refused_seconds([(r["ts"], r["agent"], r["status"]) for r in ledger]) / 60, 1),
        "merge_calls": sum(c for c, _ in merges), "merge_agent_minutes": round(sum(s for _, s in merges) / 60, 1),
    }


def markdown(runs: dict[str, dict]) -> str:
    def score(r: dict, minute: str) -> str:
        s = r["scores"][minute]
        return "no score" if "score" not in s else f"{s['score']:.2f}%"

    rows = ["| Agents | Score at 15 min | at 30 min | Final (45 min) | Tests passed | Tokens | Model cost "
            "| Cost per passed test | Calls refused | Waiting after a refusal | Merging and rebasing |",
            "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in runs.values():
        budget, final = r["agents"] * MINUTES, r["scores"]["45"]
        per = r["cost_per_passed_test_usd"]
        rows.append("| " + " | ".join([
            str(r["agents"]), score(r, "15"), score(r, "30"), score(r, "45"),
            f"{final['passed']} / {final['tests']}" if "tests" in final else "–",
            f"{(r['input_tokens'] + r['output_tokens']) / 1e6:.2f}M", f"${r['cost_usd']:.2f}",
            f"${per:.3f}" if per is not None else "–",
            f"{r['refused_429'] + r['refused_503']} / {r['calls']}",
            f"{r['waiting_agent_minutes']} of {budget} agent-min",
            f"{r['merge_agent_minutes']} agent-min"]) + " |")
    return "\n".join(rows)


def report() -> None:
    runs = {}
    for run in RUNS:
        try:
            runs[run] = report_run(run)
        except (OSError, ValueError) as e:
            print(f"{run}: left out of the report: {e}", file=sys.stderr)
    ROUND.mkdir(exist_ok=True)
    (ROUND / "report.json").write_text(json.dumps(runs, indent=2))
    print(markdown(runs))
    if len(runs) < len(RUNS):
        sys.exit("INCOMPLETE: not every team size has a result")


if __name__ == "__main__":
    command, *args = sys.argv[1:] or ["help"]
    if command not in ("record", "export", "report") or len(args) != (command != "report"):
        sys.exit(__doc__)
    if args and args[0] not in RUNS:
        sys.exit(f"unknown run {args[0]}; one of {', '.join(RUNS)}")
    {"record": record, "export": export, "report": report}[command](*args)

#!/usr/bin/env bash
# One team-size round (on the VM): Codex with 1, 2, 4 and 8 agents, one after another, 45 minutes each,
# then scoring and the comparison. About 4 to 6 hours. Start it detached:
#   nohup bash agensh/round.sh > ~/round.log 2>&1 &
# Runs never overlap: they share one model deployment, and a neighbor would use up its token rate.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
brief=/opt/agensh/tasks/programbench/prompts/benchmark_brief.txt
runs=(codex-1 codex-2 codex-4 codex-8)

stop() { echo "STOP: $1" >&2; exit 1; }
grep -q "Reference artifacts are off-limits" "$brief" || stop "run: python3 agensh/harden.py brief"
grep -q "Java only" "$brief" || stop "run: python3 agensh/harden.py java"
[ -s ~/refbin/reference-jar.json ] || stop "run: python3 agensh/harden.py refhash"
[ -s ~/loadtest.json ] || stop "run the load test first: python3 agensh/loadtest.py"
for run in "${runs[@]}"; do bash "$HERE/run.sh" "$run" preflight; done

bash "$HERE/watchdog.sh" >> ~/watchdog-round.log 2>&1 &
watchdog=$!
trap 'kill "$watchdog" 2>/dev/null || true' EXIT

failed=()
for run in "${runs[@]}"; do
  bash "$HERE/run.sh" "$run" run || failed+=("$run")
done
[ ${#failed[@]} -eq 0 ] || echo "WARN: finished with errors: ${failed[*]}" >&2

bash "$HERE/score-round.sh" || echo "WARN: not every run could be scored" >&2
python3 "$HERE/sweep.py" report
echo "ROUND-DONE: stop the VM now if nothing else needs it"

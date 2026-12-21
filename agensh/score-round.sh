#!/usr/bin/env bash
# Score every checkpoint of a finished round (on the VM): integrity gate, then ProgramBench's evaluator.
#   bash agensh/score-round.sh            # all four team sizes, 4 evaluations at a time
# Scoring waits until all runs are done, so it never takes CPU from agents that are still working.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export TASK="${TASK:-stathissideris__ditaa.f2286c4}" AGENSH="${AGENSH:-/opt/agensh}"
export PROGRAMBENCH_REPO="${PROGRAMBENCH_REPO:-/opt/programbench}" PBENCH_EVAL_PYTEST_ADDOPTS='--rootdir=.'

if [ "${1:-}" = one ]; then
  dir="$2"
  [ ! -s "$dir/score.txt" ] || exit 0   # already scored
  # A void submission is a result (no score), not a failure of this script.
  python3 "$HERE/gate.py" --java "$dir/$TASK/submission.tar.gz" > "$dir/gate.txt" || exit 0
  ROOT="$AGENSH"
  log() { echo "[score $(date -u +%H:%M:%S)] $*" >> "$dir/eval.log"; }
  # shellcheck disable=SC1091
  . "$ROOT/tasks/programbench/scripts/lib_eval_slots.sh"
  mkdir -p "$dir/tmp"
  pbench_evaluate "$dir" "$TASK" "$dir/tmp" "$dir/eval.log" || log "evaluator returned $?"
  uv run -q --project "$PROGRAMBENCH_REPO" python "$ROOT/tasks/programbench/scripts/pbench_score_report.py" \
    "$dir" "$TASK" > "$dir/score.tmp" 2>&1 || true
  mv "$dir/score.tmp" "$dir/score.txt"
  echo "$dir: $(grep -E 'CANONICAL|ERROR|no eval' "$dir/score.txt" | tr -s ' ')"
  exit 0
fi

dirs=() failed=0
for run in codex-1 codex-2 codex-4 codex-8; do
  if out="$(python3 "$HERE/sweep.py" export "$run")"; then
    while IFS= read -r d; do dirs+=("$d"); done <<< "$out"
  else
    echo "$run: nothing to score" >&2; failed=1
  fi
done
[ ${#dirs[@]} -gt 0 ] || exit 1
echo "== scoring ${#dirs[@]} submissions"
printf '%s\0' "${dirs[@]}" | xargs -0 -n 1 -P "${JOBS:-4}" bash "$HERE/score-round.sh" one
exit "$failed"

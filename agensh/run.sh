#!/usr/bin/env bash
# One Agensh run on ProgramBench, behind Azure AI Gateway (REPRODUCE.md §3.4, §3.6, §3.7).
#
#   bash agensh/run.sh <run> preflight      # generate the profile + preflight (live model probe)
#   bash agensh/run.sh <run> launch         # detached launch; log in /opt/agensh/out/launch-<run>.log
#   bash agensh/run.sh <run> run            # foreground, not scored (round.sh scores the whole round)
#
# Runs (same model through the same gateway alias, one key and budget each):
#   solo          Codex ×1     PORT_BASE 24400  SUBNET_OCTET 240
#   team-codex    Codex ×4     PORT_BASE 24800  SUBNET_OCTET 241
#   team-copilot  Copilot ×4   PORT_BASE 25200  SUBNET_OCTET 242
# Team-size round (docs/TEAM-SIZE-PLAN.md), Codex only:
#   codex-1       Codex ×1     PORT_BASE 25600  SUBNET_OCTET 243
#   codex-2       Codex ×2     PORT_BASE 26000  SUBNET_OCTET 244
#   codex-4       Codex ×4     PORT_BASE 26400  SUBNET_OCTET 245
#   codex-8       Codex ×8     PORT_BASE 26800  SUBNET_OCTET 246
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
run="$1" action="${2:-preflight}"
case "$run" in
  solo)         harness=codex   workers=1 port=24400 octet=240 ;;
  team-codex)   harness=codex   workers=4 port=24800 octet=241 ;;
  team-copilot) harness=copilot workers=4 port=25200 octet=242 ;;
  codex-1)      harness=codex   workers=1 port=25600 octet=243 ;;
  codex-2)      harness=codex   workers=2 port=26000 octet=244 ;;
  codex-4)      harness=codex   workers=4 port=26400 octet=245 ;;
  codex-8)      harness=codex   workers=8 port=26800 octet=246 ;;
  *) echo "unknown run $run" >&2; exit 2 ;;
esac

cd /opt/agensh
# shellcheck disable=SC1090
set -a; . "$HOME/.pbench-upstream-$run.env"; . "$HOME/harness-versions.env"; set +a
export PROGRAMBENCH_REPO=/opt/programbench
export TASKS="${TASK:-stathissideris__ditaa.f2286c4}"
export WORKERS=$workers HOURS="${RUN_TIME:-45m}"
export AGENT_HARNESS=$harness HARNESS_VERSION="${!harness}"
export LLM_MODEL=chat REASONING_EFFORT="${REASONING_EFFORT:-medium}"
export PROFILE_SUFFIX="$run" PORT_BASE=$port SUBNET_OCTET=$octet
export PBENCH_EVAL_PYTEST_ADDOPTS='--rootdir=.'
export RUN_ID_FILE="$HOME/run-id-$run"
if [ "$action" != preflight ] || [ ! -f "$RUN_ID_FILE" ]; then
  date -u +"$run-%Y%m%dT%H%M%SZ" > "$RUN_ID_FILE"
fi
export RUN_ID="$(cat "$RUN_ID_FILE")"
H=(--agent-harness "$AGENT_HARNESS" --harness-version "$HARNESS_VERSION")

echo "== $run: $harness ×$workers, $HOURS, model=$LLM_MODEL ($REASONING_EFFORT), run id $RUN_ID"
case "$action" in
  preflight)
    bash tasks/programbench/scripts/pbench_gen_env.sh "${H[@]}"
    PREFLIGHT_ONLY=1 bash tasks/programbench/scripts/launch_single_node.sh "${H[@]}"
    ;;
  launch)
    bash tasks/programbench/scripts/pbench_gen_env.sh "${H[@]}"
    mkdir -p out
    setsid nohup bash tasks/programbench/scripts/launch_single_node.sh "${H[@]}" \
      > "out/launch-$run.log" 2>&1 < /dev/null &
    echo "launched: tail -f /opt/agensh/out/launch-$run.log"
    ;;
  run)
    bash tasks/programbench/scripts/pbench_gen_env.sh "${H[@]}"
    mkdir -p out
    python3 "$HERE/sweep.py" record "$run" &
    recorder=$!
    trap 'kill "$recorder" 2>/dev/null || true' EXIT
    rc=0
    SKIP_EVAL=1 bash tasks/programbench/scripts/launch_single_node.sh "${H[@]}" > "out/launch-$run.log" 2>&1 || rc=$?
    # Agensh refuses to start a run while the last one's output is in place; the trajectory has a copy.
    left="out/pbench-single-node-ditaa-$run/$TASKS"
    if [ -s "$HOME/pbench-trajectories/$TASKS.single-node.$RUN_ID/out/submission.tar.gz" ] && [ -d "$left" ]; then
      sudo mv "$left" "$left.single-node.$RUN_ID.archived"
    fi
    echo "== $run finished (exit $rc): out/launch-$run.log"
    exit "$rc"
    ;;
esac

#!/usr/bin/env bash
# Pull the ProgramBench task and build one worker image per agent backend (REPRODUCE.md §3.1, §3.3).
#   TASK=stathissideris__ditaa.f2286c4 bash agensh/build-workers.sh
set -euo pipefail
cd /opt/agensh
export TASKS="${TASK:-stathissideris__ditaa.f2286c4}"
export PROGRAMBENCH_REPO=/opt/programbench
image="programbench/$(echo "$TASKS" | sed 's/__/_1776_/'):task_cleanroom_v6"

echo "== task $TASKS"
uv run -q --project "$PROGRAMBENCH_REPO" programbench blob sync "$TASKS"
sudo docker pull -q "$image"

for h in codex copilot; do
  v=$(python3 core/agent/harness_config.py --agent-harness "$h" --harness-version latest \
      | python3 -c 'import json,sys; print(json.load(sys.stdin)["version"])')
  echo "== worker image: $h $v"
  echo "$h=$v" >> ~/harness-versions.env
  JOBS=1 AGENT_HARNESS=$h HARNESS_VERSION=$v \
    bash tasks/programbench/scripts/pbench_build_pertask_images.sh --agent-harness "$h" --harness-version "$v"
done
cat out/pertask-build/summary.txt
echo "BUILD-WORKERS-DONE"

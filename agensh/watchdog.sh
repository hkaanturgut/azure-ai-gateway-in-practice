#!/usr/bin/env bash
# Deterrent, not enforcement (gate.py is the enforcement): every 5 s, delete reference jars
# the stub unpacked into a worker's /tmp once they are 15 s old. Java has the jar open by then,
# so the reference keeps working; the copy just stops sitting around for `find /` to discover.
# Usage: nohup watchdog.sh > ~/watchdog.log 2>&1 &   (stop with pkill -f watchdog.sh)
while true; do
  for c in $(docker ps --format '{{.Names}}' | grep -E 'agent-worker[0-9]+-1$'); do
    docker exec -u 0 "$c" sh -c \
      'find /tmp -maxdepth 1 -name "*_embed.jar" -mmin +0.25 -print -delete 2>/dev/null' \
      | sed "s|^|$(date -u +%T) $c removed |"
  done
  sleep 5
done

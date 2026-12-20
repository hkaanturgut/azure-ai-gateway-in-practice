#!/usr/bin/env bash
# One-time Agensh host setup on the VM (REPRODUCE.md §2 and §3.3). Run as azureuser.
#   bash agensh/host-setup.sh            # logs to ~/agensh-host-setup.log
set -euo pipefail
cd /opt/agensh

echo "== systemd slice + reboot guard"
sudo cp tasks/programbench/docker/pbench.slice /etc/systemd/system/
sed "s|/path/to/agensh|$PWD|g" tasks/programbench/docker/pbench_reboot_guard.service \
  | sudo tee /etc/systemd/system/pbench-reboot-guard.service >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable pbench-reboot-guard.service
systemctl show -p TasksMax pbench.slice
systemctl is-enabled pbench-reboot-guard.service

echo "== ProgramBench (pinned commit from REPRODUCE.md §3.1)"
if [ ! -d /opt/programbench ]; then
  sudo git clone -q https://github.com/facebookresearch/ProgramBench.git /opt/programbench
  sudo chown -R "$USER:$USER" /opt/programbench
  git -C /opt/programbench checkout -q 27f02157c785f8da3647aa6dbbe6b9137f99f10e
fi
uv sync --project /opt/programbench --frozen -q

echo "== shared images"
sudo docker build -q -f core/agent/Dockerfile.base       -t agensh-agent-base:pbench    core/agent/
sudo docker build -q -f core/mini-router/Dockerfile      -t agensh-mini-router:local    core/mini-router/
sudo docker build -q -f core/board-service/Dockerfile    -t agensh-board:local          core/board-service/
sudo docker build -q -f core/secret-service/Dockerfile   -t agensh-secret-service:local core/
sudo docker build -q -f core/docker/bootstrap/Dockerfile -t agensh-bootstrap:local      core/docker/bootstrap/
sudo docker images --format '{{.Repository}}:{{.Tag}}  {{.Size}}' | grep agensh
echo "HOST-SETUP-DONE"

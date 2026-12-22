"""Open an Entra ID SSH session to the VM with local forwards for the demo UIs.

    uv run tools/tunnel.py                 # forwards only (keeps running; Ctrl-C to close)
    uv run tools/tunnel.py --shell         # interactive shell + forwards
    uv run tools/tunnel.py --update-ip     # your public IP changed: update the NSG rule first

Forwards (Mac -> VM loopback; ports come from each run's Agensh profile):
    solo          Gitea localhost:24560   Mattermost localhost:24562
    team-codex    Gitea localhost:24960   Mattermost localhost:24962
    team-copilot  Gitea localhost:25360   Mattermost localhost:25362
    codex-1       Gitea localhost:25760   Mattermost localhost:25762
    codex-2       Gitea localhost:26160   Mattermost localhost:26162
    codex-4       Gitea localhost:26560   Mattermost localhost:26562
    codex-8       Gitea localhost:26960   Mattermost localhost:26962
    dashboard     localhost:8080

    uv run tools/tunnel.py --key ~/.ssh/agt_vm_ed25519   # break-glass key instead of Entra

Login is `az ssh vm` with your Entra account (Virtual Machine Administrator Login role); no
passwords and no stored keys. Port 22 is open to your IP only.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.request

SUB = os.environ.get("AZURE_SUBSCRIPTION_ID", "fc4b39c5-adad-4de0-a91a-06dd08aa2e8f")
RG = "rg-agt-agent-teams"
VM = "vm-agt-agents"
NSG = "nsg-agt-agents"
FORWARDS = {p: p for p in (24560, 24562, 24960, 24962, 25360, 25362,
                             25760, 25762, 26160, 26162, 26560, 26562, 26960, 26962, 8080)}


def az(*args: str) -> str:
    r = subprocess.run(["az", *args, "--subscription", SUB, "--only-show-errors", "-o", "tsv"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(r.stderr.strip())
    return r.stdout.strip()


def update_ip() -> None:
    ip = urllib.request.urlopen("https://api.ipify.org", timeout=10).read().decode().strip()
    az("network", "nsg", "rule", "update", "-g", RG, "--nsg-name", NSG, "-n", "allow-ssh-owner",
       "--source-address-prefixes", f"{ip}/32", "--query", "name")
    print(f"NSG allow-ssh-owner -> {ip}/32")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shell", action="store_true")
    ap.add_argument("--update-ip", action="store_true")
    ap.add_argument("--key", help="use this SSH key as azureuser instead of Entra")
    a = ap.parse_args()
    if a.update_ip:
        update_ip()

    ssh_opts = ["-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=30"]
    for local, remote in FORWARDS.items():
        ssh_opts += ["-L", f"{local}:127.0.0.1:{remote}"]
    if not a.shell:
        ssh_opts += ["-N"]
    print("Forwards: " + ", ".join(f"localhost:{p}" for p in FORWARDS))
    if a.key:
        ip = az("vm", "show", "-d", "-g", RG, "-n", VM, "--query", "publicIps")
        os.execvp("ssh", ["ssh", "-i", os.path.expanduser(a.key), *ssh_opts, f"azureuser@{ip}"])
    cmd = ["az", "ssh", "vm", "-g", RG, "-n", VM, "--subscription", SUB, "--", *ssh_opts]
    os.execvp("az", cmd)


if __name__ == "__main__":
    main()

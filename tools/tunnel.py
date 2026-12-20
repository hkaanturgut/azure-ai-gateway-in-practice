"""Open an Entra ID SSH session to the VM with local forwards for the demo UIs.

    uv run tools/tunnel.py                 # forwards only (keeps running; Ctrl-C to close)
    uv run tools/tunnel.py --shell         # interactive shell + forwards
    uv run tools/tunnel.py --update-ip     # your public IP changed: update the NSG rule first

Forwards (Mac -> VM loopback), set per run by tools/vm.py:
    localhost:3000  Gitea        localhost:8065  Mattermost      localhost:8080  dashboard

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
FORWARDS = {3000: 3000, 8065: 8065, 8080: 8080}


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
    a = ap.parse_args()
    if a.update_ip:
        update_ip()

    ssh_opts = ["-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=30"]
    for local, remote in FORWARDS.items():
        ssh_opts += ["-L", f"{local}:127.0.0.1:{remote}"]
    if not a.shell:
        ssh_opts += ["-N"]
    print("Forwards: " + ", ".join(f"localhost:{p}" for p in FORWARDS))
    cmd = ["az", "ssh", "vm", "-g", RG, "-n", VM, "--subscription", SUB, "--", *ssh_opts]
    os.execvp("az", cmd)


if __name__ == "__main__":
    main()

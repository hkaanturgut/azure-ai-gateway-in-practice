#!/usr/bin/env bash
# Install the `aigateway` Azure CLI extension.
# Downloads the official installer to a temp dir first so you can read it before it runs.
set -euo pipefail
tmp="$(mktemp -d)"
curl -fsSL https://aka.ms/aigateway-cli-install -o "$tmp/install.sh"
echo "Installer saved to $tmp/install.sh ($(shasum -a 256 "$tmp/install.sh" | cut -c1-16)…)"
read -r -p "Run it? [y/N] " ok
[ "$ok" = "y" ] || exit 0
sh "$tmp/install.sh"
az version --query '"azure-cli"' -o tsv   # needs 2.75.0+
az aigateway version

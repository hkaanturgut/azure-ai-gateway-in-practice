#!/usr/bin/env bash
# Shared settings. Every az call passes --subscription explicitly; nothing changes your az defaults.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ -f "$ROOT/.env" ] || { echo "Copy .env.example to .env and fill it in." >&2; exit 1; }
# shellcheck disable=SC1091
set -a; source "$ROOT/.env"; set +a

: "${AZURE_SUBSCRIPTION_ID:?set in .env}"
: "${RESOURCE_GROUP:?set in .env}"
: "${GATEWAY_NAME:?set in .env}"
: "${GATEWAY_LOCATION:=eastus2}"
: "${KEY_NAME:=demo-app}"

SUB=(--subscription "$AZURE_SUBSCRIPTION_ID")
GW=(--gateway-name "$GATEWAY_NAME" --resource-group "$RESOURCE_GROUP" "${SUB[@]}")
SECRETS="$ROOT/.secrets"
EVIDENCE="$ROOT/docs/evidence"
mkdir -p "$SECRETS" "$EVIDENCE"
chmod 700 "$SECRETS"

step() { printf '\n\033[1;36m▶ %s\033[0m\n' "$*"; }
# Save command output as evidence for the blog post (secrets never go through here).
evidence() { local f="$EVIDENCE/$1"; shift; "$@" | tee "$f"; }

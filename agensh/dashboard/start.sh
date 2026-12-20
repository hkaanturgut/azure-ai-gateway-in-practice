#!/usr/bin/env bash
# (Re)start the dashboard on the VM: 127.0.0.1:8080. Usage: start.sh <ws-customer-id> <vm-identity-client-id>
pkill -f "uv run $HOME/dashboard/app.py" || true
pkill -f "dashboard/app.py" || true
sleep 1
WS_CUSTOMER_ID="$1" AZURE_CLIENT_ID="$2" nohup uv run "$HOME/dashboard/app.py" > "$HOME/dashboard.log" 2>&1 < /dev/null &
echo "started pid $!"

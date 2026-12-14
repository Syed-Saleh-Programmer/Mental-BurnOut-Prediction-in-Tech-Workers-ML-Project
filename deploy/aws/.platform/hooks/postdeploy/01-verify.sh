#!/bin/bash
set -euo pipefail

# Check the browser-facing port, including the Nginx to PHP route.
for attempt in {1..30}; do
    if curl --fail --silent --max-time 4 http://127.0.0.1/api/health | grep -q '"status":"ready"'; then
        echo "Workwell is ready."
        exit 0
    fi
    sleep 2
done
echo "Workwell failed its post-deployment health check." >&2
exit 1

#!/usr/bin/env bash
set -euo pipefail
test -s receipt.json || { echo 'Run the cloud job first.'; exit 1; }
if test -s preview.pid && kill -0 "$(cat preview.pid)" 2>/dev/null; then
  echo 'Preview already running'
  exit 1
fi
bash deployment/preview.sh > preview.log 2>&1 &
service=$!
echo "$service" > preview.pid
for t in {1..120}; do
  kill -0 "$service" 2>/dev/null || { tail -n 10 preview.log; exit 1; }
  if curl -fsS http://127.0.0.1:8080/api/health 2>/dev/null | grep -q '"replay":true'; then
    python3 deployment/demo.py
    exit 0
  fi
  sleep 1
done
echo 'Check preview.log and run bash deployment/stop.sh'
exit 1

#!/usr/bin/env bash
set -eu
if ! test -s preview.pid; then echo 'No tracked preview'; exit 0; fi
service=$(cat preview.pid)
[[ "$service" =~ ^[1-9][0-9]*$ ]] || exit 2
if kill -0 "$service" 2>/dev/null; then
  ps -p "$service" -o args= | grep -q -- 'uvicorn backend.api:app --host 127.0.0.1 --port 8080' || { echo 'Not the expected preview process'; exit 2; }
  kill -TERM "$service"
fi
rm -- preview.pid
echo 'Preview stopped. Save evidence before ending the temporary Academy lab.'

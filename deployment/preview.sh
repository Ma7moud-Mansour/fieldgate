#!/usr/bin/env bash
set -eu
source /tmp/fg-venv-$USER/bin/activate
export PATH="$PWD/tools/bin:$PATH"
uv pip install --quiet $(grep -E '^(fastapi|uvicorn)==' requirements.txt)
export FIELDGATE_REPLAY=1 AWS_REGION=us-east-1
exec python -m uvicorn backend.api:app --host 127.0.0.1 --port 8080

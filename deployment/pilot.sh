#!/usr/bin/env bash
# Optional four-example smoke test with the large model and v3 in a prepared session.
set -euo pipefail
test "${ACADEMY_SANDBOX:-}" = yes || exit 2
base=$1
test -x "$base/bin/ollama" && test -x "$base/env/bin/python" || exit 2
source "$base/env/bin/activate"
export OLLAMA_MODELS="$base/models" OLLAMA_HOST="127.0.0.1:11439" OLLAMA_URL=http://127.0.0.1:11439
export AWS_REGION=us-east-1 FIELDGATE_PROMPT=bounded-v3 MODEL=qwen3:4b
export PATH="$base/bin:$PATH"
date -u
df -h /tmp
free -m
ollama serve > pilot-ollama.log 2>&1 &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
for i in {1..25}; do
 if curl -fsS "$OLLAMA_URL/api/version" 2>/dev/null; then break; fi
 sleep 1
done
echo
ollama pull "$MODEL" > pilot-pull.log 2>&1 || { tail -c 250 pilot-pull.log; exit 1; }
ollama list
python -m backend.dataset
python -m uvicorn backend.api:app --port 8080 --host 127.0.0.1 > pilot-api.log 2>&1 &
web=$!
trap 'kill "$web" "$server" 2>/dev/null || true' EXIT
for i in {1..30}; do
  if curl -fsS http://127.0.0.1:8080/api/health 2>/dev/null; then break; fi
  sleep 1
done
echo
python -u -m deployment.pilot | tee pilot.log
date -u

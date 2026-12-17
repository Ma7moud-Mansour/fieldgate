#!/usr/bin/env bash
set -euo pipefail
test "${ACADEMY_SANDBOX:-}" = yes || exit 2
base=$(mktemp -d /tmp/fieldgate.XXXXXXXX)
export UV_PYTHON_INSTALL_DIR="$base/python" UV_NO_CACHE=1
export OLLAMA_MODELS="$base/models" OLLAMA_HOST="127.0.0.1:11439" OLLAMA_URL=http://127.0.0.1:11439
export AWS_REGION=us-east-1 FIELDGATE_PROMPT=bounded-v2 MODEL=qwen3:0.6b
export PATH="$base/tools/bin:$base/bin:$PATH"
date -u
echo "Live inference workspace $base"
command -v uv >/dev/null || python3 -m pip install -q --target "$base/tools" uv
uv venv --python 3.12 "$base/env"
source "$base/env/bin/activate"
uv pip install -q $(grep -E '^(checkov|bc-python-hcl2|pydantic|httpx|psutil|fastapi|uvicorn|boto3)==' requirements.txt) zstandard
echo "Loading Ollama for Linux CPU"
curl -fsSL --retry 2 https://ollama.com/download/ollama-linux-amd64.tar.zst | python deployment/cpu.py "$base"
ollama serve > ollama.log 2>&1 &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
for i in {1..30}; do
  if curl -fsS "$OLLAMA_URL/api/version" 2>/dev/null; then break; fi
  sleep 1
done
echo
ollama pull "$MODEL" > pull.log 2>&1 || { tail -c 300 pull.log; exit 1; }
ollama list
python -m backend.dataset
python -m deployment.sync
python -m uvicorn backend.api:app --port 8080 --host 127.0.0.1 > web.log 2>&1 &
web=$!
trap 'kill "$web" "$server" 2>/dev/null || true' EXIT
for i in {1..30}; do
  if curl -fsS http://127.0.0.1:8080/api/health 2>/dev/null; then break; fi
  sleep 1
done
echo
python -u -m deployment.live | tee live.log
date -u

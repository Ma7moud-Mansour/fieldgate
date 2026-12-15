#!/usr/bin/env bash
set -euo pipefail
test "${ACADEMY_SANDBOX:-}" = yes || exit 2
export UV_CACHE_DIR=/tmp/fg-cache-$USER UV_NO_CACHE=1
export UV_PYTHON_INSTALL_DIR=/tmp/fg-python-$USER
export PATH="$PWD/tools/bin:$PATH"
command -v uv >/dev/null || python3 -m pip install --quiet --target "$PWD/tools" uv
uv venv --python 3.12 /tmp/fg-venv-$USER --allow-existing
source /tmp/fg-venv-$USER/bin/activate
uv pip install --quiet $(grep -E '^(checkov|bc-python-hcl2|boto3|pydantic|httpx|psutil)==' requirements.txt)
python -m deployment.cloud 2>&1 | tee session.log

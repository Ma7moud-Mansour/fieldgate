"""Cross-platform entry point. Run with Python 3.12 at the repository root."""

import os
import subprocess
import sys
import venv
from pathlib import Path

root = Path(__file__).resolve().parents[1]
os.chdir(root)
win = os.name == "nt"
env = root / ".venv"
exe = env / ("Scripts/python.exe" if win else "bin/python")
action = sys.argv[1] if len(sys.argv) > 1 else "help"
extra = sys.argv[2:]


def execute(*args):
    subprocess.run([str(exe), *args], check=True)


if action == "install":
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("Use Python 3.12")
    if not exe.exists():
        venv.create(env, with_pip=True)
    if not (exe.parent / ("uv.exe" if win else "uv")).exists():
        execute("-m", "pip", "install", "uv==0.13.15")
    execute(
        "-m", "uv", "pip", "install", "--python", str(exe), "-r", "requirements.txt"
    )
    execute("-m", "uv", "pip", "check", "--python", str(exe))
elif action in ("app", "backend", "frontend"):
    execute("-m", "uvicorn", "backend.api:app", "--host", "127.0.0.1", "--port", "8489")
elif action == "prepare":
    execute("-m", "backend.dataset")
elif action == "test":
    execute(
        "-m",
        "pytest",
        "-q",
        "--cov=backend",
        "--cov=deployment.cloud",
        "--cov-report=term-missing",
    )
elif action == "experiment":
    execute("-m", "backend.run", *extra)
elif action in ("charts", "challenge", "review", "verify"):
    execute(action + ".py", *extra)
elif action == "deploy":
    execute("-m", "deployment.live_bundle")
    execute("-m", "deployment.bundle", *(extra or ["370510ed5cc1"]))
else:
    raise SystemExit(
        "Choose install, prepare, app, backend, frontend, test, experiment, charts, challenge, review, verify or deploy."
    )

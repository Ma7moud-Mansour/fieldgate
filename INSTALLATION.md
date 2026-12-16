# Installation and operation

Use the complete source archive, Python 3.12 with venv and pip, and a browser. The first install needs internet access for Python packages. The model is needed only for live B, C and D. Use a single server process and a trusted local machine. Do not point the inference URL at a third party or upload private HCL.

## Windows PowerShell

```powershell
py -3.12 scripts/fieldgate.py install
py -3.12 scripts/fieldgate.py verify
ollama list
py -3.12 scripts/fieldgate.py app
```

## Linux

```bash
python3.12 scripts/fieldgate.py install
python3.12 scripts/fieldgate.py verify
ollama list
python3.12 scripts/fieldgate.py app
```

The installer creates `.venv` and uses uv 0.13.15 with the pinned direct dependencies. Install [Ollama](https://ollama.com/download) separately for live inference. Start the desktop service or run `ollama serve` in another terminal if it is stopped. Only if the tag is missing, run `ollama pull qwen3:4b`. Verify the model identity before comparing scores. The experiment used Q4_K_M, digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`. A tag can change. Run `ollama run qwen3:4b "Reply OK"` before the presentation if a cold start is slow.

Open http://127.0.0.1:8489 and http://127.0.0.1:8489/docs. Check `Invoke-RestMethod http://127.0.0.1:8489/api/health` in another PowerShell tab or `curl -fsS http://127.0.0.1:8489/api/health` on Linux. Live inference requires `available=true`. Stop with Ctrl+C and repeat the app command to restart. The server logs requests to its terminal. Use `*> server.log` in PowerShell or `>server.log 2>&1` in bash to save logs locally.

## Launcher actions

Use `py -3.12 scripts/fieldgate.py ACTION` or `python3.12 scripts/fieldgate.py ACTION` from the source root.

| Action | Purpose |
|---|---|
| install | Create or reuse the environment and check dependency compatibility |
| prepare | Rebuild the original synthetic data and manifests, replacing generated copies |
| app, backend, frontend | Each starts the same FastAPI process serving UI and API. Run only one. |
| test | Execute pytest with statement coverage |
| experiment --partition development --limit 4 --seed 489 | Run a four-case live pilot |
| experiment --methods ABCD --seed 489 | Evaluate 100 cases in a new run directory |
| verify | Recompute archived metrics and check cloud pairing offline |
| charts | Rebuild published plots and architecture from the fixed run IDs |
| challenge | Regenerate controlled gate failures |
| review | Create the blinded worksheet only if absent |
| deploy | Build fieldgate-live.zip and fieldgate.zip for manual Academy upload |

## Configuration and recovery

The example environment file documents shell variables. Set them before starting the process. For example, `$env:TEMPERATURE='0'` in PowerShell or `export TEMPERATURE=0` in bash. The application reads process variables directly. `FIELDGATE_PROMPT` defaults to `bounded-v3`. `MODEL` selects the tag, `OLLAMA_URL` defaults to http://127.0.0.1:11434 and `RUN_DIR` points at persisted history. Keep defaults to display archived runs. `FIELDGATE_REPLAY` is reserved for the cloud package.

If import errors mention HCL, create a clean copy of the source ZIP and rerun install. The required parser is bc-python-hcl2. Other packages exporting the same hcl2 module can interfere. For port conflicts, stop the prior Fieldgate process in its own terminal. Reopen the original archive if a digest changes unexpectedly. Changing input data invalidates the archived experiment.

## Optional container

`docker compose up --build` builds the single service. `docker compose down` stops it and preserves the named results volume. The optional recipe expects Ollama to be reachable securely at host.docker.internal from the container. A loopback-only host may prevent that connection. Use the native launcher in that case. Docker was unavailable for verification. The Academy job uses Python directly.

## Running alongside another copy

Use `.venv\Scripts\python.exe -m uvicorn backend.api:app --host 127.0.0.1 --port 8490` in PowerShell or `.venv/bin/python -m uvicorn backend.api:app --host 127.0.0.1 --port 8490` on Linux. Open http://127.0.0.1:8490/#3 to see the additional comparisons.

For optional container replay set `FIELDGATE_REPLAY=1` before Compose starts. The Docker image now includes deployment modules and creates the original v1 response map from archived results at build time. Use a fresh results volume for populated history. The replay smoke test copies the equivalent file layout and runs the actual API with the archived replies. Docker itself was unavailable. The native launcher is the tested demonstration route.

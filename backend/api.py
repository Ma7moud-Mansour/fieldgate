import json, uuid, os
from pathlib import Path
from threading import Lock
from typing import Literal
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import httpx, psutil
from .engine import analyze
from .rules import rules_only
from .model import DEFAULT_MODEL, PROMPT
from .dataset import load, DATA
from .run import ROOT, run

app = FastAPI(title="Fieldgate", version="1.0")
replay = os.getenv("FIELDGATE_REPLAY") == "1"
if replay:
    from deployment.cloud import Recorded

    recorded = json.loads(Path("answers.json").read_bytes())
    if (
        recorded["dataset"]
        != json.loads((DATA / "manifests/dataset_manifest.json").read_bytes())["sha256"]
    ):
        raise ValueError("Replay dataset mismatch")
jobs = {}
busy = Lock()


def history():
    return sorted(
        [json.loads(p.read_bytes()) for p in ROOT.glob("*/run.json")],
        key=lambda x: x["started"],
        reverse=True,
    )


class Input(BaseModel):
    text: str = Field(min_length=1, max_length=6000)
    method: Literal["A", "B", "C", "D", "R"] = "D"
    cidr: str | None = Field(default=None, max_length=21)


class Batch(BaseModel):
    partition: Literal["development", "evaluation"] = "evaluation"
    methods: str = Field(default="ABCD", pattern="^[ABCD]{1,4}$")
    limit: int = Field(default=100, ge=1, le=100)
    seed: int = Field(default=489, ge=0, le=99999)


@app.get("/api/health")
def health():
    model = (
        os.getenv("MODEL", DEFAULT_MODEL)
        if not replay
        else next(iter(recorded["answers"].values()))["C"]["model"]
    )
    try:
        available = any(
            m["name"] == model
            for m in httpx.get(
                os.getenv("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/tags",
                timeout=2,
                trust_env=False,
            ).json()["models"]
        )
    except Exception:
        available = False
    return dict(
        status="ok",
        replay=replay,
        model=model,
        prompt=PROMPT
        if not replay
        else next(iter(recorded["answers"].values()))["C"]["prompt_version"],
        available=available,
        rss=round(psutil.Process().memory_info().rss / 2**20, 1),
    )


@app.get("/api/state")
def state():
    evidence = Path("receipt.json" if replay else "evidence/receipt.json")
    return dict(
        cases=load(),
        comparison={
            k: json.loads(p.read_bytes())
            for k in ("summary", "followup")
            if (p := Path("experiments/context") / (k + ".json")).is_file()
        },
        supplemental=[]
        if replay
        else [
            case
            for p in sorted((DATA / "supplemental").glob("*.json"))
            for case in json.loads(p.read_bytes())
        ],
        runs=history(),
        manifest=json.loads((DATA / "manifests/dataset_manifest.json").read_bytes()),
        cloud=json.loads(evidence.read_bytes()) if evidence.exists() else None,
    )


@app.post("/api/analyze")
def inspect(request: Input):
    try:
        if request.method == "R":
            return rules_only(request.text, request.cidr)
        if replay and request.method != "A":
            case = next(
                (
                    c
                    for c in load()
                    if c["configuration"].strip() == request.text.strip()
                    and c["approved_admin_cidr"] == (request.cidr or None)
                    and c["sample_id"] in recorded["answers"]
                ),
                None,
            )
            if not case:
                raise HTTPException(
                    422,
                    "Cloud replay requires an unmodified evaluation case. Choose A for custom input.",
                )
            return analyze(
                case["configuration"],
                case["approved_admin_cidr"],
                request.method,
                recorded["seed"],
                Recorded(recorded["answers"][case["sample_id"]], request.method),
            )[request.method]
        return analyze(request.text, request.cidr, request.method)[request.method]
    except (ValueError, TypeError, IndexError, KeyError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/runs", status_code=202)
def submit(req: Batch, bg: BackgroundTasks):
    if len(set(req.methods)) != len(req.methods):
        raise HTTPException(422, "Duplicate approach")
    if replay and (req.partition != "evaluation" or req.seed != recorded["seed"]):
        raise HTTPException(
            422, "Cloud replay uses evaluation and the archived seed only."
        )
    if not busy.acquire(blocking=False):
        raise HTTPException(409, "Experiment already running")
    rid = uuid.uuid4().hex[:12]
    job = jobs[rid] = dict(
        id=rid,
        status="running",
        done=0,
        total=min(req.limit, 20 if req.partition == "development" else 100),
    )

    def work():
        try:
            run(
                **req.model_dump(),
                replay=(
                    lambda c: Recorded(recorded["answers"][c["sample_id"]], req.methods)
                )
                if replay
                else None,
                run_id=rid,
                progress=lambda i, n: job.update(done=i),
            )
            job.update(status="complete")
        except Exception as e:
            job.update(status="interrupted", error=type(e).__name__)
        finally:
            busy.release()

    bg.add_task(work)
    return job


@app.get("/api/jobs/{rid}")
def job(rid: str):
    if rid not in jobs:
        raise HTTPException(404, "Job unavailable. Inspect saved runs.")
    return jobs[rid]


@app.get("/api/runs/{rid}/{asset}")
def result(rid: str, asset: Literal["run.json", "comparison.csv", "rows.jsonl"]):
    if rid not in [r["id"] for r in history()]:
        raise HTTPException(404, "Unknown run")
    p = ROOT / rid / asset
    if not p.exists():
        raise HTTPException(404, "Artifact unavailable")
    return FileResponse(p, filename=rid + "-" + asset)


app.mount("/", StaticFiles(directory="frontend", html=True), name="ui")

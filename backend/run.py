import argparse, json, time, uuid, platform, os, csv, sys
from importlib.metadata import version
from pathlib import Path
from datetime import datetime, timezone
import psutil
from .dataset import load, DATA
from .engine import analyze, Ollama
from .metrics import summarize

ROOT = Path(os.getenv("RUN_DIR", "experiments/results"))


def now():
    return datetime.now(timezone.utc).isoformat()


def save(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_bytes(json.dumps(obj, ensure_ascii=False).encode())
    temp.replace(path)


def run(
    partition="evaluation",
    methods="ABCD",
    limit=100,
    seed=489,
    progress=lambda *x: None,
    run_id=None,
    replay=None,
):
    cases = [c for c in load() if c["dataset_partition"] == partition][:limit]
    rid = run_id or uuid.uuid4().hex[:12]
    folder = ROOT / rid
    folder.mkdir(parents=True)
    p = psutil.Process()
    start = time.perf_counter()
    cpu = sum(p.cpu_times()[:2])
    model = Ollama()
    meta = dict(
        id=rid,
        started=now(),
        status="running",
        methods=methods,
        seed=seed,
        partition=partition,
        total=len(cases),
        dataset=json.loads((DATA / "manifests/dataset_manifest.json").read_bytes()),
        region=os.getenv("AWS_REGION"),
        execution="AWS replay"
        if replay
        else (
            "AWS live"
            if "CloudShell" in os.getenv("AWS_EXECUTION_ENV", "")
            else "Local"
        ),
        model=model.model if not replay else "Recorded responses",
        prompt=model.version if not replay else "Recorded prompts",
        os=platform.platform(),
        logical_cpus=os.cpu_count(),
        memory_mb=round(psutil.virtual_memory().total / 2**20),
        python=sys.version.split()[0],
        versions={
            k: version(k)
            for k in ["checkov", "bc-python-hcl2", "psutil", "pydantic", "httpx"]
        },
        cost_usd=None,
    )
    save(folder / "run.json", meta)
    rows = []
    try:
        with (folder / "rows.jsonl").open("w", encoding="utf8") as out:
            for i, c in enumerate(cases):
                provider = replay(c) if replay else model
                results = analyze(
                    c["configuration"],
                    c["approved_admin_cidr"],
                    methods,
                    seed,
                    provider,
                )
                for m, val in results.items():
                    row = dict(
                        id=c["sample_id"],
                        label=c["expected_label"],
                        expected=c["expected_decision"],
                        category=c["category"],
                        method=m,
                        **val,
                    )
                    if (val["original"]["resource"], val["original"]["policy"]) != (
                        c["resource"],
                        c["expected_policy"],
                    ):
                        raise ValueError("pair mismatch")
                    rows.append(row)
                    out.write(json.dumps(row, ensure_ascii=False) + "\n")
                out.flush()
                progress(i + 1, len(cases))
        stats = summarize(rows)
        with (folder / "comparison.csv").open("w", newline="") as f:
            w = csv.DictWriter(
                f,
                fieldnames=["method"]
                + sorted(set().union(*(x.keys() for x in stats.values()))),
            )
            w.writeheader()
            for m, x in stats.items():
                w.writerow(dict(method=m, **x))
        meta.update(status="complete", metrics=stats)
    except BaseException as err:
        meta.update(status="interrupted", error=type(err).__name__)
        raise
    finally:
        meta.update(
            finished=now(),
            wall_s=time.perf_counter() - start,
            cpu_s=sum(p.cpu_times()[:2]) - cpu,
            rss_mb=p.memory_info().rss / 2**20,
        )
        save(folder / "run.json", meta)
        model.client.close()
    return meta


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--methods", default="ABCD")
    parser.add_argument(
        "--partition", default="evaluation", choices=["development", "evaluation"]
    )
    parser.add_argument("--seed", type=int, default=489)
    a = parser.parse_args()
    print(
        json.dumps(
            run(**vars(a), progress=lambda i, n: print(i, n, flush=True)), indent=1
        )
    )

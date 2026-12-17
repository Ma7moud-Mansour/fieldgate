"""Run a genuine live cloud comparison through the API. No stored responses."""

import os, json, time, zipfile, hashlib
from pathlib import Path
import httpx


def main():
    if os.getenv("ACADEMY_SANDBOX") != "yes" or "CloudShell" not in os.getenv(
        "AWS_EXECUTION_ENV", ""
    ):
        raise SystemExit("Authorized Academy CloudShell only")
    api = httpx.Client(base_url="http://127.0.0.1:8080", timeout=120, trust_env=False)
    health = api.get("/api/health").raise_for_status().json()
    assert health["available"] and not health["replay"]
    print(
        "AWS CloudShell",
        os.environ["AWS_REGION"],
        "live",
        health["model"],
        "web",
        api.get("/").status_code,
    )
    cases = api.get("/api/state").json()["cases"]
    for i in ["TF-216e8e0", "TF-03b2bfc", "TF-6ea3c1f", "TF-c4e373d"]:
        case = next(c for c in cases if c["sample_id"] == i)
        resp = (
            api.post(
                "/api/analyze",
                json=dict(
                    text=case["configuration"],
                    method="D",
                    cidr=case["approved_admin_cidr"],
                ),
            )
            .raise_for_status()
            .json()
        )
        assert not resp["usage"].get("recorded")
        print(
            i,
            resp["decision"],
            resp["usage"]["output_tokens"],
            "new tokens",
            resp["usage"]["errors"],
        )
        if resp["decision"] == "PROCESSING_ERROR":
            raise RuntimeError(
                "No live response. Inspect ollama.log before starting a batch."
            )
    rid = (
        api.post(
            "/api/runs",
            json=dict(methods="ABCD", partition="evaluation", seed=489, limit=100),
        )
        .raise_for_status()
        .json()["id"]
    )
    print("Started", rid)
    previous = -1
    while True:
        r = api.get("/api/jobs/" + rid).raise_for_status().json()
        if r["done"] // 10 != previous:
            print("Completed", r["done"], "of", r["total"])
            previous = r["done"] // 10
        if r["status"] == "complete":
            break
        if r["status"] != "running":
            raise RuntimeError(str(r))
        time.sleep(2)
    folder = Path("experiments/results") / rid
    if os.getenv("FG_DATA_STACK"):
        from deployment.sync import sync

        sync(folder)
    meta = json.loads((folder / "run.json").read_bytes())
    print(
        "Run",
        rid,
        meta["execution"],
        meta["started"],
        round(meta["wall_s"], 3),
        "seconds",
    )
    for method, v in meta["metrics"].items():
        print(
            method,
            "F1",
            v["f1"],
            "verified",
            v.get("verified"),
            "errors",
            v["errors"],
            "generated tokens",
            v.get("output_tokens"),
        )
    with zipfile.ZipFile("live-results.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in folder.glob("*"):
            z.write(f)
        z.write("live.log")
    print("SHA256", hashlib.sha256(Path("live-results.zip").read_bytes()).hexdigest())
    print(Path("live-results.zip").resolve())


if __name__ == "__main__":
    main()

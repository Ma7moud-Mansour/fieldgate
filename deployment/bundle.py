"""Build an allowlisted archive of synthetic inputs and real local inference only."""

import json, zipfile, sys
from pathlib import Path
from backend.dataset import load, sha
from backend.run import ROOT


def bundle(rid):
    folder = ROOT / rid
    meta = json.loads((folder / "run.json").read_bytes())
    assert (
        meta["status"] == "complete"
        and meta["total"] == 100
        and meta["methods"] == "ABCD"
    )
    answers = {}
    for line in (folder / "rows.jsonl").read_bytes().splitlines():
        row = json.loads(line)
        if row["method"] in ("B", "C"):
            answers.setdefault(row["id"], {})[row["method"]] = row["usage"]
    assert len(answers) == 100
    load()
    with zipfile.ZipFile("fieldgate.zip", "w", compression=zipfile.ZIP_DEFLATED) as z:
        for p in [
            *Path("backend").glob("*.py"),
            *Path("frontend").glob("*"),
            Path("deployment/preview.sh"),
            Path("deployment/start.sh"),
            Path("deployment/stop.sh"),
            *Path("deployment").glob("*.py"),
            Path("deployment/cloud.sh"),
            Path("data/raw/modules.json"),
            Path("requirements.txt"),
        ]:
            z.writestr(
                str(p).replace("\\", "/"), p.read_bytes().replace(b"\r\n", b"\n")
            )
        z.writestr(
            "answers.json",
            json.dumps(
                dict(
                    id=rid,
                    seed=meta["seed"],
                    dataset=meta["dataset"]["sha256"],
                    answers=answers,
                )
            ),
        )
    print(sha(Path("fieldgate.zip").read_bytes()))


if __name__ == "__main__":
    bundle(sys.argv[1])

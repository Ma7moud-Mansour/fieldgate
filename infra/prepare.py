"""Create deterministic inputs and a source-only worker zip, offline."""

import gzip
import json
import zipfile
from pathlib import Path

from infra.archives import summaries
from infra.worker import digest, process


def prepare(dest):
    dest = Path(dest)
    manifest = {}

    def store(key, data):
        path = dest / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    for name in ("raw/modules.json", "processed/cases.json"):
        data = Path("data", name).read_bytes()
        store(name, data)
        manifest[name] = digest(data)
    expected = {}
    for p in summaries():
        run = json.loads(p.read_bytes())
        if (
            run["status"] != "complete"
            or run["total"] != 100
            or run["methods"] != "ABCD"
        ):
            continue
        rid = p.parent.name
        key = "processed/" + rid + ".jsonl.gz"
        data = gzip.compress((p.parent / "rows.jsonl").read_bytes(), mtime=0)
        manifest[key] = digest(data)
        expected[rid] = run["metrics"]
        store(key, data)
    body = json.dumps(manifest, sort_keys=True).encode()
    store("processed/manifest.json", body)
    target = dest / "code/worker.zip"
    target.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(target, "w") as z:
        for name in [
            "backend/__init__.py",
            "backend/metrics.py",
            "infra/__init__.py",
            "infra/worker.py",
            "infra/instance.py",
        ]:
            z.writestr(
                zipfile.ZipInfo(name),
                Path(name).read_bytes().replace(b"\r\n", b"\n"),
                compress_type=zipfile.ZIP_DEFLATED,
            )
    trial = {}
    receipt = process(
        lambda k: trial[k] if k in trial else (dest / k).read_bytes(),
        trial.__setitem__,
        "offline",
        digest(body),
    )
    if json.loads(trial[receipt["key"]])["metrics"] != expected:
        raise ValueError("Historical scores changed")
    (dest / "input.sha").write_text(digest(body), encoding="ascii")
    (dest / "worker.sha").write_text(digest(target.read_bytes()), encoding="ascii")
    return digest(body)


if __name__ == "__main__":
    prepare(".local/fieldgate")

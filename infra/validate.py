"""Compare every cloud score to the independent reference files before reporting."""

import json
import sys
from hashlib import sha256
from pathlib import Path

from infra.archives import summaries


def validate(folder, mode):
    engine = {"batch": "ec2", "ha": "ec2", "task": "fargate", "lambda": "lambda"}[mode]
    paths = list((Path(folder) / engine).glob("*.json"))
    if len(paths) < (2 if mode == "ha" else 1):
        raise ValueError("Missing cloud outputs")
    expected = {}
    for path in summaries():
        meta = json.loads(path.read_bytes())
        if (
            meta["status"] == "complete"
            and meta["total"] == 100
            and meta["methods"] == "ABCD"
        ):
            expected[path.parent.name] = meta["metrics"]
    digest = sha256(
        Path(".local/fieldgate/processed/manifest.json").read_bytes()
    ).hexdigest()
    for path in paths:
        data = json.loads(path.read_bytes())
        h = data["receipt"]
        if (h["engine"], h["job"], h["manifest"], h["rows"], h["runs"]) != (
            engine,
            path.stem,
            digest,
            6000,
            15,
        ):
            raise ValueError("Invalid job identity")
        if len(expected) != 15 or data["metrics"] != expected:
            raise ValueError("Cloud scoring discrepancy")
    print(len(paths), "verified result objects for", engine)


if __name__ == "__main__":
    validate(*sys.argv[1:])

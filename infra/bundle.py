"""Create a small allowlisted CloudShell kit from the project root, without credentials."""

import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from infra.archives import summaries
from infra.prepare import prepare


def build():
    prepare(".local/fieldgate")
    paths = [
        Path(x)
        for x in [
            "backend/__init__.py",
            "backend/metrics.py",
            "deployment/__init__.py",
            "deployment/sync.py",
            "data/raw/modules.json",
            "data/processed/cases.json",
            "CLOUD_LAB.md",
            "diagrams/proposed_lab.png",
            ".dockerignore",
        ]
    ]
    paths.extend(
        x
        for x in Path("infra").iterdir()
        if x.is_file()
        and x.suffix in {".py", ".sh", ".yaml", ".Dockerfile", ".dockerignore"}
    )
    for item in summaries():
        run = json.loads(item.read_bytes())
        if (
            run["status"] == "complete"
            and run["total"] == 100
            and run["methods"] == "ABCD"
        ):
            paths.extend([item, item.parent / "rows.jsonl"])
    file = Path(".local/fieldgate-lab.zip")
    with ZipFile(file, "w", ZIP_DEFLATED) as z:
        for p in sorted(paths):
            b = p.read_bytes()
            z.writestr(
                p.as_posix(),
                b.replace(b"\r\n", b"\n") if p.suffix in (".py", ".sh") else b,
            )
    print(file, file.stat().st_size)


if __name__ == "__main__":
    build()

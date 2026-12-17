"""List frozen runs, or regenerate a selected local run in a separate directory."""

import argparse
import json
import os
import subprocess
import sys

from infra.archives import summaries


def recipes():
    for f in summaries():
        meta = json.loads(f.read_bytes())
        if (
            meta["status"] != "complete"
            or meta["total"] != 100
            or meta["methods"] != "ABCD"
        ):
            continue
        with (f.parent / "rows.jsonl").open(encoding="utf8") as inputs:
            usage = next(
                row["usage"] for row in map(json.loads, inputs) if row["method"] == "B"
            )
        yield meta["id"], (usage["model"], usage["prompt_version"], meta["seed"])


CLOUD = {"bfffeab7b6f3": "deployment/cloud.sh", "c62bc4d7cf26": "deployment/live.sh"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", nargs="?")
    parser.add_argument(
        "--limit", type=int, choices=range(1, 101), metavar="1..100", default=100
    )
    args = parser.parse_args()
    runs = dict(recipes())
    if not args.id:
        for key, config in runs.items():
            print(key, *config, CLOUD.get(key, "local"))
        return
    if args.id not in runs or args.id in CLOUD:
        parser.error(
            "Choose a local ID. For AWS use AWS_DEPLOYMENT.md in an authorized lab."
        )
    model, prompt, seed = runs[args.id]
    env = dict(
        os.environ,
        MODEL=model,
        FIELDGATE_PROMPT=prompt,
        RUN_DIR=".local/repeats/" + args.id,
        OLLAMA_URL="http://127.0.0.1:11434",
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "backend.run",
            "--seed",
            str(seed),
            "--limit",
            str(args.limit),
        ],
        env=env,
        check=True,
    )


if __name__ == "__main__":
    main()

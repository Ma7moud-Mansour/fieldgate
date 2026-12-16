"""Create a blinded review form, or compare a completed copy with provisional labels."""

import csv
import json
import random
import sys
from pathlib import Path

cases = json.loads(Path("data/processed/cases.json").read_bytes())
random.Random(489).shuffle(cases)
labels = {r["sample_id"]: r for r in cases}
fields = [
    "sample_id",
    "configuration",
    "approved_admin_cidr",
    "resource",
    "policy",
    "violation",
    "decision",
    "reviewer",
    "date",
    "rationale",
]
if len(sys.argv) > 1 and sys.argv[1] == "--sample":
    # Select one fixed, reproducible third from each family, preserving the three outcome strata.
    groups = {}
    for c in cases:
        groups.setdefault((c["category"], c["expected_decision"]), []).append(c)
    cases = [
        c for rows in groups.values() for c in rows[: max(1, round(len(rows) / 3))]
    ]
    labels = {c["sample_id"]: c for c in cases}
    random.Random(489).shuffle(cases)
    print("Sample only", len(cases), "of 120")
    sys.argv.remove("--sample")
    target = Path("review/sample.csv")
else:
    target = Path("review/blind.csv")
if len(sys.argv) == 1:
    target.parent.mkdir(exist_ok=True)
    with target.open("x", encoding="utf-8-sig", newline="") as out:
        w = csv.DictWriter(out, fieldnames=fields)
        w.writeheader()
        for case in cases:
            w.writerow({k: case[k] for k in fields[:3]})
    print("Created", target)
else:
    with open(sys.argv[1], encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != len(cases) or {r["sample_id"] for r in rows} != set(labels):
        raise SystemExit("Supply exactly one row for every case.")
    differences = 0
    for r in rows:
        c = labels[r["sample_id"]]
        if not all(r[k].strip() for k in fields[3:]):
            raise SystemExit("Incomplete review at " + r["sample_id"])
        if r["configuration"].strip().replace("\r\n", "\n") != c[
            "configuration"
        ].strip() or r["approved_admin_cidr"] != (c["approved_admin_cidr"] or ""):
            raise SystemExit("Changed input at " + r["sample_id"])
        expected = [
            c["resource"],
            c["expected_policy"],
            str(c["expected_label"]).lower(),
            c["expected_decision"],
        ]
        if [
            r["resource"],
            r["policy"],
            r["violation"].lower(),
            r["decision"],
        ] != expected:
            differences += 1
            print("Review disagreement", r["sample_id"])
    print("Matched", len(cases) - differences, "of", len(cases), "before adjudication")
    sys.exit(1 if differences else 0)

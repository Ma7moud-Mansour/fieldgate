"""Offline evidence checks. No API calls or model needed."""

import json, csv, zipfile
from pathlib import Path
from hashlib import sha256
from backend.metrics import summarize
from compare_repairs import verify as check_repairs
from note_ablation import score as check_notes
from audit_notes import check as check_note_labels


def read(path):
    return json.loads(Path(path).read_bytes())


def check(condition, message):
    if not condition:
        raise ValueError(message)


receipt = read("evidence/receipt.json")
digest = read("data/manifests/dataset_manifest.json")["sha256"]
check(
    sha256(Path("data/processed/cases.json").read_bytes()).hexdigest() == digest,
    "Dataset mismatch",
)
for obj in receipt["objects"]:
    k = obj["key"]
    if k.startswith("results/"):
        check(
            sha256((Path("evidence/experiments") / k).read_bytes()).hexdigest()
            == obj["sha256"],
            k,
        )
runs = {}
for rid in """370510ed5cc1 88b9f996a6c9 d684f24a2d89 bfffeab7b6f3 c65539f027d7 1562dd234200 ed4804860ca6 249a385b0f08 afc6ebf866b9 ea26870018b4 0f6879d6cd45 d4e85a6c9559 263487f7ed1c ec9c35162ee7 c62bc4d7cf26""".split():
    folder = Path("experiments/results") / rid
    meta = read(folder / "run.json")
    rows = [json.loads(x) for x in (folder / "rows.jsonl").read_bytes().splitlines()]
    check(len(rows) == 400 and meta["dataset"]["sha256"] == digest, rid)
    check(summarize(rows) == meta["metrics"], "Metric mismatch " + rid)
    check(len({(x["id"], x["method"]) for x in rows}) == 400, "Repeated pairs")
    for c, d in zip(rows[2::4], rows[3::4]):
        check(
            c["usage"] == d["usage"] and c.get("candidate") == d.get("candidate"),
            "Unpaired responses",
        )
    runs[rid] = rows
    print(rid, "400 rows, metrics and C/D pairing verified")
for a, b in zip(runs[receipt["source"]], runs[receipt["run"]], strict=True):
    for k in ("id", "method", "audit", "prediction", "decision", "candidate_hash"):
        check(a.get(k) == b.get(k), "Cloud disagreement " + k)
print("All 400 cloud decisions agree with the source run.")

live = Path("evidence/live-results.zip")
check(
    sha256(live.read_bytes()).hexdigest()
    == "0a19ebf09974aaa71138c51f00ebf8cc1c7fe97ec8c9666b6c07fe9608722253",
    "Live ZIP mismatch",
)
with zipfile.ZipFile(live) as z:
    for name in ["rows.jsonl", "run.json", "comparison.csv"]:
        p = Path("experiments/results/c62bc4d7cf26") / name
        check(z.read(p.as_posix()) == p.read_bytes(), name)
extra = list(
    map(
        json.loads,
        Path("experiments/supplement-bounded-v3.jsonl").read_bytes().splitlines(),
    )
)
check(
    len({(r["method"], r["id"]) for r in extra}) == len(extra) == 104,
    "Supplement pairing",
)
check(summarize(extra)["D"]["verified"] == 13, "Supplement count")
with open("review/automated.csv", newline="") as f:
    labels = list(csv.DictReader(f))
check(
    len({x["sample_id"] for x in labels}) == len(labels) == 146
    and all(x["agreement"] == "True" for x in labels),
    "Label audit",
)
from second_review import inspect_text

cases = [
    r
    for p in [
        "data/processed/cases.json",
        "data/supplemental/iam.json",
        "data/supplemental/public.json",
    ]
    for r in read(p)
]
byid = {x["sample_id"]: x for x in cases}
check(len(byid) == len(cases) == 146, "Dataset identifiers")
for label in labels:
    c = byid[label["sample_id"]]
    predicted = inspect_text(c["configuration"], c["approved_admin_cidr"])
    check(
        all(c[k] == v and str(v) == label[k] for k, v in predicted.items()),
        "Review mismatch " + c["sample_id"],
    )
inputs = {
    (field, c["category"], c["sample_id"]): c[field]
    for c in cases
    for field in ["configuration", "reference_correction"]
    if c[field]
}
for source, records in [
    ("afc6ebf866b9", runs["afc6ebf866b9"]),
    ("c62bc4d7cf26", runs["c62bc4d7cf26"]),
    ("supplement-bounded-v3", extra),
]:
    for r in records:
        if r["method"] == "D" and r["decision"] == "ACCEPTED":
            inputs[source, r["category"], r["id"]] = r["candidate"]
groups = read("experiments/provider_checks.json")["checks"]
expected = {
    (g["source"], g["category"], k): v for g in groups for k, v in g["inputs"].items()
}
check(
    len(expected) == 346
    and {k: sha256(v.encode()).hexdigest() for k, v in inputs.items()} == expected,
    "Terraform validation input hashes",
)
check(
    sum(x["count"] for x in groups) == 346 and all(x["valid"] for x in groups),
    "Provider results",
)
print(
    "Live AWS files agree with the archived download. Supplement, label and schema audit counts confirmed."
)
check_repairs()
check_notes(Path("experiments/context"),verify=True)
check_note_labels()

"""Re-evaluate the four demonstration inputs locally with saved model replies."""

import json
from pathlib import Path
from deployment.cloud import Recorded
from backend.engine import analyze
from backend.dataset import load

source = Path("experiments/results/afc6ebf866b9/rows.jsonl")
rows = [json.loads(line) for line in source.read_bytes().splitlines()]
cases = {c["sample_id"]: c for c in load()}
for key in ("TF-216e8e0", "TF-03b2bfc", "TF-6ea3c1f", "TF-c4e373d"):
    case = cases[key]
    row = next(x for x in rows if x["id"] == key and x["method"] == "D")
    result = analyze(
        case["configuration"],
        case["approved_admin_cidr"],
        "D",
        489,
        Recorded({"C": row["usage"]}, "D"),
    )["D"]
    if (
        result["decision"] != row["decision"]
        or json.loads(json.dumps(result["audit"])) != row["audit"]
    ):
        raise ValueError("Replay disagreement for " + key)
    print(key, "local replay of saved inference", result["decision"])
    print(result["reason"])
    if result["candidate"]:
        print(result["candidate"])

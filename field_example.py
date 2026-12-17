"""Run the two KMS checks without applying Terraform or resolving any variable."""

import hashlib
import json
from pathlib import Path

from backend.engine import analyze

SOURCE = "https://github.com/alphagov/govuk-infrastructure/blob/f51379d42db081f995bb86dbd3b31c743de975e9/terraform/tools/cluster-init/modules/eks/kms.tf"
BLOB = "05bf9aeb4eb5302c746cdb2a1780c3a3edc6e814"


def original():
    raw = Path("data/field/kms.tf.txt").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() != BLOB:
        raise ValueError("Upstream source changed")
    return raw.decode()


def trial():
    text = original()
    for name, sample in [
        ("upstream", text),
        ("artificial mutation", text.replace("= true", "= false")),
    ]:
        result = analyze(sample, methods="AD", seed=489)
        d = result["D"]
        yield {
            "source": SOURCE,
            "blob": BLOB,
            "case": name,
            "scanner": result["A"]["decision"],
            "decision": d["decision"],
            "restored": (d["candidate"] == text if d["candidate"] else None),
            "reason": d["reason"],
            "usage": d["usage"],
            "candidate": d["candidate"],
        }


if __name__ == "__main__":
    print(json.dumps(list(trial()), indent=2))

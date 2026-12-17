"""Score real archived model outputs. No inference, no Terraform execution."""

import gzip
import hashlib
import json
import os
import time
import uuid
from datetime import datetime, timezone

from backend.metrics import summarize


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def score(read, manifest_hash):
    manifest = read("processed/manifest.json")
    if digest(manifest) != manifest_hash:
        raise ValueError("Unexpected manifest")
    hashes = json.loads(manifest)

    def checked(key):
        raw = read(key)
        if digest(raw) != hashes[key]:
            raise ValueError("Input digest mismatch: " + key)
        return json.loads(raw)

    source = {x["sample_id"]: x["configuration"] for x in checked("raw/modules.json")}
    cases = checked("processed/cases.json")
    if (
        len(source) != 120
        or len(cases) != 120
        or any(source[x["sample_id"]] != x["configuration"] for x in cases)
    ):
        raise ValueError("Dataset mismatch")
    targets = {
        x["sample_id"]: x for x in cases if x["dataset_partition"] == "evaluation"
    }
    if len(targets) != 100:
        raise ValueError("Evaluation split mismatch")
    results = {}
    for key in sorted(k for k in hashes if k.endswith(".jsonl.gz")):
        blob = read(key)
        if digest(blob) != hashes[key]:
            raise ValueError("Response digest mismatch")
        rows = [json.loads(x) for x in gzip.decompress(blob).splitlines()]
        pairs = {(r["id"], r["method"]): r for r in rows}
        if len(rows) != 400 or set(pairs) != {(i, m) for i in targets for m in "ABCD"}:
            raise ValueError("Missing or duplicate observations")
        for (item, method), row in pairs.items():
            case = targets[item]
            if (
                row["label"],
                row["expected"],
                row["original"]["policy"],
                row["original"]["resource"],
            ) != (
                case["expected_label"],
                case["expected_decision"],
                case["expected_policy"],
                case["resource"],
            ):
                raise ValueError("Case metadata mismatch")
            if method == "D":
                c = pairs[item, "C"]
                if any(c.get(k) != row.get(k) for k in ("usage", "candidate", "audit")):
                    raise ValueError("Mismatched gate pair")
        results[key.split("/")[1].split(".")[0]] = summarize(rows)
    if len(results) != 15:
        raise ValueError("Expected 15 full trials")
    return results


def process(read, write, engine, manifest_hash):
    start = time.monotonic()
    results = score(read, manifest_hash)
    job = uuid.uuid4().hex
    receipt = {
        "job": job,
        "utc": datetime.now(timezone.utc).isoformat(),
        "engine": engine,
        "manifest": manifest_hash,
        "runs": len(results),
        "rows": 6000,
        "elapsed_s": round(time.monotonic() - start, 4),
        "operation": "rescore archived observations",
    }
    root = "results/" + engine + "/" + job
    output = json.dumps(
        {"receipt": receipt, "metrics": results}, sort_keys=True
    ).encode()
    write(root + ".json", output)
    if read(root + ".json") != output:
        raise ValueError("S3 verification failed")
    receipt.update(key=root + ".json", sha256=digest(output))
    write("logs/" + engine + "/" + job + ".json", json.dumps(receipt).encode())
    print(json.dumps(receipt), flush=True)
    return receipt


def handler(event, context):
    import boto3

    bucket = os.environ["BUCKET"]
    s3 = boto3.client("s3")

    def read(key):
        return s3.get_object(Bucket=bucket, Key=key)["Body"].read()

    def write(key, data):
        s3.put_object(Bucket=bucket, Key=key, Body=data, ServerSideEncryption="AES256")

    return process(
        read,
        write,
        "lambda" if context is not None else "fargate",
        os.environ["INPUT_SHA"],
    )


if __name__ == "__main__":
    handler({}, None)

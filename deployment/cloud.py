"""AWS Academy only. No provisioning of benchmark resources."""

import json, os, platform, time, uuid, zipfile
from pathlib import Path
import boto3
from backend.dataset import prepare, sha, DATA
from backend.run import now, run, ROOT, save
from backend.model import unpack

REGION = "us-east-1"


def roundtrip(s3, bucket, key, blob):
    s3.put_object(Bucket=bucket, Key=key, Body=blob, ServerSideEncryption="AES256")
    response = s3.get_object(Bucket=bucket, Key=key)
    result = response["Body"].read()
    if sha(result) != sha(blob):
        raise RuntimeError("S3 hash mismatch")
    return result, dict(
        key=key,
        bytes=len(result),
        sha256=sha(result),
        modified=response["LastModified"].isoformat(),
        encryption=response.get("ServerSideEncryption"),
    )


class Recorded:
    def __init__(self, pair, methods="ABCD"):
        self.version = next(iter(pair.values())).get("prompt_version", "bounded-v1")
        self.calls = iter(
            ([pair["B"]] if "B" in methods else [])
            + ([pair["C"]] if "C" in methods or "D" in methods else [])
        )

    def predict(self, prompt, seed):
        entry = next(self.calls).copy()
        if (
            entry.get("prompt_sha256")
            and sha(prompt.encode()) != entry["prompt_sha256"]
        ):
            raise ValueError("Recorded prompt mismatch")
        assert entry["params"]["seed"] == seed and entry["input_bytes"] == len(
            prompt.encode()
        )
        if "answer" in entry:
            entry["answer"] = unpack(entry["raw"], self.version, prompt).model_dump()
        entry.update(recorded_latency=entry["latency"], latency=0, recorded=True)
        return entry


def main():
    if os.environ.get("ACADEMY_SANDBOX") != "yes":
        raise SystemExit("Use only in the authorized Academy sandbox")
    os.environ["AWS_REGION"] = REGION
    evidence = dict(
        start=now(),
        region=REGION,
        platform=platform.platform(),
        environment=os.getenv("AWS_EXECUTION_ENV", "Academy terminal"),
        objects=[],
    )
    start = time.perf_counter()
    bucket = "fieldgate-study-" + uuid.uuid4().hex[:12]
    s3 = boto3.client("s3", region_name=REGION)
    s3.create_bucket(Bucket=bucket)
    print("Created private bucket", bucket, flush=True)
    access = s3.get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"]
    assert all(access.values()) and len(access) == 4
    evidence.update(bucket=bucket, public_access_block=access)

    def upload(key, path):
        data, receipt = roundtrip(s3, bucket, key, path.read_bytes())
        evidence["objects"].append(receipt)
        print(now(), key, len(data), receipt["sha256"][:12], flush=True)
        return data

    raw = upload("raw/modules.json", DATA / "raw/modules.json")
    answers = json.loads(upload("experiments/answers.json", Path("answers.json")))
    manifest = prepare(json.loads(raw))
    assert manifest["sha256"] == answers["dataset"]
    for p in (DATA / "manifests").glob("*"):
        upload("manifests/" + p.name, p)
    p = DATA / "processed/cases.json"
    p.write_bytes(upload("processed/cases.json", p))

    def replay(c):
        return Recorded(answers["answers"][c["sample_id"]])

    meta = run(seed=answers["seed"], replay=replay)
    folder = ROOT / meta["id"]
    for p in folder.glob("*"):
        upload("results/" + meta["id"] + "/" + p.name, p)
    evidence.update(
        end=now(),
        source=answers["id"],
        run=meta["id"],
        wall_s=time.perf_counter() - start,
    )
    save(Path("receipt.json"), evidence)
    upload("logs/receipt.json", Path("receipt.json"))
    with zipfile.ZipFile(
        "cloud-evidence.zip", "w", compression=zipfile.ZIP_DEFLATED
    ) as z:
        for p in [*folder.glob("*"), Path("receipt.json")]:
            z.write(p)
    print(
        "FIELDGATE COMPLETE",
        meta["id"],
        meta["wall_s"],
        meta["metrics"]["D"]["verified"],
        flush=True,
    )


if __name__ == "__main__":
    main()

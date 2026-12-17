"""Optional S3 transport for a NEW live generation in a dedicated Academy stack."""

import hashlib
import os
import re
from pathlib import Path

import boto3


def transfer(s3, bucket, key, path):
    blob = path.read_bytes()
    s3.put_object(
        Bucket=bucket,
        Key=key,
        Body=blob,
        ServerSideEncryption="AES256",
        StorageClass="STANDARD",
    )
    received = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
    if received != blob:
        raise ValueError("Read-back mismatch")
    print(key, hashlib.sha256(received).hexdigest(), flush=True)
    return received


def sync(folder=None):
    stack = os.getenv("FG_DATA_STACK")
    if not stack:
        return
    if (
        not re.fullmatch("fg-[a-f0-9]{10}-data", stack)
        or os.getenv("INCLUDED_LAB") != "confirmed"
    ):
        raise ValueError("Expected the dedicated approved lab storage stack")
    session = boto3.Session(region_name="us-east-1")
    if (
        session.client("sts").get_caller_identity()["Account"]
        != os.environ["LAB_ACCOUNT"]
    ):
        raise ValueError("Wrong Academy account")
    info = session.client("cloudformation").describe_stacks(StackName=stack)["Stacks"][
        0
    ]
    if {"Key": "Project", "Value": "Fieldgate"} not in info.get("Tags", []):
        raise ValueError("Wrong stack")
    bucket = next(
        x["OutputValue"] for x in info["Outputs"] if x["OutputKey"] == "Bucket"
    )
    s3 = session.client("s3")
    controls = s3.get_public_access_block(Bucket=bucket)[
        "PublicAccessBlockConfiguration"
    ]
    if (
        len(controls) != 4
        or not all(controls.values())
        or s3.get_bucket_versioning(Bucket=bucket).get("Status") != "Enabled"
    ):
        raise ValueError("Missing storage controls")
    if folder is None:
        for key, name in [
            ("raw/live/modules.json", "raw/modules.json"),
            ("processed/live/cases.json", "processed/cases.json"),
        ]:
            p = Path("data") / name
            p.write_bytes(transfer(s3, bucket, key, p))
    else:
        for name in ["rows.jsonl", "comparison.csv", "run.json"]:
            transfer(
                s3, bucket, "results/live/" + folder.name + "/" + name, folder / name
            )


if __name__ == "__main__":
    sync()

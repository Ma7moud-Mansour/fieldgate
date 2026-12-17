"""Short Free Plan trials in Stockholm. Run from a fresh checkout or unpacked kit."""

import ipaddress
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

REGION = "eu-north-1"


def aws(*args, region=REGION, optional=False):
    p = subprocess.run(
        ["aws", *args, "--region", region, "--output", "json", "--no-cli-pager"],
        check=False,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if p.returncode:
        if optional and "does not exist" in p.stderr and "ValidationError" in p.stderr:
            return None
        raise RuntimeError(p.stderr.strip())
    return json.loads(p.stdout or "{}")


def check(plan, account):
    balance = plan.get("accountPlanRemainingCredits", {})
    amount = float(balance.get("amount", 0))
    if (
        plan.get("accountId") != account
        or plan.get("accountPlanType") != "FREE"
        or plan.get("accountPlanStatus") != "ACTIVE"
        or balance.get("unit") != "USD"
        or not math.isfinite(amount)
        or amount < 5
    ):
        raise RuntimeError("Active Free Plan with at least USD 5 of credits required.")
    expiry = datetime.fromisoformat(
        plan["accountPlanExpirationDate"].replace("Z", "+00:00")
    )
    if (expiry - datetime.now(timezone.utc)).total_seconds() < 7200:
        raise RuntimeError("Plan expires too soon.")
    print("FREE / ACTIVE, remaining USD", amount, flush=True)


def inspect(name, tag):
    data = aws("cloudformation", "describe-stacks", "--stack-name", name, optional=True)
    if data is None:
        return None
    stack = data["Stacks"][0]
    tags = {i["Key"]: i["Value"] for i in stack["Tags"]}
    if (
        not re.fullmatch(r"fg-[0-9a-f]{10}(-data)?", name)
        or stack["StackName"] != name
        or tags.get("Project") != "Fieldgate"
        or tags.get("Session") != tag
        or not re.fullmatch("[a-f0-9]{32}", tag)
    ):
        raise RuntimeError("Stack identity mismatch. No deletion allowed.")
    return stack


def remove(name, tag, dest):
    stack = inspect(name, tag)
    if not stack:
        return
    sid = stack["StackId"]
    (dest / (name + ".json")).write_text(json.dumps(stack, indent=2))
    events = aws("cloudformation", "describe-stack-events", "--stack-name", sid)
    (dest / (name + "-events.json")).write_text(json.dumps(events, indent=2))
    if name.endswith("-data"):
        out = {i["OutputKey"]: i["OutputValue"] for i in stack.get("Outputs", [])}
        if "Bucket" in out:
            bucket = out["Bucket"]
            if not bucket.startswith(name + "-bucket-"):
                raise RuntimeError("Unexpected bucket")
            versions = aws("s3api", "list-object-versions", "--bucket", bucket)
            items = [
                {"Key": v["Key"], "VersionId": v["VersionId"]}
                for k in ["Versions", "DeleteMarkers"]
                for v in versions.get(k, [])
            ]
            if (
                any(
                    not x["Key"].startswith(
                        ("code/", "raw/", "processed/", "results/", "logs/")
                    )
                    for x in items
                )
                or len(items) > 200
            ):
                raise RuntimeError("Unexpected contents. Inspect dedicated bucket.")
            if items:
                reply = aws(
                    "s3api",
                    "delete-objects",
                    "--bucket",
                    bucket,
                    "--delete",
                    json.dumps({"Objects": items}),
                )
                if reply.get("Errors"):
                    raise RuntimeError("Bucket cleanup incomplete")
        if "ImageRepo" in out:
            repo = out["ImageRepo"].split("/", 1)[1]
            if not repo.startswith(name + "-registry-"):
                raise RuntimeError("Unexpected registry")
            aws(
                "ecr",
                "batch-delete-image",
                "--repository-name",
                repo,
                "--image-ids",
                "imageTag=score",
            )
    aws("cloudformation", "delete-stack", "--stack-name", sid)
    for _ in range(90):
        if not inspect(name, tag):
            (dest / (name + "-removed.txt")).write_text(
                datetime.now(timezone.utc).isoformat()
            )
            print("Verified deletion", name, flush=True)
            return
        time.sleep(8)
    raise RuntimeError("Check CloudFormation deletion status for " + name)


def trial(mode, account):
    check(aws("freetier", "get-account-plan-state", region="us-east-1"), account)
    if mode == "check":
        return
    tag = secrets.token_hex(16)
    path = Path(".local") / ("session-" + tag)
    path.parent.mkdir(exist_ok=True)
    env = dict(
        os.environ,
        LAB_ACCOUNT=account,
        INCLUDED_LAB="confirmed",
        FG_REGION=REGION,
        FG_PYTHON=Path(sys.executable).as_posix(),
        FG_TAG=tag,
        FG_RUN_FILE=path.as_posix(),
        MSYS_NO_PATHCONV="1",
    )
    if mode == "ha":
        with urllib.request.urlopen(
            "https://checkip.amazonaws.com", timeout=8
        ) as response:
            addr = ipaddress.IPv4Address(response.read().decode().strip())
        if not addr.is_global:
            raise ValueError("No public client address")
        env["OPERATOR"] = str(addr) + "/32"
    if mode == "task" and not shutil.which("docker"):
        raise RuntimeError("Docker unavailable")
    try:
        subprocess.run(
            ["bash", "infra/lab.sh", mode], env=env, check=True, timeout=1500
        )
        if mode == "ha":
            subprocess.run(
                ["bash", "infra/load.sh", path.read_text().strip()],
                env=env,
                check=True,
                timeout=900,
            )
    finally:
        if path.exists():
            name = path.read_text().strip()
            if not re.fullmatch("fg-[0-9a-f]{10}", name):
                raise ValueError("Invalid stack name")
            dest = Path(".local") / name
            dest.mkdir(exist_ok=True)
            try:
                if aws("sts", "get-caller-identity")["Account"] != account:
                    raise RuntimeError("Account changed")
                remove(name, tag, dest)
                remove(name + "-data", tag, dest)
            finally:
                archive = Path.home() / (name + "-private.zip")
                with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as z:
                    for f in dest.rglob("*"):
                        if f.is_file():
                            z.write(f, f.relative_to(dest))
                print("Private evidence:", archive, flush=True)


if __name__ == "__main__":
    modes = sys.argv[1:] or ["check"]
    if any(x not in ("check", "batch", "lambda", "ha", "task") for x in modes):
        raise SystemExit("Unknown mode")
    acct = aws("sts", "get-caller-identity")["Account"]
    for mode in modes:
        trial(mode, acct)

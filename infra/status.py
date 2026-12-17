"""Read-only inventory, or explicitly add one missing scoring backend."""

import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path

from infra.archives import summaries
from infra.free_plan import aws, trial


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def inventory():
    stacks = {}
    for row in aws("cloudformation", "describe-stacks")["Stacks"]:
        name = row["StackName"]
        tags = {x["Key"]: x["Value"] for x in row.get("Tags", [])}
        if (
            not re.fullmatch(r"fg-[0-9a-f]{10}(-data)?", name)
            or tags.get("Project") != "Fieldgate"
        ):
            continue
        print(name, row["StackStatus"], flush=True)
        stacks[name] = row
    return stacks


def fields(row, key):
    if key == "Tag":
        return {x["Key"]: x["Value"] for x in row.get("Tags", [])}
    return {x[key + "Key"]: x[key + "Value"] for x in row.get(key + "s", [])}


def pairs(stacks):
    result = {}
    for name, row in stacks.items():
        require(
            row["StackStatus"] in ("CREATE_COMPLETE", "UPDATE_COMPLETE"),
            "Inspect incomplete stack " + name,
        )
        if name.endswith("-data"):
            require(name[:-5] in stacks, "Storage only. Inspect " + name)
            continue
        data = stacks.get(name + "-data")
        require(
            data
            and fields(row, "Tag").get("Session")
            and fields(row, "Tag")["Session"] == fields(data, "Tag").get("Session"),
            "Unmatched storage stack",
        )
        out = fields(row, "Output")
        mode = next(
            (
                m
                for k, m in (
                    ("Instance", "batch"),
                    ("Function", "lambda"),
                    ("Cluster", "task"),
                    ("FleetName", "ha"),
                )
                if k in out
            ),
            None,
        )
        require(
            mode and mode not in result,
            "Unknown or duplicate mode. Review existing resources.",
        )
        bucket = fields(data, "Output")["Bucket"]
        require(fields(row, "Parameter").get("Bucket") == bucket, "Bucket mismatch")
        result[mode] = (name, out, bucket, fields(row, "Parameter")["InputHash"])
    require(
        "batch" in result,
        "No complete Fieldgate EC2 pair found in Stockholm. Do not redeploy blindly.",
    )
    return result


def verify_scores(bucket, engine, digest):
    private = aws("s3api", "get-public-access-block", "--bucket", bucket)[
        "PublicAccessBlockConfiguration"
    ]
    require(
        len(private) == 4 and all(private.values()), "Public access block incomplete"
    )
    require(
        aws("s3api", "get-bucket-versioning", "--bucket", bucket).get("Status")
        == "Enabled",
        "Versioning inactive",
    )
    keys = aws("s3api", "list-objects-v2", "--bucket", bucket).get("Contents", [])
    keys = {item["Key"] for item in keys}
    require(
        {"raw/modules.json", "processed/cases.json", "processed/manifest.json"} <= keys,
        "Missing inputs",
    )
    expected = {}
    for p in summaries():
        meta = json.loads(p.read_bytes())
        if (
            meta["status"] == "complete"
            and meta["methods"] == "ABCD"
            and meta["total"] == 100
        ):
            expected[p.parent.name] = meta["metrics"]
    matches = [
        k for k in keys if re.fullmatch("results/" + engine + r"/[0-9a-f]{32}\.json", k)
    ]
    require(matches and len(expected) == 15, "Missing scores or local reference files")
    with tempfile.TemporaryDirectory() as tmp:

        def get(key):
            f = Path(tmp) / "download"
            aws("s3api", "get-object", "--bucket", bucket, "--key", key, str(f))
            return f.read_bytes()

        require(
            hashlib.sha256(get("processed/manifest.json")).hexdigest() == digest,
            "Manifest mismatch",
        )
        for key in matches:
            blob = get(key)
            h = json.loads(blob)
            receipt = h["receipt"]
            log = json.loads(get(key.replace("results/", "logs/", 1)))
            require(
                log["sha256"] == hashlib.sha256(blob).hexdigest() and log["key"] == key,
                "Log mismatch",
            )
            require(
                (
                    receipt["manifest"],
                    receipt["job"],
                    receipt["rows"],
                    receipt["runs"],
                    receipt["engine"],
                )
                == (digest, Path(key).stem, 6000, 15, engine)
                and h["metrics"] == expected,
                "Result mismatch",
            )
    print(
        engine,
        "S3 private + versioned | 15 runs / 6000 rows verified | receipts",
        len(matches),
        flush=True,
    )


def inspect_batch(out):
    instance = aws("ec2", "describe-instances", "--instance-ids", out["Instance"])[
        "Reservations"
    ][0]["Instances"][0]
    state = instance["State"]["Name"]
    print(
        "EC2",
        state,
        instance["InstanceType"],
        instance["ImageId"],
        instance["Placement"]["AvailabilityZone"],
        flush=True,
    )
    require(
        state == "stopped"
        and instance.get("IamInstanceProfile")
        and not instance.get("PublicIpAddress"),
        "Check instance state, IAM or network",
    )
    vols = aws(
        "ec2",
        "describe-volumes",
        "--filters",
        "Name=attachment.instance-id,Values=" + out["Instance"],
    )["Volumes"]
    require(vols and all(v["Encrypted"] for v in vols), "Check EBS encryption")
    subnets = aws(
        "ec2",
        "describe-subnets",
        "--filters",
        "Name=vpc-id,Values=" + instance["VpcId"],
    )["Subnets"]
    azs = sorted({s["AvailabilityZone"] for s in subnets})
    require(len(subnets) >= 4 and len(azs) >= 2, "Check VPC")
    print(
        "IAM profile present | private EC2 | encrypted EBS",
        vols[0]["Size"],
        "GiB",
        vols[0]["VolumeType"],
        "| subnets",
        len(subnets),
        "AZs",
        *azs,
        flush=True,
    )


def main(mode):
    require(mode in ("status", "lambda", "task"), "Choose status, lambda or task")
    current = pairs(inventory())
    for kind, (name, out, bucket, digest) in current.items():
        if kind == "batch":
            inspect_batch(out)
        if kind == "lambda":
            dashboard = aws(
                "cloudwatch", "get-dashboard", "--dashboard-name", name + "-scores"
            )
            alarms = aws(
                "cloudwatch", "describe-alarms", "--alarm-name-prefix", name + "-"
            )
            logs = aws(
                "logs",
                "filter-log-events",
                "--log-group-name",
                out["LogGroup"],
                "--filter-pattern",
                '"6000"',
            )
            print(
                "CloudWatch widgets",
                len(json.loads(dashboard["DashboardBody"])["widgets"]),
                "alarms",
                len(alarms["MetricAlarms"]),
                "matching log events",
                len(logs["events"]),
                flush=True,
            )
        verify_scores(
            bucket,
            {"batch": "ec2", "lambda": "lambda", "task": "fargate", "ha": "ec2"}[kind],
            digest,
        )
    if mode == "status":
        return
    if mode in current:
        print("Already present. No deployment.")
        return
    trial(mode, aws("sts", "get-caller-identity")["Account"])
    main("status")


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) == 2 else "status")
    except ValueError as e:
        raise SystemExit(str(e))

"""Provision or verify four project readers. Never modify existing stacks or issue credentials."""

import argparse
import json
import re
import sys
from pathlib import Path

from infra.free_plan import aws, check
from infra.status import fields, require

MEMBERS = ("Member01", "Member02", "Member03", "Member04")
POLICY = "ReadExperimentResults"


def policy(bucket):
    return {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": "s3:GetObject",
                "Resource": f"arn:aws:s3:::{bucket}/results/ec2/*",
            }
        ],
    }


def template(bucket):
    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": "Four individual identities for reading EC2 scoring results. No credentials.",
        "Resources": {
            key: {
                "Type": "AWS::IAM::User",
                "Properties": {
                    "Path": "/fieldgate/",
                    "Policies": [
                        {"PolicyName": POLICY, "PolicyDocument": policy(bucket)}
                    ],
                },
            }
            for key in MEMBERS
        },
    }


def find(name):
    response = aws(
        "cloudformation", "describe-stacks", "--stack-name", name, optional=True
    )
    return response["Stacks"][0] if response else None


def verify(name, bucket):
    records = aws("cloudformation", "describe-stack-resources", "--stack-name", name)[
        "StackResources"
    ]
    users = {
        r["LogicalResourceId"]: r.get("PhysicalResourceId")
        for r in records
        if r["ResourceType"] == "AWS::IAM::User"
        and r["ResourceStatus"] == "CREATE_COMPLETE"
    }
    require(
        set(users) == set(MEMBERS)
        and len(set(users.values())) == 4
        and all(users.values()),
        "Expected four distinct completed IAM users.",
    )
    print("CloudFormation confirmed four distinct IAM users.", flush=True)
    evidence = []
    for key in MEMBERS:
        args = ("--user-name", users[key])
        keys = aws("iam", "list-access-keys", *args)["AccessKeyMetadata"]
        require(not keys, "Unexpected access key. Review privately.")
        inline = aws("iam", "list-user-policies", *args)["PolicyNames"]
        attached = aws("iam", "list-attached-user-policies", *args)["AttachedPolicies"]
        require(
            inline == [POLICY] and not attached,
            "Unexpected policies. Review privately.",
        )
        doc = aws("iam", "get-user-policy", *args, "--policy-name", POLICY)[
            "PolicyDocument"
        ]
        statement = doc["Statement"]
        require(len(statement) == 1, "Unexpected policy statement count.")
        statement = statement[0].copy()
        for field in ("Action", "Resource"):
            if isinstance(statement[field], list) and len(statement[field]) == 1:
                statement[field] = statement[field][0]
        require(statement == policy(bucket)["Statement"][0], "Unexpected read scope.")
        line = key + " | CREATE_COMPLETE | GetObject results/ec2/* | access keys 0"
        print(line, flush=True)
        evidence.append(line)
    dest = Path(".local") / name
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "verification.txt").write_text("\n".join(evidence) + "\n")
    print("Verified 4/4. No login profiles or keys issued by this template.")


def main(base, create=False):
    require(re.fullmatch("fg-[a-f0-9]{10}", base), "Expected the EC2 stack name.")
    name = base + "-members"
    compute = find(base)
    data = find(base + "-data")
    for row in (compute, data):
        require(
            row
            and row["StackStatus"] == "CREATE_COMPLETE"
            and fields(row, "Tag").get("Project") == "Fieldgate",
            "Expected completed Fieldgate stacks.",
        )
    bucket = fields(data, "Output")["Bucket"]
    require(
        "Instance" in fields(compute, "Output")
        and fields(compute, "Parameter")["Bucket"] == bucket
        and re.fullmatch("[a-z0-9.-]{3,63}", bucket),
        "EC2 bucket mismatch.",
    )
    existing = find(name)
    if not existing:
        require(create, "Missing member stack. Verification mode makes no changes.")
        old = find(base + "-data-reviewers")
        if old:
            resources = aws(
                "cloudformation",
                "describe-stack-resources",
                "--stack-name",
                old["StackId"],
            )["StackResources"]
            require(
                old["StackStatus"] == "CREATE_FAILED"
                and len(resources) == 1
                and resources[0]["ResourceType"] == "AWS::IAM::Group"
                and resources[0]["ResourceStatus"] == "CREATE_FAILED",
                "Check the previous attempt before creating users.",
            )
        check(
            aws("freetier", "get-account-plan-state", region="us-east-1"),
            aws("sts", "get-caller-identity")["Account"],
        )
        print("Creating", name, flush=True)
        aws(
            "cloudformation",
            "create-stack",
            "--stack-name",
            name,
            "--disable-rollback",
            "--capabilities",
            "CAPABILITY_IAM",
            "--template-body",
            json.dumps(template(bucket)),
            "--tags",
            "Key=Project,Value=Fieldgate",
        )
        try:
            aws("cloudformation", "wait", "stack-create-complete", "--stack-name", name)
        except RuntimeError:
            print("Wait ended. Checking status without retrying creation.")
        existing = find(name)
    require(
        existing and fields(existing, "Tag").get("Project") == "Fieldgate",
        "Missing or unrelated stack.",
    )
    print(name, existing["StackStatus"], flush=True)
    if existing["StackStatus"] != "CREATE_COMPLETE":
        events = aws("cloudformation", "describe-stack-events", "--stack-name", name)[
            "StackEvents"
        ]
        for event in events:
            if event["ResourceStatus"] == "CREATE_FAILED":
                reason = event.get("ResourceStatusReason", "")
                print(
                    event["LogicalResourceId"],
                    re.findall("iam:[A-Za-z]+", reason),
                    "SCP deny"
                    if "service control policy" in reason
                    else "Review stack event privately",
                )
        raise ValueError("No rerun or deletion. Inspect the reported status.")
    verify(name, bucket)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    try:
        main(args.base, args.create)
    except (ValueError, RuntimeError) as err:
        msg = str(err)
        if isinstance(err, RuntimeError):
            msg = "AWS request failed. " + str(
                re.findall(
                    r"iam:[A-Za-z]+|AccessDenied|[A-Za-z]+Exception|[A-Za-z]+ operation|service control policy",
                    msg,
                )[:6]
            )
        sys.exit(msg)

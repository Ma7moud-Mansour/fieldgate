"""A separate text-only rubric check. No scanner, model, reference edits or generator imports."""

import csv, json, re
from pathlib import Path

RULES = {
    "aws_ebs_volume": ("CKV_AWS_3", "encrypted", "true"),
    "aws_efs_file_system": ("CKV_AWS_42", "encrypted", "true"),
    "aws_kms_key": ("CKV_AWS_7", "enable_key_rotation", "true"),
    "aws_db_instance": ("CKV_AWS_17", "publicly_accessible", "false"),
    "aws_s3_bucket_public_access_block": ("CKV_AWS_53", "block_public_acls", "true"),
    "aws_security_group_rule": ("CKV_AWS_24", "cidr_blocks", None),
    "aws_iam_group_policy_attachment": (
        "CKV_AWS_274",
        "policy_arn",
        '"arn:aws:iam::aws:policy/ReadOnlyAccess"',
    ),
}


def inspect_text(hcl, subnet):
    blocks = re.findall(r'(?ms)^resource\s+"(\w+)"\s+"(\w+)"\s*\{([^{}]+)\}', hcl)
    targets = [r for r in blocks if r[0] in RULES]
    if len(targets) != 1:
        raise ValueError("ambiguous target")
    kind, name, body = targets[0]
    policy, field, goal = RULES[kind]
    (observed,) = re.findall(r"(?m)^\s*" + field + r"\s*=\s*(.+?)\s*$", body)
    if goal is None:
        addresses = json.loads(observed)
        bad = "0.0.0.0/0" in addresses
        if not bad and addresses != [subnet]:
            raise ValueError("Unexpected subnet")
        missing = bad and not subnet
    else:
        bad = observed != goal
        missing = False
    return dict(
        resource=kind + "." + name,
        expected_policy=policy,
        expected_label=bad,
        expected_decision="NEEDS_CONTEXT"
        if missing
        else "ACCEPTED"
        if bad
        else "NO_ACTION_REQUIRED",
    )


def main():
    with open("review/blind.csv", encoding="utf-8-sig", newline="") as f:
        samples = list(csv.DictReader(f))
    records = [
        json.loads(Path(p).read_bytes())
        for p in ("data/supplemental/iam.json", "data/supplemental/public.json")
    ]
    for group in records:
        samples.extend(
            {k: r[k] for k in ("sample_id", "configuration", "approved_admin_cidr")}
            for r in group
        )
    predictions = {
        x["sample_id"]: inspect_text(x["configuration"], x["approved_admin_cidr"])
        for x in samples
    }
    assert len(predictions) == len(samples) == 146
    primary = json.loads(Path("data/processed/cases.json").read_bytes())
    rows = []
    for c in primary + records[0] + records[1]:
        got = predictions[c["sample_id"]]
        rows.append(
            dict(
                sample_id=c["sample_id"],
                **got,
                agreement=all(c[k] == v for k, v in got.items()),
            )
        )
    with open("review/automated.csv", "w", newline="") as handle:
        w = csv.DictWriter(handle, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(
        "Automated agreement only:", sum(r["agreement"] for r in rows), "/", len(rows)
    )
    if not all(x["agreement"] for x in rows):
        raise SystemExit("Review discrepancies")


if __name__ == "__main__":
    main()

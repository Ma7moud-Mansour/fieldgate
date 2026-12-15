"""Generate paired educational controls. Labels originate in case design, not Checkov."""

import csv, hashlib, json, random
from pathlib import Path
from collections import Counter
from .policy import parse

DATA = Path("data")
VERSION = "1.0"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def block(t, n, **fields):
    lines = [f'resource "{t}" "{n}" {{']
    for k, v in fields.items():
        token = v[1:] if isinstance(v, str) and v.startswith("@") else json.dumps(v)
        lines.append(f"  {k} = {token}")
    return "\n".join(lines + ["}"]) + "\n"


def generate():
    cases = []
    for i in range(20):
        n = [
            "ledger",
            "archive",
            "reports",
            "research",
            "audit",
            "catalog",
            "media",
            "finance",
            "analytics",
            "events",
        ][i % 10] + str(i // 10)
        cidr = f"10.{i + 11}.0.0/24"
        for j, (kind, policy, category, key) in enumerate(
            [
                ("aws_ebs_volume", 3, "EBS encryption", "encrypted"),
                ("aws_efs_file_system", 42, "EFS encryption", "encrypted"),
                ("aws_kms_key", 7, "Key rotation", "enable_key_rotation"),
                ("aws_db_instance", 17, "Database access", "publicly_accessible"),
                (
                    "aws_s3_bucket_public_access_block",
                    53,
                    "Storage access",
                    "block_public_acls",
                ),
                ("aws_security_group_rule", 24, "Admin network", "cidr_blocks"),
            ]
        ):
            bad = i % 3 != 0
            missing = j == 5 and i % 3 == 2

            def render(ok):
                if j == 0:
                    return block(
                        kind,
                        n,
                        availability_zone="us-east-1" + ("abc"[i % 3]),
                        size=8 + i * 4,
                        encrypted=ok,
                    )
                if j == 1:
                    return block(
                        kind,
                        n,
                        creation_token=n,
                        performance_mode=["generalPurpose", "maxIO"][i % 2],
                        encrypted=ok,
                    )
                if j == 2:
                    return block(
                        kind,
                        n,
                        description=n + " data key",
                        deletion_window_in_days=7 + i,
                        enable_key_rotation=ok,
                    )
                if j == 3:
                    return block(
                        kind,
                        n,
                        identifier=n,
                        engine=["mysql", "postgres"][i % 2],
                        instance_class="db.t3.micro",
                        allocated_storage=20 + i,
                        storage_encrypted=True,
                        publicly_accessible=not ok,
                    )
                if j == 4:
                    return (
                        block("aws_s3_bucket", n, bucket="study-" + n)
                        + "\n"
                        + block(
                            kind,
                            n,
                            bucket="@aws_s3_bucket." + n + ".id",
                            block_public_acls=ok,
                            block_public_policy=True,
                        )
                    )
                return (
                    block("aws_security_group", n, name=n + "-admin")
                    + "\n"
                    + block(
                        kind,
                        n,
                        type="ingress",
                        from_port=22,
                        to_port=22,
                        protocol="tcp",
                        security_group_id="@aws_security_group." + n + ".id",
                        cidr_blocks=[cidr if ok else "0.0.0.0/0"],
                    )
                )

            cases.append(
                dict(
                    sample_id="TF-" + sha(render(not bad).encode())[:7],
                    source="Synthetic",
                    source_reference="backend/dataset.py",
                    license="Internal coursework only",
                    configuration=render(not bad),
                    category=category,
                    resource_type=kind,
                    resource=kind + "." + n,
                    expected_label=bad,
                    expected_policy=f"CKV_AWS_{policy}",
                    expected_decision="NEEDS_CONTEXT"
                    if missing
                    else "ACCEPTED"
                    if bad
                    else "NO_ACTION_REQUIRED",
                    required_context=["approved_admin_cidr"] if j == 5 else [],
                    approved_admin_cidr=cidr if j == 5 and not missing else None,
                    expected_properties=f"Preserve all resource IDs, references and fields except {key}."
                    + (" Keep approved SSH access." if j == 5 else ""),
                    reference_correction=render(True) if bad and not missing else None,
                    dataset_partition="development" if j == 0 else "evaluation",
                )
            )
    random.Random(489).shuffle(cases)
    return cases


def prepare(rows, root=DATA):
    seen = set()
    families = {}
    ids = set()
    for r in rows:
        t = r["configuration"].replace("\r\n", "\n").strip() + "\n"
        r["configuration"] = t
        parsed = parse(t)
        signature = sha(json.dumps(parsed, sort_keys=True).encode())
        if signature in seen or r["sample_id"] in ids:
            raise ValueError("Duplicate")
        seen.add(signature)
        ids.add(r["sample_id"])
        if (
            families.setdefault(r["resource_type"], r["dataset_partition"])
            != r["dataset_partition"]
        ):
            raise ValueError("Partition leakage")
        if not isinstance(r["expected_label"], bool) or r["resource"] not in parsed:
            raise ValueError("Invalid label or resource")
        v = parsed[r["resource"]]
        flags = {
            "CKV_AWS_3": v.get("encrypted") == [False],
            "CKV_AWS_42": v.get("encrypted") == [False],
            "CKV_AWS_7": v.get("enable_key_rotation") == [False],
            "CKV_AWS_17": v.get("publicly_accessible") == [True],
            "CKV_AWS_53": v.get("block_public_acls") == [False],
            "CKV_AWS_24": v.get("cidr_blocks") == [["0.0.0.0/0"]],
        }
        if flags[r["expected_policy"]] != r["expected_label"]:
            raise ValueError("Label mismatch")
        r.update(configuration_hash=signature, resource_count=len(parsed))
    for folder in ["processed", "manifests"]:
        (root / folder).mkdir(exist_ok=True, parents=True)
    p = root / "processed/cases.json"
    p.write_bytes(json.dumps(rows, sort_keys=True, indent=1).encode())
    meta = root / "manifests"
    stats = {
        k: dict(Counter(str(r[k]) for r in rows))
        for k in (
            "category",
            "expected_label",
            "expected_decision",
            "dataset_partition",
        )
    }
    manifest = dict(
        version=VERSION,
        count=len(rows),
        sha256=sha(p.read_bytes()),
        size_bytes=p.stat().st_size,
        review="Independent review pending",
    )
    for k, v in [("statistics", stats), ("manifest", manifest)]:
        (meta / f"dataset_{k}.json").write_text(json.dumps(v, indent=2))
    with (meta / "dataset_summary.csv").open("w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                k for k in rows[0] if k not in ("configuration", "reference_correction")
            ],
            extrasaction="ignore",
        )
        w.writeheader()
        w.writerows(rows)
    return manifest


def load():
    p = DATA / "processed/cases.json"
    if (
        sha(p.read_bytes())
        != json.loads((DATA / "manifests/dataset_manifest.json").read_text())["sha256"]
    ):
        raise ValueError("Dataset hash mismatch")
    return json.loads(p.read_bytes())


if __name__ == "__main__":
    raw = DATA / "raw/modules.json"
    raw.parent.mkdir(exist_ok=True, parents=True)
    raw.write_bytes(json.dumps(generate()).encode())
    print(prepare(json.loads(raw.read_bytes())))

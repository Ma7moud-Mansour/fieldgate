"""Adapt six licensed, public Checkov test examples to the bounded evaluation dialect."""

import hashlib, json, re, urllib.request
from pathlib import Path

COMMIT = "cff67cf32c09a4d481a096b2b8e0d3ac8ef04f50"
BASE = f"https://raw.githubusercontent.com/bridgecrewio/checkov/{COMMIT}/"
INPUT = [
    ("example_EBSEncryption/aws_ebs_volume.tf", "encrypted", 3),
    ("example_EFSEncryptionEnabled/main.tf", "encrypted", 42),
    ("example_KMSRotation/main.tf", "enable_key_rotation", 7),
]


def download(path):
    with urllib.request.urlopen(BASE + path, timeout=45) as r:
        return r.read()


def main():
    dest = Path("data/supplemental")
    dest.mkdir(exist_ok=True, parents=True)
    (dest / "CHECKOV-LICENSE.txt").write_bytes(download("LICENSE"))
    examples = []
    for file, field, rule in INPUT:
        path = "tests/terraform/checks/resource/aws/" + file
        raw = download(path)
        blocks = re.findall(
            r'^resource "([^"]+)" "([^"]+)" \{([^}]+)\}', raw.decode(), re.M
        )
        for kind, name, body in blocks:
            if "customer_master_key_spec" in body:
                continue
            found = re.search(r"\b" + field + r"\s*=\s*(true|false)", body, re.I)
            if not found:
                continue
            wrong = found.group(1).lower() == "false"
            alias = f"fixture{len(examples) + 1}"
            normalized = re.sub(r"\b(True|False)\b", lambda m: m[0].lower(), body)
            text = f'resource "{kind}" "{alias}" {{' + normalized + "}\n"
            ref = (
                re.sub(r"(\b" + field + r"\s*=\s*)false", r"\g<1>true", text)
                if wrong
                else None
            )
            examples.append(
                dict(
                    sample_id="PUB-" + alias,
                    source="Checkov test fixtures 3.4.15",
                    license="Apache-2.0",
                    source_reference=BASE + path,
                    upstream_name=name,
                    source_sha256=hashlib.sha256(raw).hexdigest(),
                    changes="Isolated one block, removed label comments, anonymized resource names and normalized Boolean case.",
                    configuration=text,
                    expected_label=wrong,
                    expected_policy="CKV_AWS_" + str(rule),
                    resource=kind + "." + alias,
                    expected_decision="ACCEPTED" if wrong else "NO_ACTION_REQUIRED",
                    category="Public " + kind,
                    approved_admin_cidr=None,
                    reference_correction=ref,
                    dataset_partition="supplemental",
                )
            )
    assert len(examples) == 6 and sum(x["expected_label"] for x in examples) == 3
    (dest / "public.json").write_bytes(json.dumps(examples, indent=2).encode())


if __name__ == "__main__":
    main()

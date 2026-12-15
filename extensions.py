"""A disjoint audit-group exercise. Keep the primary study frozen."""

from backend.policy import ADMIN_ARN, READ_ARN, scan, gate
from backend.dataset import block
from backend.engine import analyze
from backend.model import Ollama
from pathlib import Path
import json, sys
from backend.run import now


def fixtures():
    for i, name in enumerate(
        [
            "accounts",
            "finance",
            "modelrisk",
            "observability",
            "audit",
            "billing",
            "support",
            "research",
            "storage",
            "platform",
        ]
    ):
        for bad in [False, True]:
            alias = name + ("_east" if (i + int(bad)) % 2 else "_west")

            def module(arn):
                return (
                    block(
                        "aws_iam_group", alias, name=alias.replace("_", "-"), path="/"
                    )
                    + "\n"
                    + block(
                        "aws_iam_group_policy_attachment",
                        alias,
                        group="@aws_iam_group." + alias + ".name",
                        policy_arn=arn,
                    )
                )

            yield dict(
                sample_id="IA-" + alias,
                configuration=module(ADMIN_ARN if bad else READ_ARN),
                expected_label=bad,
                expected_policy="CKV_AWS_274",
                resource="aws_iam_group_policy_attachment." + alias,
                expected_decision="ACCEPTED" if bad else "NO_ACTION_REQUIRED",
                reference_correction=module(READ_ARN) if bad else None,
                dataset_partition="supplemental",
                approved_admin_cidr=None,
                category="Audit group scope",
                source="Synthetic",
                license="Internal coursework only",
                expected_properties="Keep group name, path and reference. Allow only the designated read policy.",
            )


def main():
    cases = list(fixtures())
    for c in cases:
        b = scan(c["configuration"])
        assert b["violation"] == c["expected_label"]
        assert gate(b, c["reference_correction"])["decision"] == c["expected_decision"]
    folder = Path("data/supplemental")
    folder.mkdir(exist_ok=True)
    (folder / "iam.json").write_bytes(json.dumps(cases, indent=2).encode())
    print("Verified", len(cases), "IAM reference cases")
    if "--run" not in sys.argv:
        return
    cases += json.loads((folder / "public.json").read_bytes())
    provider = Ollama()
    target = Path("experiments/supplement-" + provider.version + ".jsonl")
    with target.open("x", encoding="utf8") as out:
        for c in cases:
            results = analyze(c["configuration"], methods="ABCD", provider=provider)
            for m, r in results.items():
                out.write(
                    json.dumps(
                        dict(
                            id=c["sample_id"],
                            label=c["expected_label"],
                            expected=c["expected_decision"],
                            category=c["category"],
                            method=m,
                            at=now(),
                            **r,
                        )
                    )
                    + "\n"
                )
            out.flush()
            print(c["sample_id"], results["D"]["decision"], flush=True)
    provider.client.close()


if __name__ == "__main__":
    main()

"""Optional provider-schema audit. No plan, refresh, apply or access to AWS accounts."""

from pathlib import Path
import tempfile, json, os, subprocess, shutil, sys, hashlib
from collections import defaultdict


def main():
    exe = shutil.which(os.getenv("TERRAFORM_BIN", "terraform"))
    if not exe:
        raise SystemExit("Set TERRAFORM_BIN to the Terraform 1.12.2 executable.")
    exe = str(Path(exe).resolve())
    paths = [
        Path("data/processed/cases.json"),
        Path("data/supplemental/iam.json"),
        Path("data/supplemental/public.json"),
    ]
    cases = [r for p in paths for r in json.loads(p.read_bytes())]
    groups = defaultdict(dict)
    for r in cases:
        for field in ("configuration", "reference_correction"):
            if r[field]:
                groups[(field, r["category"])][r["sample_id"]] = r[field]
    notes = sys.argv[1:] == ["--notes"]
    if notes:
        from context_study import DATA, OUT, load

        groups.clear()
        cases = load()[0] + json.loads((DATA / "followup.json").read_bytes())["cases"]
        for c in cases:
            groups["inputs", "PostgreSQL"][c["id"]] = c["configuration"]
        for file in ["scored.jsonl", "note_scored.jsonl"]:
            for row in map(json.loads, (OUT / file).read_bytes().splitlines()):
                if row["candidate"]:
                    split = row.get("split", "original48")
                    key = f"{file} / {split} / {row['method']} / {row.get('seed', 489)}"
                    groups[key, "PostgreSQL"][row["id"]] = row["candidate"]
    for arg in [] if notes else sys.argv[1:]:
        src = Path(arg)
        for r in map(json.loads, src.read_bytes().splitlines()):
            if r["method"] == "D" and r["decision"] == "ACCEPTED":
                groups[
                    (
                        src.parent.name if src.name == "rows.jsonl" else src.stem,
                        r["category"],
                    )
                ][r["id"]] = r["candidate"]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("AWS_", "TF_"))}
    env.update(
        CHECKPOINT_DISABLE="1", TF_IN_AUTOMATION="1", AWS_EC2_METADATA_DISABLED="true"
    )
    result = []
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)

        def call(*args):
            return subprocess.run(
                [exe, *args], cwd=temp, capture_output=True, env=env, timeout=180
            )

        (work / "provider.tf").write_text(
            'terraform {\n  required_providers {\n    aws = { source = "hashicorp/aws", version = "= 5.100.0" }\n  }\n}\n',
            encoding="utf8",
        )
        plugin = os.getenv("TERRAFORM_MIRROR")
        init = call(
            "init",
            "-backend=false",
            "-input=false",
            "-no-color",
            *(["-plugin-dir=" + str(Path(plugin).resolve())] if plugin else []),
        )
        if init.returncode:
            raise RuntimeError(init.stderr.decode(errors="replace")[:700])
        versions = json.loads(call("version", "-json").stdout)
        assert versions["terraform_version"] == "1.12.2"
        for (source, category), items in groups.items():
            for i, content in items.items():
                (work / (i + ".tf")).write_text(content, encoding="utf8")
            check = call("validate", "-json")
            report = json.loads(check.stdout)
            diagnostics = [
                dict(
                    severity=d["severity"],
                    summary=d["summary"],
                    file=d.get("range", {}).get("filename"),
                )
                for d in report["diagnostics"]
            ]
            result.append(
                dict(
                    source=source,
                    category=category,
                    count=len(items),
                    valid=report["valid"],
                    errors=report["error_count"],
                    warnings=report["warning_count"],
                    diagnostics=diagnostics,
                    inputs={
                        i: hashlib.sha256(c.encode()).hexdigest()
                        for i, c in items.items()
                    },
                )
            )
            print(
                source,
                category,
                len(items),
                report["valid"],
                diagnostics[:1],
                flush=True,
            )
            for i in items:
                (work / (i + ".tf")).unlink()
    Path(
        "experiments/context/provider.json"
        if notes
        else "experiments/provider_checks.json"
    ).write_bytes(
        json.dumps(
            dict(
                versions=versions,
                scope="Per-family Terraform validate in isolated directories. No planning or resource creation.",
                checks=result,
            ),
            indent=2,
        ).encode()
    )


if __name__ == "__main__":
    main()

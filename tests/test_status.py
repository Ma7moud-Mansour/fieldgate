import json
from pathlib import Path

import pytest

from infra import status
from infra.prepare import prepare
from infra.worker import process


def stacks():
    tag = [
        {"Key": "Project", "Value": "Fieldgate"},
        {"Key": "Session", "Value": "a" * 32},
    ]
    rows = {}
    for suffix, key, value in [
        ("", "Instance", "i-example"),
        ("-data", "Bucket", "bucket"),
    ]:
        name = "fg-abcdef0123" + suffix
        rows[name] = {
            "StackName": name,
            "StackStatus": "CREATE_COMPLETE",
            "Tags": tag,
            "Outputs": [{"OutputKey": key, "OutputValue": value}],
            "Parameters": [
                {"ParameterKey": "Bucket", "ParameterValue": "bucket"},
                {"ParameterKey": "InputHash", "ParameterValue": "manifest"},
            ],
        }
    return rows


def test_inventory(monkeypatch):
    monkeypatch.setattr(
        status, "aws", lambda *args: {"Stacks": list(stacks().values())}
    )
    assert status.pairs(status.inventory())["batch"][2] == "bucket"


@pytest.mark.parametrize("missing", [True, False])
def test_incomplete_stack(missing):
    data = stacks()
    if missing:
        data.pop("fg-abcdef0123")
    else:
        data["fg-abcdef0123"]["StackStatus"] = "CREATE_FAILED"
    with pytest.raises(ValueError):
        status.pairs(data)


@pytest.mark.parametrize("mode", ["status", "lambda", "task"])
def test_no_duplicate(monkeypatch, mode):
    monkeypatch.setattr(status, "inventory", stacks)
    monkeypatch.setattr(status, "inspect_batch", lambda out: None)
    monkeypatch.setattr(status, "verify_scores", lambda *a: None)
    monkeypatch.setattr(
        status, "trial", lambda *a: pytest.fail("unexpected deployment")
    )
    if mode != "status":
        monkeypatch.setattr(
            status,
            "pairs",
            lambda s: {mode: ("demo", {"LogGroup": "logs"}, "demo", "digest")},
        )
        monkeypatch.setattr(
            status,
            "aws",
            lambda *args: {
                "DashboardBody": json.dumps({"widgets": []}),
                "MetricAlarms": [],
                "events": [],
            },
        )
    status.main(mode)


def test_live_comparison(tmp_path, monkeypatch):
    digest = prepare(tmp_path)
    blobs = {
        p.relative_to(tmp_path).as_posix(): p.read_bytes()
        for p in tmp_path.rglob("*")
        if p.is_file()
    }
    receipt = process(blobs.__getitem__, blobs.__setitem__, "ec2", digest)

    def read(service, op, *args):
        assert service == "s3api"
        if op == "get-object":
            Path(args[-1]).write_bytes(blobs[args[-2]])
            return {}
        return {
            "PublicAccessBlockConfiguration": dict.fromkeys("abcd", True),
            "Status": "Enabled",
            "Contents": [{"Key": key} for key in blobs],
        }

    monkeypatch.setattr(status, "aws", read)
    status.verify_scores("demo", "ec2", digest)
    blobs[receipt["key"]] += b" "
    with pytest.raises(ValueError, match="Log mismatch"):
        status.verify_scores("demo", "ec2", digest)

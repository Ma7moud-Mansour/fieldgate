from datetime import datetime, timedelta, timezone

import pytest

from infra import free_plan as fp


def good():
    return {
        "accountId": "sample",
        "accountPlanType": "FREE",
        "accountPlanStatus": "ACTIVE",
        "accountPlanRemainingCredits": {"amount": 10, "unit": "USD"},
        "accountPlanExpirationDate": (
            datetime.now(timezone.utc) + timedelta(days=1)
        ).isoformat(),
    }


@pytest.mark.parametrize(
    "bad",
    [
        {"accountPlanType": "PAID"},
        {"accountPlanStatus": "EXPIRED"},
        {"accountId": "wrong"},
        {"accountPlanRemainingCredits": {"amount": 4, "unit": "USD"}},
        {"accountPlanRemainingCredits": {}},
        {"accountPlanExpirationDate": "2020-01-01T00:00:00Z"},
    ],
)
def test_stop_before_launch(monkeypatch, bad):
    monkeypatch.setattr(fp, "aws", lambda *a, **k: {**good(), **bad})
    monkeypatch.setattr(
        fp.subprocess, "run", lambda *a, **k: pytest.fail("should not run")
    )
    with pytest.raises(RuntimeError):
        fp.trial("batch", "sample")


def test_read_only(monkeypatch):
    monkeypatch.setattr(fp, "aws", lambda *a, **k: good())
    monkeypatch.setattr(
        fp.subprocess, "run", lambda *a, **k: pytest.fail("should not run")
    )
    fp.trial("check", "sample")


@pytest.mark.parametrize("wrong", [True, False])
def test_owner(monkeypatch, tmp_path, wrong):
    name = "fg-0123456789-data"
    token = "f" * 32
    actions = []

    def api(service, action, *a, **k):
        actions.append(action)
        if action == "describe-stacks":
            if "delete-stack" in actions:
                return None
            return {
                "Stacks": [
                    {
                        "StackId": "stack",
                        "StackStatus": "CREATE_COMPLETE",
                        "StackName": name,
                        "Tags": [
                            {"Key": "Project", "Value": "Fieldgate"},
                            {"Key": "Session", "Value": "x" if wrong else token},
                        ],
                        "Outputs": [
                            {
                                "OutputKey": "Bucket",
                                "OutputValue": name + "-bucket-code",
                            }
                        ],
                    }
                ]
            }
        return {}

    monkeypatch.setattr(fp, "aws", api)
    if wrong:
        with pytest.raises(RuntimeError):
            fp.record(name, token, tmp_path)
        assert actions == ["describe-stacks"]
    else:
        fp.record(name, token, tmp_path)
        assert actions == ["describe-stacks", "describe-stack-events"]
        assert (tmp_path / (name + "-events.json")).exists()


def test_preserve_demo():
    from pathlib import Path

    assert "delete-stack" not in Path(fp.__file__).read_text()
    assert "Expiration" not in Path("infra/storage.yaml").read_text()
    for template in ("lambda", "compute"):
        assert "RetentionInDays" not in Path("infra/" + template + ".yaml").read_text()
    assert "deploy --disable-rollback" in Path("infra/lab.sh").read_text()

import json

import pytest

from infra import fieldgate_b4 as b

BASE = "fg-1234567890"
BUCKET = "example-bucket"


def test_template():
    data = b.template(BUCKET)
    assert len(data["Resources"]) == 4
    for row in data["Resources"].values():
        assert row["Type"] == "AWS::IAM::User"
        assert set(row["Properties"]) == {"Path", "Policies"}
        assert row["Properties"]["Policies"][0]["PolicyDocument"]["Statement"] == [
            {
                "Action": "s3:GetObject",
                "Resource": "arn:aws:s3:::example-bucket/results/ec2/*",
                "Effect": "Allow",
            }
        ]


@pytest.mark.parametrize(
    "case", ["new", "existing", "readonly", "partial", "key", "extra", "failed"]
)
def test_flow(case, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    calls = []

    def stack(name):
        if (
            name == BASE + "-members"
            and case in ("new", "readonly", "partial")
            and "create-stack" not in calls
        ):
            return None
        old = name.endswith("-reviewers")
        return {
            "StackId": name,
            "StackStatus": "CREATE_FAILED"
            if old or (name.endswith("-members") and case == "failed")
            else "CREATE_COMPLETE",
            "Tags": [{"Key": "Project", "Value": "Fieldgate"}],
            "Outputs": [
                {"OutputKey": "Instance", "OutputValue": "i-test"},
                {"OutputKey": "Bucket", "OutputValue": BUCKET},
            ],
            "Parameters": [{"ParameterKey": "Bucket", "ParameterValue": BUCKET}],
        }

    def api(service, action, *args, **kwargs):
        calls.append(action)
        if action == "describe-stack-resources":
            if args[-1].endswith("-reviewers"):
                return {
                    "StackResources": [
                        {
                            "ResourceStatus": "CREATE_FAILED",
                            "ResourceType": "AWS::IAM::User"
                            if case == "partial"
                            else "AWS::IAM::Group",
                        }
                    ]
                }
            return {
                "StackResources": [
                    {
                        "ResourceType": "AWS::IAM::User",
                        "ResourceStatus": "CREATE_COMPLETE",
                        "LogicalResourceId": x,
                        "PhysicalResourceId": "test-" + x,
                    }
                    for x in b.MEMBERS
                ]
            }
        if action == "create-stack":
            assert "--disable-rollback" in args and json.loads(
                args[args.index("--template-body") + 1]
            ) == b.template(BUCKET)
        return {
            "Account": "test",
            "AccessKeyMetadata": [{}] if case == "key" else [],
            "AttachedPolicies": [{}] if case == "extra" else [],
            "PolicyNames": [b.POLICY],
            "PolicyDocument": b.policy(BUCKET),
            "StackEvents": [],
        }

    monkeypatch.setattr(b, "find", stack)
    monkeypatch.setattr(b, "aws", api)
    monkeypatch.setattr(b, "check", lambda *a: calls.append("check"))
    if case in ("existing", "new"):
        b.main(BASE, True)
        b.main(BASE, True)
        assert calls.count("get-user-policy") == 8
    else:
        with pytest.raises(ValueError):
            b.main(BASE, case != "readonly")
    assert calls.count("create-stack") == int(case == "new")
    if case == "new":
        assert calls.index("check") < calls.index("create-stack")
    assert not any(x.startswith(("delete", "update")) for x in calls)

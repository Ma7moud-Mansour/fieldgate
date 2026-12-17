import json
import zipfile

import pytest

from infra import fieldgate_b6 as b6


def test_detect_operator_validates_cidr():
    assert b6.detect_operator("93.184.216.34/32") == "93.184.216.34/32"
    with pytest.raises(ValueError):
        b6.detect_operator("10.0.0.1/32")
    with pytest.raises(ValueError):
        b6.detect_operator("93.184.216.0/24")


def test_readonly_requires_existing_ha(monkeypatch):
    monkeypatch.setattr(b6, "find_existing_ha", lambda: [])
    with pytest.raises(ValueError, match="No HA stack found"):
        b6.main(create=False, run_load=False)


def test_existing_ha_load_and_scaleout(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(b6.Path, "home", classmethod(lambda cls: tmp_path))
    stack_name = "fg-a1b2c3d4e5"
    fleet_name = stack_name + "-Fleet-XYZ"
    endpoint = "http://fg-alb-123.eu-north-1.elb.amazonaws.com/verified"
    lb_arn = "arn:aws:elasticloadbalancing:eu-north-1:acct:loadbalancer/app/fg-alb/1111"
    tg_arn = "arn:aws:elasticloadbalancing:eu-north-1:acct:targetgroup/fg-tg/2222"

    ha_stack = {
        "StackName": stack_name,
        "StackStatus": "CREATE_COMPLETE",
        "Tags": [{"Key": "Project", "Value": "Fieldgate"}],
        "Outputs": [
            {"OutputKey": "FleetName", "OutputValue": fleet_name},
            {"OutputKey": "Endpoint", "OutputValue": endpoint},
        ],
        "Parameters": [{"ParameterKey": "Mode", "ParameterValue": "ha"}],
    }
    data_stack = {
        "StackName": stack_name + "-data",
        "StackStatus": "CREATE_COMPLETE",
        "Tags": [{"Key": "Project", "Value": "Fieldgate"}],
        "Outputs": [{"OutputKey": "Bucket", "OutputValue": "example-bucket"}],
    }

    calls = []
    state = {"scaled": False}

    def fake_aws(service, action, *args, **kwargs):
        calls.append((service, action))
        if action == "describe-stacks":
            target = args[args.index("--stack-name") + 1]
            return {"Stacks": [data_stack if target.endswith("-data") else ha_stack]}
        if action == "describe-stack-resources":
            return {
                "StackResources": [
                    {"LogicalResourceId": "Balancer", "PhysicalResourceId": lb_arn},
                    {"LogicalResourceId": "Group", "PhysicalResourceId": tg_arn},
                    {"LogicalResourceId": "Launch", "PhysicalResourceId": "lt-123"},
                ]
            }
        if action == "describe-auto-scaling-groups":
            instances = [
                {"InstanceId": "i-1", "LifecycleState": "InService", "AvailabilityZone": "eu-north-1a"},
                {"InstanceId": "i-2", "LifecycleState": "InService", "AvailabilityZone": "eu-north-1b"},
            ]
            if state["scaled"]:
                instances.append(
                    {"InstanceId": "i-3", "LifecycleState": "InService", "AvailabilityZone": "eu-north-1a"}
                )
            return {
                "AutoScalingGroups": [
                    {
                        "AutoScalingGroupName": fleet_name,
                        "MinSize": 2,
                        "MaxSize": 3,
                        "DesiredCapacity": 3 if state["scaled"] else 2,
                        "Instances": instances,
                    }
                ]
            }
        if action == "describe-target-health":
            ids = ["i-1", "i-2", "i-3"] if state["scaled"] else ["i-1", "i-2"]
            return {
                "TargetHealthDescriptions": [
                    {"Target": {"Id": i}, "TargetHealth": {"State": "healthy"}}
                    for i in ids
                ]
            }
        if action == "describe-scaling-activities":
            return {"Activities": [{"ActivityId": "act-1", "StatusCode": "Successful"}]}
        if action == "get-metric-statistics":
            return {"Datapoints": [{"Sum": 95.0, "Average": 3.0}]}
        return {"ok": True, "MetricAlarms": [], "Reservations": [], "StackEvents": []}

    def fake_load_minute(ep, duration_s=60):
        assert ep == endpoint
        state["scaled"] = True
        return {"requests": 200, "ok_200": 200, "errors": 0, "mean_ms": 18.5}

    monkeypatch.setattr(b6, "find_existing_ha", lambda: [ha_stack])
    monkeypatch.setattr(b6, "aws", fake_aws)
    monkeypatch.setattr(b6, "s3_download_results", lambda b, d: d.mkdir(parents=True, exist_ok=True))
    monkeypatch.setattr(b6, "prepare", lambda p: "0" * 64)
    monkeypatch.setattr(b6, "validate", lambda d, m: None)
    monkeypatch.setattr(
        b6,
        "probe_http",
        lambda u, timeout=5: (200, json.dumps({f"r{i}": 43 for i in range(15)}).encode(), 12.0),
    )
    monkeypatch.setattr(b6, "run_load_minute", fake_load_minute)
    monkeypatch.setattr(b6.time, "sleep", lambda s: None)

    summary = b6.main(create=False, run_load=True, max_load_minutes=3, max_scale_wait_s=5)
    assert summary["initial_healthy"] == 2
    assert summary["initial_azs"] == ["eu-north-1a", "eu-north-1b"]
    assert summary["scale_out_triggered"] is True
    assert summary["after_desired"] == 3
    assert summary["after_healthy"] == 3
    assert summary["peak_request_count_per_target"] == 95.0
    assert not any(a.startswith(("delete", "update", "terminate")) for _, a in calls)
    archive = tmp_path / f"{stack_name}-private.zip"
    assert archive.exists()
    with zipfile.ZipFile(archive) as z:
        names = set(z.namelist())
        assert {
            "summary.json",
            "load_timeline.json",
            "scaling_activities.json",
            "cw_alb_req_per_target.json",
            "before_asg.json",
            "after_asg.json",
        } <= names

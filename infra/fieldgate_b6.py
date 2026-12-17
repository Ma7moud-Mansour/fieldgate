"""Deploy or verify retained B6 HA (ALB + ASG across 2 AZs) and run a controlled load test.

Never deletes or modifies existing stacks. Checks Free Plan before provisioning.
"""

import argparse
import concurrent.futures
import ipaddress
import json
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from infra.free_plan import REGION, aws, check
from infra.prepare import prepare
from infra.status import fields, require
from infra.validate import validate

ENDPOINT_RE = re.compile(
    r"^http://[A-Za-z0-9-]+\." + re.escape(REGION) + r"\.elb\.amazonaws\.com/verified$"
)


def utc_now():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def detect_operator(explicit=None):
    if explicit:
        net = ipaddress.ip_network(explicit, strict=True)
        require(
            net.version == 4 and net.prefixlen == 32 and net.network_address.is_global,
            "Operator must be a global IPv4 /32 address.",
        )
        return str(net)
    ips = []
    for _ in range(2):
        with urllib.request.urlopen("https://checkip.amazonaws.com", timeout=8) as r:
            addr = ipaddress.IPv4Address(r.read().decode().strip())
        require(addr.is_global, "No global IPv4 client address detected.")
        ips.append(str(addr))
    require(
        ips[0] == ips[1],
        "Client egress IP varied between checks. Pass --operator <IPv4>/32 explicitly.",
    )
    return ips[0] + "/32"


def find_existing_ha():
    stacks = aws("cloudformation", "describe-stacks")["Stacks"]
    found = []
    for row in stacks:
        name = row["StackName"]
        tags = fields(row, "Tag")
        if (
            not re.fullmatch(r"fg-[0-9a-f]{10}", name)
            or tags.get("Project") != "Fieldgate"
        ):
            continue
        out = fields(row, "Output")
        if "FleetName" in out or fields(row, "Parameter").get("Mode") == "ha":
            found.append(row)
    return found


def s3_upload_dir(local_dir, bucket, prefix):
    p = subprocess.run(
        [
            "aws",
            "s3",
            "cp",
            "--recursive",
            str(local_dir),
            f"s3://{bucket}/{prefix}/",
            "--sse",
            "AES256",
            "--storage-class",
            "STANDARD",
            "--only-show-errors",
            "--region",
            REGION,
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if p.returncode:
        raise RuntimeError(p.stderr.strip())


def s3_download_results(bucket, dest):
    dest.mkdir(parents=True, exist_ok=True)
    p = subprocess.run(
        [
            "aws",
            "s3",
            "cp",
            f"s3://{bucket}/results/",
            str(dest),
            "--recursive",
            "--only-show-errors",
            "--region",
            REGION,
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if p.returncode:
        raise RuntimeError(p.stderr.strip())


def deploy_stack(stack_name, template_path, tag, params):
    cmd = [
        "aws",
        "cloudformation",
        "deploy",
        "--disable-rollback",
        "--no-fail-on-empty-changeset",
        "--stack-name",
        stack_name,
        "--template-file",
        str(template_path),
        "--capabilities",
        "CAPABILITY_IAM",
        "--tags",
        "Project=Fieldgate",
        f"Session={tag}",
        "--region",
        REGION,
        "--no-cli-pager",
    ]
    if params:
        cmd += ["--parameter-overrides", *[f"{k}={v}" for k, v in params.items()]]
    p = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=1200)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout).strip())


def stack_info(name):
    return aws("cloudformation", "describe-stacks", "--stack-name", name)["Stacks"][0]


def target_health(tg_arn):
    items = aws(
        "elbv2", "describe-target-health", "--target-group-arn", tg_arn
    )["TargetHealthDescriptions"]
    healthy = [x["Target"]["Id"] for x in items if x["TargetHealth"]["State"] == "healthy"]
    return items, healthy


def fleet_state(fleet_name):
    asg = aws(
        "autoscaling",
        "describe-auto-scaling-groups",
        "--auto-scaling-group-names",
        fleet_name,
    )["AutoScalingGroups"][0]
    in_service = [
        i["InstanceId"] for i in asg["Instances"] if i["LifecycleState"] == "InService"
    ]
    azs = sorted({i["AvailabilityZone"] for i in asg["Instances"]})
    return asg, in_service, azs


def probe_http(url, timeout=5):
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            body = r.read()
            return r.status, body, (time.monotonic() - t0) * 1000.0
    except urllib.error.HTTPError as exc:
        return exc.code, b"", (time.monotonic() - t0) * 1000.0
    except Exception:
        return 0, b"", (time.monotonic() - t0) * 1000.0


def wait_for_healthy(fleet_name, tg_arn, endpoint, min_healthy=2, max_wait_s=600, poll_s=15):
    deadline = time.monotonic() + max_wait_s
    last = None
    while time.monotonic() < deadline:
        asg, in_service, azs = fleet_state(fleet_name)
        items, healthy = target_health(tg_arn)
        last = (len(in_service), len(healthy), azs)
        print(
            f"Waiting for fleet: desired={asg['DesiredCapacity']} in_service={len(in_service)} "
            f"healthy={len(healthy)} azs={azs}",
            flush=True,
        )
        if len(healthy) >= min_healthy and len(azs) >= 2:
            status, body, _ = probe_http(endpoint)
            if status == 200 and body:
                parsed = json.loads(body.decode())
                if len(parsed) == 15:
                    return asg, items, parsed
        time.sleep(poll_s)
    raise RuntimeError(f"Fleet did not reach {min_healthy} healthy targets across 2 AZs: {last}")


def run_load_minute(endpoint, duration_s=60, workers=4, pace_s=0.75):
    """Send controlled HTTP GETs to our own ALB endpoint (~180-240 req/min)."""
    end = time.monotonic() + duration_s
    ok, err, latencies = 0, 0, []

    def one():
        return probe_http(endpoint, timeout=5)

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        while time.monotonic() < end:
            tick = time.monotonic()
            futs = [pool.submit(one) for _ in range(workers)]
            for f in futs:
                code, _, ms = f.result()
                if code == 200:
                    ok += 1
                    latencies.append(ms)
                else:
                    err += 1
            remaining = pace_s - (time.monotonic() - tick)
            if remaining > 0 and time.monotonic() < end:
                time.sleep(min(remaining, max(0.0, end - time.monotonic())))
    mean_ms = round(sum(latencies) / len(latencies), 2) if latencies else None
    return dict(requests=ok + err, ok_200=ok, errors=err, mean_ms=mean_ms)


def collect_cloudwatch(lb_arn, tg_arn, fleet_name, start_dt, end_dt, dest):
    lb_dim = lb_arn.split("loadbalancer/")[1]
    tg_dim = tg_arn.split(":", 5)[5]
    s, e = iso(start_dt), iso(end_dt)

    req_per_target = aws(
        "cloudwatch",
        "get-metric-statistics",
        "--namespace",
        "AWS/ApplicationELB",
        "--metric-name",
        "RequestCountPerTarget",
        "--dimensions",
        f"Name=TargetGroup,Value={tg_dim}",
        f"Name=LoadBalancer,Value={lb_dim}",
        "--start-time",
        s,
        "--end-time",
        e,
        "--period",
        "60",
        "--statistics",
        "Sum",
    )
    req_count = aws(
        "cloudwatch",
        "get-metric-statistics",
        "--namespace",
        "AWS/ApplicationELB",
        "--metric-name",
        "RequestCount",
        "--dimensions",
        f"Name=LoadBalancer,Value={lb_dim}",
        "--start-time",
        s,
        "--end-time",
        e,
        "--period",
        "60",
        "--statistics",
        "Sum",
    )
    in_service = aws(
        "cloudwatch",
        "get-metric-statistics",
        "--namespace",
        "AWS/AutoScaling",
        "--metric-name",
        "GroupInServiceInstances",
        "--dimensions",
        f"Name=AutoScalingGroupName,Value={fleet_name}",
        "--start-time",
        s,
        "--end-time",
        e,
        "--period",
        "60",
        "--statistics",
        "Average",
    )
    alarms = aws(
        "cloudwatch",
        "describe-alarms",
        "--alarm-name-prefix",
        "TargetTracking-" + fleet_name,
    )
    for fname, payload in [
        ("cw_alb_req_per_target.json", req_per_target),
        ("cw_alb_req_count.json", req_count),
        ("cw_asg_inservice.json", in_service),
        ("cw_alarms.json", alarms),
    ]:
        (dest / fname).write_text(json.dumps(payload, indent=2))
    peaks = [d["Sum"] for d in req_per_target.get("Datapoints", [])]
    return max(peaks) if peaks else 0.0


def archive_evidence(name, dest):
    archive = Path.home() / f"{name}-private.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(dest.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(dest))
    return archive


def main(create=False, run_load=False, operator=None, max_load_minutes=8, max_scale_wait_s=420):
    existing = find_existing_ha()
    require(len(existing) <= 1, "Multiple HA stacks found. Inspect manually.")
    if existing:
        stack = existing[0]
        name = stack["StackName"]
        require(
            stack["StackStatus"] in ("CREATE_COMPLETE", "UPDATE_COMPLETE"),
            f"Inspect incomplete HA stack {name}: {stack['StackStatus']}",
        )
        print("Reusing existing HA stack:", name, stack["StackStatus"], flush=True)
    else:
        require(create, "No HA stack found. Pass --create to provision B6 HA.")
        account = aws("sts", "get-caller-identity")["Account"]
        check(aws("freetier", "get-account-plan-state", region="us-east-1"), account)
        op_cidr = detect_operator(operator)
        print("Operator CIDR validated (/32).", flush=True)
        work = Path(".local/fieldgate")
        prepare(work)
        input_sha = (work / "input.sha").read_text().strip()
        worker_sha = (work / "worker.sha").read_text().strip()
        tag = secrets.token_hex(16)
        name = "fg-" + secrets.token_hex(5)
        vault = name + "-data"
        dest = Path(".local") / name
        dest.mkdir(parents=True, exist_ok=True)
        print("Deploying storage stack:", vault, flush=True)
        deploy_stack(vault, Path("infra/storage.yaml"), tag, {"Containers": "off"})
        data_stack = stack_info(vault)
        bucket = fields(data_stack, "Output")["Bucket"]
        (dest / "bucket.txt").write_text(bucket + "\n")
        for sub in ("raw", "processed", "code"):
            s3_upload_dir(work / sub, bucket, sub)
        (dest / "privacy.json").write_text(
            json.dumps(
                aws("s3api", "get-public-access-block", "--bucket", bucket), indent=2
            )
        )
        (dest / "versioning.json").write_text(
            json.dumps(
                aws("s3api", "get-bucket-versioning", "--bucket", bucket), indent=2
            )
        )
        print("Deploying HA compute stack:", name, flush=True)
        deploy_stack(
            name,
            Path("infra/compute.yaml"),
            tag,
            {
                "Bucket": bucket,
                "InputHash": input_sha,
                "WorkerHash": worker_sha,
                "Mode": "ha",
                "Operator": op_cidr,
            },
        )
        stack = stack_info(name)

    vault = name + "-data"
    data_stack = stack_info(vault)
    out = fields(stack, "Output")
    bucket = fields(data_stack, "Output")["Bucket"]
    fleet_name = out["FleetName"]
    endpoint = out["Endpoint"]
    require(
        fleet_name.startswith(name + "-Fleet-") and ENDPOINT_RE.fullmatch(endpoint),
        "Unexpected HA stack outputs.",
    )

    dest = Path(".local") / name
    dest.mkdir(parents=True, exist_ok=True)

    # Save CloudFormation & infrastructure configuration snapshots
    resources = aws("cloudformation", "describe-stack-resources", "--stack-name", name)[
        "StackResources"
    ]
    res_map = {r["LogicalResourceId"]: r["PhysicalResourceId"] for r in resources}
    lb_arn = res_map["Balancer"]
    tg_arn = res_map["Group"]
    lt_id = res_map["Launch"]

    (dest / f"{name}.json").write_text(json.dumps(stack, indent=2))
    (dest / f"{vault}.json").write_text(json.dumps(data_stack, indent=2))
    (dest / f"{name}-events.json").write_text(
        json.dumps(
            aws("cloudformation", "describe-stack-events", "--stack-name", name), indent=2
        )
    )
    (dest / f"{vault}-events.json").write_text(
        json.dumps(
            aws("cloudformation", "describe-stack-events", "--stack-name", vault),
            indent=2,
        )
    )
    (dest / "resources.json").write_text(json.dumps({"StackResources": resources}, indent=2))
    (dest / "alb.json").write_text(
        json.dumps(
            aws("elbv2", "describe-load-balancers", "--load-balancer-arns", lb_arn),
            indent=2,
        )
    )
    (dest / "launch_template.json").write_text(
        json.dumps(
            aws("ec2", "describe-launch-template-versions", "--launch-template-id", lt_id),
            indent=2,
        )
    )
    (dest / "scaling_policies.json").write_text(
        json.dumps(
            aws("autoscaling", "describe-policies", "--auto-scaling-group-name", fleet_name),
            indent=2,
        )
    )

    before_asg, before_targets, verified_payload = wait_for_healthy(
        fleet_name, tg_arn, endpoint, min_healthy=2
    )
    (dest / "score.json").write_text(json.dumps(verified_payload, indent=2))
    (dest / "before_asg.json").write_text(json.dumps(before_asg, indent=2))
    (dest / "before_targets.json").write_text(json.dumps(before_targets, indent=2))
    before_ids = [i["InstanceId"] for i in before_asg["Instances"]]
    (dest / "before_instances.json").write_text(
        json.dumps(aws("ec2", "describe-instances", "--instance-ids", *before_ids), indent=2)
    )

    # Validate S3 scoring outputs from both initial HA workers
    s3_download_results(bucket, dest / "results")
    prepare(Path(".local/fieldgate"))
    validate(dest / "results", "ha")

    summary = {
        "stack": name,
        "data_stack": vault,
        "region": REGION,
        "initial_desired": before_asg["DesiredCapacity"],
        "min_size": before_asg["MinSize"],
        "max_size": before_asg["MaxSize"],
        "initial_healthy": sum(
            1 for t in before_targets if t["TargetHealth"]["State"] == "healthy"
        ),
        "initial_azs": sorted({i["AvailabilityZone"] for i in before_asg["Instances"]}),
        "load_tested": False,
    }

    if create or run_load:
        load_start = utc_now() - timedelta(minutes=2)
        timeline = []
        triggered = False
        total_req = total_ok = total_err = 0
        print("Starting controlled load test against ALB /verified ...", flush=True)
        for minute in range(1, max_load_minutes + 1):
            stats = run_load_minute(endpoint, duration_s=60)
            asg, in_svc, azs = fleet_state(fleet_name)
            _, healthy = target_health(tg_arn)
            total_req += stats["requests"]
            total_ok += stats["ok_200"]
            total_err += stats["errors"]
            entry = {
                "minute": minute,
                "utc": iso(utc_now()),
                **stats,
                "desired": asg["DesiredCapacity"],
                "in_service": len(in_svc),
                "healthy": len(healthy),
                "azs": azs,
            }
            timeline.append(entry)
            print(
                f"Minute {minute}: req={stats['requests']} ok={stats['ok_200']} err={stats['errors']} "
                f"mean_ms={stats['mean_ms']} desired={entry['desired']} healthy={entry['healthy']}",
                flush=True,
            )
            if asg["DesiredCapacity"] >= 3:
                triggered = True
                break

        # Wait for 3rd instance to become InService and healthy
        deadline = time.monotonic() + max_scale_wait_s
        while time.monotonic() < deadline:
            asg, in_svc, azs = fleet_state(fleet_name)
            _, healthy = target_health(tg_arn)
            print(
                f"Post-load check: desired={asg['DesiredCapacity']} in_service={len(in_svc)} "
                f"healthy={len(healthy)} azs={azs}",
                flush=True,
            )
            if asg["DesiredCapacity"] >= 3:
                triggered = True
            if len(in_svc) >= 3 and len(healthy) >= 3:
                break
            time.sleep(20)

        after_asg, after_in_svc, after_azs = fleet_state(fleet_name)
        after_targets, after_healthy = target_health(tg_arn)
        activities = aws(
            "autoscaling",
            "describe-scaling-activities",
            "--auto-scaling-group-name",
            fleet_name,
        )
        after_ids = [i["InstanceId"] for i in after_asg["Instances"]]
        (dest / "load_timeline.json").write_text(json.dumps(timeline, indent=2))
        (dest / "after_asg.json").write_text(json.dumps(after_asg, indent=2))
        (dest / "after_targets.json").write_text(json.dumps(after_targets, indent=2))
        (dest / "after_instances.json").write_text(
            json.dumps(
                aws("ec2", "describe-instances", "--instance-ids", *after_ids), indent=2
            )
        )
        (dest / "scaling_activities.json").write_text(json.dumps(activities, indent=2))
        peak_rpt = collect_cloudwatch(
            lb_arn, tg_arn, fleet_name, load_start, utc_now() + timedelta(minutes=2), dest
        )

        # Re-download S3 results so 3rd instance score (if written) is included
        s3_download_results(bucket, dest / "results")
        summary.update(
            {
                "load_tested": True,
                "total_requests": total_req,
                "ok_200": total_ok,
                "errors": total_err,
                "scale_out_triggered": triggered,
                "after_desired": after_asg["DesiredCapacity"],
                "after_in_service": len(after_in_svc),
                "after_healthy": len(after_healthy),
                "after_azs": after_azs,
                "peak_request_count_per_target": peak_rpt,
                "scaling_activity_count": len(activities.get("Activities", [])),
            }
        )

    (dest / "summary.json").write_text(json.dumps(summary, indent=2))
    archive = archive_evidence(name, dest)
    print("SUMMARY:", json.dumps(summary), flush=True)
    print("PRIVATE EVIDENCE:", archive, archive.stat().st_size, "bytes", flush=True)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", action="store_true", help="Provision HA stack if missing and run load test")
    parser.add_argument("--load", action="store_true", help="Run controlled load test against existing HA stack")
    parser.add_argument("--operator", default=None, help="Explicit global IPv4 /32 CIDR")
    args = parser.parse_args()
    try:
        main(create=args.create, run_load=args.load, operator=args.operator)
    except (ValueError, RuntimeError) as err:
        sys.exit(str(err))

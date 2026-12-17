# AWS scoring, IAM and scaling results in eu-north-1 (Stockholm)

On 17 December 2026, nine retained CloudFormation stacks ran in Stockholm (`eu-north-1`) under an active AWS Free Plan account (`FREE / ACTIVE`, `$140.00` remaining promotional credits verified before HA deployment). EC2 batch, Lambda, ECS on Fargate and the HA EC2 fleet independently recomputed metrics for the exact same 15 archived runs (6,000 observations) and matched all local reference summaries. The earlier CloudShell experiment in `us-east-1` generated the live AWS Qwen3 0.6B model responses.

![Deployment in Stockholm](diagrams/stockholm.png)

## Verified inventory (9 `CREATE_COMPLETE` stacks)

Original private evidence archives for all deployments (`fg-b7ef374e0d-private.zip`, `fg-e2b74bed83-private.zip`, `fg-b6ab16f7f2-private.zip`, `fg-6214602bec-private.zip` and `fg-b7ef374e0d-members`) were downloaded from CloudShell to the gitignored `.local/stockholm-private/` folder and independently audited locally. Account identifiers, bucket suffixes and physical user suffixes are redacted from public artifacts.

| Rubric | Stacks / Resources | Verified measurement & evidence |
|---|---|---|
| **B2 / B3 / B5** EC2 batch | `fg-b7ef374e0d` + `fg-b7ef374e0d-data` | Private `t3.micro` (`ami-0f4ee4755de7eb299`, `eu-north-1a`, private IP only, IMDSv2 required, IAM instance profile, encrypted 10 GiB `gp3` EBS, no SSH, 4 VPC subnets across 2 AZs, S3 Gateway Endpoint). Rescored 6,000 rows in **61.84 s** and auto-stopped (`stopped`). |
| **C2 / B7** Lambda & CloudWatch | `fg-e2b74bed83` + `fg-e2b74bed83-data` | Lambda `512 MiB`, dedicated IAM role, `StatusCode 200`, rescored 6,000 rows in **1.86 s**. CloudWatch dashboard (`fg-e2b74bed83-scores`, 2 widgets: `Scoring calls and errors` and `Scoring time (ms)`), error alarm (`Errors >= 1`), and 5 CloudWatch log lines. |
| **C1** ECS Fargate & ECR | `fg-b6ab16f7f2` + `fg-b6ab16f7f2-data` | Linux amd64 Docker image built from `infra/Task.Dockerfile`, pushed to immutable private ECR (`sha256:a4652fb5987beb3b72a9439f9636fc95b05b93a7f7a4bc57458acd55ebf16b32`). Fargate task (`0.25 vCPU`, `512 MiB`, execution + task roles) exited with `exitCode: 0`, rescoring 6,000 rows in **1.01 s**. |
| **B4** Individual IAM users | `fg-b7ef374e0d-members` | After the earlier group stack (`fg-b7ef374e0d-data-reviewers`, preserved as `CREATE_FAILED`) hit an SCP explicit deny on `iam:CreateGroup`, `infra/fieldgate_b4.py` provisioned **four individual IAM users** (`Member01`–`Member04` under `/fieldgate/`). Verified `CREATE_COMPLETE`, inline policy `ReadExperimentResults` limited to `s3:GetObject` on EC2 `results/ec2/*`, `keys=0`, `login_profile=False`, `attached=0`. |
| **B6** HA ALB & Auto Scaling | `fg-6214602bec` + `fg-6214602bec-data` | Internet-facing ALB (`HTTP :80` restricted to operator `/32`) → Target Group (`HTTP :8080 /health`) → Launch Template (`t3.micro`, AL2023, encrypted 10 GiB `gp3`, IMDSv2, no SSH) → Auto Scaling Group (`Min 2, Desired 2, Max 3`) across `eu-north-1a` and `eu-north-1b`. Target Tracking (`ALBRequestCountPerTarget = 20`). |

## B6 controlled load test & scaling evidence

On 17 December 2026 (`19:43–19:51 UTC`), `infra/fieldgate_b6.py` ran a 6-minute controlled HTTP load test against our own ALB `/verified` endpoint:

- **Before load:** `Desired=2`, `InService=2`, `Healthy=2` across `eu-north-1a` and `eu-north-1b`; both initial workers independently verified all 15 runs / 6,000 rows into private versioned S3 (`12.69 s` and `12.83 s`).
- **During load:** **1,920 / 1,920 HTTP 200 OK** (`0` errors, mean latency `7.58–8.85 ms` per minute).
- **CloudWatch metric & alarm:** `AWS/ApplicationELB RequestCountPerTarget` rose `0.0 → 122.5 → 154.0 → 156.0` req/target/min (peak `156.0` vs. threshold `20.0`). `TargetTracking-...-AlarmHigh` transitioned to **`ALARM`**.
- **Scale-out (`2 → 3`):** At `19:49:06Z` Auto Scaling launched a third `t3.micro` instance; it verified all 6,000 rows in **`13.53 s`** (`19:49:32Z`), passed `/health`, and brought the fleet to **3/3 `InService` and `Healthy`** across both AZs (`Status: Successful`).
- **Automatic scale-in (`3 → 2`):** After idle, `TargetTracking-...-AlarmLow` transitioned to `ALARM` at `20:07:47Z` and cleanly terminated the temporary third instance (`20:07:58Z–20:13:40Z`, `Status: Successful`), retaining two healthy targets across `eu-north-1a` and `eu-north-1b` for the live demonstration.

## Cost and retention

All 9 stacks are retained through the Monday 21 December 2026 discussion (no auto-cleanup). Keeping the HA stack (one ALB, two `t3.micro` instances, and two 10 GiB `gp3` volumes) live for four days costs roughly `$1.20/day` (`~$4.80` total), covered entirely by the verified `$140.00` Free Plan promotional credits with zero out-of-pocket expenses.

## Redacted Console & CLI evidence

See `evidence/09_stockholm/` for redacted AWS Console captures (`stockholm_cloudformation.jpg`, `stockholm_asg_activity.jpg`, `stockholm_targets.jpg`, `stockholm_asg_details.jpg`, `stockholm_cloudwatch.jpg`) and verified text summaries (`stockholm.txt`, `fargate.txt`, `iam-review.txt`, `b4_members.txt`, `b6_ha_scaling.txt`).

## Recheck during the live demonstration

In CloudShell (`eu-north-1`), run `cd ~/fieldgate && python3 -m infra.status` to inspect retained stacks and verify S3 receipts without provisioning. Open the Stockholm AWS Console to show:
1. **CloudFormation → Stacks** (9 `CREATE_COMPLETE` stacks)
2. **IAM → Users** (`Member01`–`Member04`, 0 access keys, scoped inline policy)
3. **EC2 → Auto Scaling Groups → Activity** (`2 → 3 → 2`) and **Target Groups** (`2/2 Healthy` across 2 AZs)
4. **CloudWatch → Dashboards → `fg-e2b74bed83-scores`**

# Fieldgate scoring lab

On 17 December 2026, EC2, Lambda and Fargate independently recomputed the metrics for 15 archived runs in Stockholm. Each checked the same 6,000 observations against the reference summaries. The earlier CloudShell experiment in us-east-1 generated the AWS model responses. See [the deployment record](STOCKHOLM.md). The diagram below is the separate optional Academy design.

![Proposed regional architecture](diagrams/proposed_lab.png)

## What the new job computes

The worker receives the raw and processed cases plus archived observations from 15 complete experiments. It checks the manifest, every file digest, the 100 evaluation IDs per run and the resource and policy labels. It matches each C proposal to its D counterpart. It computes method metrics from 6,000 rows with backend/metrics.py, writes a distinct results object, verifies its bytes and records a receipt in logs/. The driver compares all returned metrics with the independent run summaries. Only the driver receives those summaries. Timings inside the historic rows belong to the original runs. The new receipt times rescoring only. This job does not generate new model responses.

## Reproduce without AWS

From the repository root use Python 3.12. The first two commands use the standard library alone. The zip includes only selected source, cases, records, templates and instructions.

```powershell
py -3.12 -m infra.prepare
py -3.12 -m infra.bundle
.venv\Scripts\python.exe -m pytest tests/test_lab.py -q
```

In a separate disposable Python environment, install `cfn-lint==1.63.0` and `moto[s3]==5.2.7`. Run `cfn-lint -r us-east-1 -t infra/*.yaml` and `python -m infra.mock_lab`. These checks never provision resources. The EC2 test substitutes local files for the AWS CLI. Moto exercises the handlers in memory. No image build, account permission or live scaling proof follows from those tests.

## Retained personal Free Plan demo in Stockholm

Use AWS CLI v2 with a temporary login, Python 3.12 and Bash. Select the intended profile and verify the active account privately before starting. Use a dedicated shell. In CloudShell use its existing identity. The Free Plan runner calls the [AWS plan API](https://docs.aws.amazon.com/cli/latest/reference/freetier/get-account-plan-state.html) before each mode. It requires FREE, ACTIVE, matching identity, two hours remaining and at least USD 5 in credits. These conservative thresholds do not impose a cost cap. Credit reports may lag. Never upgrade the plan to bypass a service restriction.

```bash
python3 -m infra.free_plan check
python3 -m infra.free_plan batch
python3 -m infra.free_plan lambda
```

Check each result before starting another mode. The optional ha mode allows HTTP only from the current client IPv4 and runs a bounded load test. The task mode requires Docker. Each run creates a new pair of stacks. The runner saves private evidence in the home folder and keeps the stacks after success or failure. The batch instance stops after processing and retains its EBS volume. S3 versions and logs have no automatic expiration in these templates. Review usage regularly. Avoid repeating deployments. Wait until the discussion to run HA because the load balancer and fleet consume credits continuously and Auto Scaling may replace or terminate instances. Keep the evidence archives private. Never use the old auto-cleanup revision for a retained demo.

## Check a retained demo and add scoring services

From the checkout in Stockholm, run `python3 -m infra.status` for a read-only inspection. The account needs permission to describe stacks and EC2 resources and read the experiment objects. A stopped instance is expected. The check compares each result with the corresponding S3 receipt and all 15 reference summaries. No deployment takes place by default.

Use `python3 -m infra.status lambda` to add the Lambda job, dashboard, logs and alarm. Use `python3 -m infra.status task` for the Docker, ECR and Fargate job with a working Docker daemon. Each command checks existing stacks first, skips a completed matching mode and rechecks the Free Plan before deployment. Run one command at a time. A failed or incomplete stack requires inspection. Do not rerun the original batch command. These commands never initiate a load test or provision user identities.

## Individual project readers

The Stockholm group attempt stopped at an explicit denial of iam:CreateGroup. The group-based reviewers mode below is for a separately authorized Academy environment. Leave that failed Stockholm stack intact. The [AWS account guide](https://docs.aws.amazon.com/accounts/latest/reference/sign-up-for-aws.html) describes programmatic IAM users in project accounts. Console access uses a separate identity mechanism.

In CloudShell set EC2_STACK to the retained EC2 stack name. Use `python3 -m infra.fieldgate_b4 "$EC2_STACK" --create` once in the authorized project. Omit --create to verify without provisioning. This command checks the existing resources and Free Plan before requesting a new stack. It provisions four individual users under /fieldgate/ with s3:GetObject limited to the EC2 results prefix. It does not create a group, issue credentials, change organization policies, update existing stacks or initiate deletion. Map Member01 through Member04 in order to the four team members in the private report. Keep physical identifiers private.

Check for four CREATE_COMPLETE users and four policy and key checks. CloudFormation success alone does not establish that anyone signed in. Use the saved verification file under .local for the rubric. If a permission is denied, retain the failure status and inspect it with the authorized account administrator.

## Authorized Academy session only

Keep the default offline mode unless the lab administrator confirms that every selected resource and request is included at no personal charge. The scripts cannot check price eligibility or remaining credits. They do not impose a spending limit. Do not proceed with unknown coverage. Verify permission to use CloudFormation, pass scoped roles and create the specified resources. The region is us-east-1. No hosted model key is needed. Do not share credentials, private keys or console output publicly.

Upload `.local/fieldgate-lab.zip` from the source build to a fresh CloudShell directory. In the supplied offline pack the same file is in 07_Documentation. Extract it in an empty directory. Check the active Academy identity privately. The default check makes no AWS requests.

```bash
unzip -q fieldgate-lab.zip -d review
cd review
bash infra/lab.sh check
```

For an approved live mode only, set LAB_ACCOUNT locally to the expected 12-digit training account number from the lab portal. Set INCLUDED_LAB to confirmed only after checking entitlement. The account number is an identity check. Use the lab's temporary login. Never create a long-lived access key for the worker. Use one mode at a time. Each compute mode creates a new pair of stacks with a random fg- prefix. Record their names immediately, including on failure. Do not retry until previous resources are accounted for.

| Command | Work and evidence |
|---|---|
| `bash infra/lab.sh batch` | Run a private EC2 job, stop at completion, save the instance, volume and console descriptions, then compare the returned results. If an existing approved key pair is required, set KEY_NAME to its name. No SSH port is open. |
| `bash infra/lab.sh lambda` | Invoke one function with a dedicated role, 512 MiB and a 90 s timeout, then fetch application logs, dashboard configuration and the error alarm. Save a dated console capture after metrics arrive. |
| `bash infra/lab.sh ha` | Set OPERATOR to the actual demo client's public IPv4 /32. An ALB returns anonymous numeric scores only. It accepts HTTP from that single address. No HCL, identifiers or credentials may be submitted. |
| `bash infra/lab.sh task` | Requires Docker with Linux amd64 build support. Build the scoring image, push to an immutable ECR tag, run a single Fargate task and check its exit status and S3 output. The task uses a public subnet for registry and log access with no inbound rule. |
| `bash infra/lab.sh reviewers` | Only for a lab that allows individual IAM users and has explicitly authorized them. Set FG_DATA_STACK to an existing Fieldgate storage stack and TEAM_IAM to approved. The optional stack assigns four separate read-only identities to a group. No login profiles, passwords or keys are issued. The lab admin handles individual enrollment. Otherwise retain the lab identities and document the restriction. |

### Network, storage and compute decisions

The [launch template](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-ec2-launchtemplate.html) resolves a regional x86-64 Amazon Linux 2023 AMI via SSM. Keep the resolved ID from the instance. A t3.micro in standard CPU credit mode is a candidate for this sequential, CPU-only scoring workload. Each pass holds a single run in memory. It never loads model weights. Measure actual CPU and memory before wider use. The encrypted 10 GiB gp3 root volume holds the OS, code and temporary files. It deletes on termination. The worker uses the [included AWS CLI](https://docs.aws.amazon.com/linux/al2023/ug/awscli2.html), IMDSv2 and an instance profile. Access is limited to the study bucket and role-specific output prefixes.

The VPC spans the first two account-visible AZs. Public subnets route via the internet gateway. Private workers lack public addresses and default internet routes. Their [S3 gateway endpoint](https://docs.aws.amazon.com/vpc/latest/privatelink/vpc-endpoints-s3.html) provides access to the regional study bucket without NAT. The bucket blocks public access, enforces TLS, encrypts data and uses versioning to recover overwritten inputs. S3 Standard supports immediate read-back during short trials. Preserve the stacks through the discussion.

For HA, run `bash infra/load.sh STACK_NAME` from the designated /32 with the same authorized account. It makes one bounded request per second for five minutes and observes the fleet for three more. The [scaling policy](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-autoscaling-scalingpolicy.html) targets 20 requests per target per minute with 2 to 3 workers. Check that two healthy targets span two AZs and record actual capacity changes and successful events. If the response stays flat, report that outcome. The script cannot guarantee scale-out. Check credit usage throughout the demo.

The [Lambda logs](https://docs.aws.amazon.com/lambda/latest/dg/monitoring-cloudwatchlogs.html) contain structured job receipts. The dashboard tracks invocations, errors and duration. The alarm watches for one error in a minute. Fargate uses its own log group and task role. Keep evidence under the private .local folder. Never publish account IDs, key names or endpoints.

### Optional S3 path for fresh inference

For a separately approved live CloudShell run using the full project, prepare fieldgate-live.zip per AWS_DEPLOYMENT.md. In the same approved account, set FG_DATA_STACK to the existing Fieldgate data stack and keep the two account safeguards set. The updated deployment/live.sh transfers the fresh raw modules and processed cases through S3, hashes and reads them back before starting FastAPI. It also verifies the three fresh artifacts in results/live/RUN_ID. Without FG_DATA_STACK the historical behavior remains unchanged. The archived run c62bc4d7cf26 never used this new path.

### After the discussion only, with the owner's approval

Save receipts and dated evidence first. Confirm each stack name and its Fieldgate project tag. In CloudFormation delete the specific compute stack and any optional reviewer stack, then wait for DELETE_COMPLETE. For failed deployments inspect stack events and check the stopped instance, attached volumes, load balancer, group and tasks. Stopping an instance alone leaves storage. In the dedicated study bucket only, remove lab data including noncurrent versions and delete markers after preserving the evidence. For the task mode remove only the study image from its dedicated ECR repository. Delete that run's data stack and verify that the roles, network, logs, S3 bucket and registry are gone. Keep unrelated resources and pre-existing key pairs untouched. End the lab through its controls.

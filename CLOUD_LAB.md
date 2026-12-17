# Fieldgate scoring lab

The observed cloud runs used CloudShell. The new templates below are a proposed deployment. The scoring code has run offline and against a simulated S3 API. No EC2, Auto Scaling, Lambda, ECR, Fargate, CloudWatch or CloudFormation deployment is claimed. The lab code never applies the example Terraform.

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

## Temporary personal Free Plan trial in Stockholm

Use AWS CLI v2 with a temporary login, Python 3.12 and Bash. Select the intended profile and verify the active account privately before starting. Use a dedicated shell. In CloudShell use its existing identity. The Free Plan runner calls the [AWS plan API](https://docs.aws.amazon.com/cli/latest/reference/freetier/get-account-plan-state.html) before each mode. It requires FREE, ACTIVE, matching identity, two hours remaining and at least USD 5 in credits. These conservative thresholds do not impose a cost cap. Credit reports may lag. Never upgrade the plan to bypass a service restriction.

```bash
python3 -m infra.free_plan check
python3 -m infra.free_plan batch
python3 -m infra.free_plan lambda
```

Check each result before starting another mode. The optional ha mode allows HTTP only from the current client IPv4 and runs a bounded load test. The task mode requires Docker. Each creates a separate temporary stack pair in eu-north-1. On exit the script attempts to remove only stacks tagged for this unique session, including versions in the newly created study bucket and the study image. Private evidence archives are written to the user home folder. Keep them out of Git. Confirm both removal receipts. If interrupted or cleanup fails, inspect the printed stack names and follow the cleanup section immediately. Do not repeat a failed deployment before checking for remaining resources. This runner creates no personal IAM users.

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

The VPC spans the first two account-visible AZs. Public subnets route via the internet gateway. Private workers lack public addresses and default internet routes. Their [S3 gateway endpoint](https://docs.aws.amazon.com/vpc/latest/privatelink/vpc-endpoints-s3.html) provides access to the regional study bucket without NAT. The bucket blocks public access, enforces TLS, encrypts data and uses versioning to recover overwritten inputs. S3 Standard supports immediate read-back during short trials. Lifecycle rules reduce retention. Remove the stacks promptly after evidence capture.

For HA, run `bash infra/load.sh STACK_NAME` from the designated /32 with the same authorized account. It makes one bounded request per second for five minutes and observes the fleet for three more. The [scaling policy](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-autoscaling-scalingpolicy.html) targets 20 requests per target per minute with 2 to 3 workers. Check that two healthy targets span two AZs and record actual capacity changes and successful events. If the response stays flat, report that outcome. The script cannot guarantee scale-out. Delete the HA compute stack immediately after inspection.

The [Lambda logs](https://docs.aws.amazon.com/lambda/latest/dg/monitoring-cloudwatchlogs.html) contain structured job receipts. The dashboard tracks invocations, errors and duration. The alarm watches for one error in a minute. Fargate uses its own log group and task role. Keep evidence under the private .local folder. Never publish account IDs, key names or endpoints.

### Optional S3 path for fresh inference

For a separately approved live CloudShell run using the full project, prepare fieldgate-live.zip per AWS_DEPLOYMENT.md. In the same approved account, set FG_DATA_STACK to the existing Fieldgate data stack and keep the two account safeguards set. The updated deployment/live.sh transfers the fresh raw modules and processed cases through S3, hashes and reads them back before starting FastAPI. It also verifies the three fresh artifacts in results/live/RUN_ID. Without FG_DATA_STACK the historical behavior remains unchanged. The archived run c62bc4d7cf26 never used this new path.

### Stop and account for resources

Save receipts and dated evidence first. Confirm each stack name and its Fieldgate project tag. In CloudFormation delete the specific compute stack and any optional reviewer stack, then wait for DELETE_COMPLETE. For failed deployments inspect stack events and check the stopped instance, attached volumes, load balancer, group and tasks. Stopping an instance alone leaves storage. In the dedicated study bucket only, remove lab data including noncurrent versions and delete markers after preserving the evidence. For the task mode remove only the study image from its dedicated ECR repository. Delete that run's data stack and verify that the roles, network, logs, S3 bucket and registry are gone. Keep unrelated resources and pre-existing key pairs untouched. End the lab through its controls.

# AWS Academy runbook

## Live CloudShell generation

Use only an included Academy session in us-east-1. No personal account or external inference key is needed. Run `py -3.12 scripts/fieldgate.py deploy` from the installed local checkout, then upload `fieldgate-live.zip` via CloudShell Actions. Use a fresh directory. This archive contains source and dependencies listed by name, with no stored answers.

```bash
unzip -q fieldgate-live.zip -d live
cd live
ACADEMY_SANDBOX=yes bash deployment/live.sh
sha256sum live-results.zip
pwd
```

The script prepares Python 3.12, extracts CPU libraries from the [Ollama Linux distribution](https://docs.ollama.com/linux), downloads qwen3:0.6b, generates the original set and starts Ollama on 11439 and FastAPI on 8080, both on loopback. The client checks the index, health, four analyses and the full experiment. Preserve the ZIP via Actions → Download file using the printed absolute path. Compare its digest to the terminal value. Progress is visible in live.log. Inspect ollama.log and web.log for startup faults. Exit traps stop both servers. The model cache is temporary. Allow ample time for downloads plus the measured 18 min 23 s run.

On 15 December UTC the live job `c62bc4d7cf26` used two logical CPUs, 3,798 MiB visible RAM and Python 3.12.16. All 100 cases completed without inference errors. The downloaded ZIP SHA-256 was `0a19ebf09974aaa71138c51f00ebf8cc1c7fe97ec8c9666b6c07fe9608722253`. It contains live.log and the three result files. This job ran independently of S3.

The initial CPU extraction omitted required library links. Preserving those links fixed the 0.6B startup. An optional 4B pilot encountered process termination and a timeout. On the final load attempt a reduced 512-token context and batch size 32 still ended in HTTP 500 with the model process killed. The specific cause was unconfirmed. The 4B evaluation is local only.

## Separate S3 replay deployment

On 15 December 2026 the Academy sandbox ran the data pipeline and a loopback FastAPI deployment in AWS CloudShell, us-east-1. The lab supplied a federated IAM session. CloudShell exposed Amazon Linux, two logical CPUs, 3,820 MiB and Python 3.12.16 in the study environment. There is no user-selected EC2 instance type. That Academy session did not start EC2, provision an inference endpoint, buy a monitoring plan or open an inbound port. The local browser uses a separate server. [CloudShell restrictions](https://docs.aws.amazon.com/cloudshell/latest/userguide/limits.html) explain the private execution model.

The cloud job uploaded synthetic modules and the recorded B and C response metadata, fetched them, regenerated the dataset, checked its digest and repeated parsing, static assessment, candidate construction, validation, gate decisions and aggregation. It wrote and fetched the results and a receipt. The model ran earlier on Windows. Replaying a stored response omits generation latency. CloudShell served the interface on loopback and completed an HTTP demonstration using saved inference.

## Reproduce the storage replay

Use only an included educational session with CloudShell and S3 in us-east-1. A personal or other metered account is outside this runbook. Stop if lab access, the included allocation or permissions are unavailable. There is no need to give this package payment details or credentials.

1. On the local source tree, run `py -3.12 scripts/fieldgate.py verify` then `py -3.12 scripts/fieldgate.py deploy`. Use `python3.12` on Linux. This creates `fieldgate.zip` containing a fixed list of code, inputs and archived model responses. Both ZIPs ship in the delivery source archive. Regenerate them in the technical checkout.
2. In an active Academy console select N. Virginia. Open CloudShell. In a fresh home folder use Actions → Upload file and choose the inner `fieldgate.zip`. Use an unused directory name for each repeat.
3. Run the commands below. The batch creates a fresh bucket, so execute the batch once per demonstration. The application starts only after the job succeeds.

```bash
unzip -q fieldgate.zip -d fieldgate
cd fieldgate
ACADEMY_SANDBOX=yes bash deployment/cloud.sh
bash deployment/start.sh
```

The batch logs to `session.log`. Expect FIELDGATE COMPLETE, a new run identifier and five verified corrections for this archive. The convenience wrapper records the service PID, waits for health and runs `python3 deployment/demo.py`. For the directly tested preview path use the following after the batch instead of the start wrapper.

```bash
bash deployment/preview.sh > preview.log 2>&1 &
echo $! > preview.pid
tail -n 12 preview.log
curl -fsS http://127.0.0.1:8080/api/health
python3 deployment/demo.py
```

Wait for the Uvicorn startup message before the HTTP commands. The health response should have `replay=true`. A missing Ollama server in CloudShell is expected. The four recorded inputs should yield one each of ACCEPTED, REJECTED, NEEDS_CONTEXT and NO_ACTION_REQUIRED. For replay, select unchanged evaluation inputs with seed 489. A works on supported custom inputs. The preview binds only to 127.0.0.1. The original session received the preview separately. The distribution combines both parts and includes the PID wrappers.

## Inspect, preserve and shut down

```bash
bucket=$(python3 -c 'import json; print(json.load(open("receipt.json"))["bucket"])')
aws s3 ls "s3://$bucket/" --recursive --summarize
aws s3api get-public-access-block --bucket "$bucket"
sha256sum cloud-evidence.zip
pwd
bash deployment/stop.sh
```

Download `cloud-evidence.zip` and `session.log` with Actions → Download file using their absolute paths under the directory printed by pwd. Compare the ZIP digest locally with `Get-FileHash cloud-evidence.zip` or `sha256sum cloud-evidence.zip`. Save console captures before ending the session. For a restart run `bash deployment/start.sh` without repeating the storage job. The batch exits by itself. The stop script targets only its recorded API process. End the temporary Academy lab through the lab controls after preserving the run and confirming no other work needs it. Stopping the API alone does not remove stored objects. The original sandbox was time-limited. Treat its bucket names as historical.

## Permissions, failures and observability

The operator needs access to CloudShell and permission for S3 CreateBucket, GetBucketPublicAccessBlock, PutObject and GetObject. Listing for inspection needs ListBucket. The script verifies the bucket's four public-access controls and requests SSE-S3 AES256 for every upload. It uses boto3's default credential chain and creates no identity, key, policy or role. The lab controls the actual breadth of the federated role. Avoid broadening access if a permission is denied.

The bootstrap uses pip --target for uv if missing, then an isolated environment under /tmp. If an upload, digest or API check fails, preserve the log, check the dataset version, package contents, session validity and region. Do not treat a partial run as complete. The terminal captures, process telemetry and receipt provide monitoring. No CloudWatch dashboard was used.

## Resource and cost record

Ten S3 objects totaled 1,295,067 bytes. The receipt lists nine prior items because it was written last. For a three-hour illustration at the [S3 Standard rates](https://aws.amazon.com/s3/pricing/) used in the study, the calculation is `10 × 0.005 / 1000 + 10 × 0.0004 / 1000 + 1295067 / 10^9 × 0.023 × 3 / 730` dollars, approximately $0.00005412. It includes ten writes and ten verification reads. Bucket control operations, console browsing, network transfer and local power are outside the calculation. [CloudShell pricing](https://aws.amazon.com/cloudshell/pricing/) lists no separate CloudShell charge. The lab did not expose an invoice or credit balance. No per-method charge can be inferred. Only the Academy environment was used.

## Stockholm and optional fresh storage

On 17 December 2026, EC2, Lambda and Fargate independently recomputed the metrics for 15 archived runs in Stockholm. Each checked the same 6,000 observations against the reference summaries. The earlier CloudShell experiment in us-east-1 generated the AWS model responses. See [the deployment evidence](STOCKHOLM.md).

The [lab kit](CLOUD_LAB.md) separates optional EC2, Lambda and container scoring from the historic generation runs. The optional FG_DATA_STACK setting adds read-back and persistence to a future live inference run. Leave it unset to reproduce the original path. No evidence of the proposed deployment has been substituted for the original receipts.

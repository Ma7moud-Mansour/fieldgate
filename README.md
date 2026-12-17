# Fieldgate

Fieldgate checks small AWS Terraform modules, asks Qwen3 to select a scoped edit and compares the proposal with the original. Only an accepted D decision enables Terraform export. The application checks educational examples and one public GOV.UK key definition. Never deploy these examples.

## Start here

From an extracted copy on Windows with Python 3.12 and [Ollama](https://ollama.com/download), run

```powershell
py -3.12 scripts/fieldgate.py install
py -3.12 scripts/fieldgate.py verify
ollama pull qwen3:4b
py -3.12 scripts/fieldgate.py app
```

Open [Fieldgate](http://127.0.0.1:8489) or the [API reference](http://127.0.0.1:8489/docs). In Analyzer select TF-03b2bfc, D and Run analysis. Inspect the S3 diff and reference check. Try TF-6ea3c1f without a subnet to see why the system withholds an edit.

For Linux substitute `python3.12` and `.venv/bin/python`. Without Ollama, use method A or `.venv\Scripts\python.exe replay.py` to rerun four local audits on stored replies. Verification requires no AWS credentials. Keep the server on loopback.

## Results on 100 cases

| Run | Model and schema | B verified | C and D verified | D detection F1 | Coverage | C proposals withheld by D |
|---|---|---:|---:|---:|---:|---:|
| AWS live `c62bc4d7cf26` | Qwen3 0.6B v2 | 27/59 | 43/59 | 0.850 | 100% | 38 |
| Windows `afc6ebf866b9` | Qwen3 4B v3 | 51/59 | 59/59 | 1.000 | 97% | 0 |

A is Checkov, B uses one prompt, C adds policy context and D enforces the gate on C's proposal. A identified all 65 violations and 35 controls. Six violations lacked approval. The AWS gate blocked two new policy failures and 36 unchanged proposals. The earlier S3 replay `bfffeab7b6f3` used stored v1 answers and verified five edits. It is a separate experiment.

These are exploratory results on repeated templates. The second label review is automated and shares authorship. Model size, prompt and host changed together. Three local abstentions remain outside F1.

## What changes when rules compete directly?

In Analyzer, choose **R · Rule repair** for deterministic repair or **D · Full gate** for contextual inference. The Experiments page displays a separate local comparison beneath the recorded A–D runs. R reproduced all 100 local D outcomes and all 59 accepted edits using the same scanner, approved context and gate, in 0.544 seconds with no inference.

On five-resource PostgreSQL inputs, select the correct source group from a written approval or ask for clarification. These are offline, review-only proposals. No text-based suggestion is authorized for export.

| Local strategy | First 48 notes | New 24 notes | Wrong edits on new 24 |
|---|---:|---:|---:|
| Explicit phrase rules | 30 | 16 | 0 |
| Qwen3 4B with HCL | 22 | — | — |
| Qwen3 4B reading the note and service names | 26 | 12 | 7 |
| Hybrid | 39 | 19 | 3 |

Counts represent correct decisions including controls and requests for clarification. The follow-up changes several inputs and is exploratory. All schema checks passed even for incorrect edits. See [the protocol and limitations](EXPERIMENTS.md#rule-repair-and-written-approvals) and [the underlying results](experiments/context). The updated release passed 491 tests (`pytest -q`). The earlier scoped coverage check measured 86%. Label checks are automated only.

## Stockholm AWS deployment (`eu-north-1`)

Nine retained CloudFormation stacks verify all cloud rubric criteria under an active AWS Free Plan (`$140.00` credits verified before HA deployment): EC2 batch (`61.84 s`, `t3.micro`, IMDSv2, encrypted 10 GiB `gp3`, auto-stopped), Lambda (`1.86 s`, CloudWatch dashboard/logs/alarm), ECS Fargate (`1.01 s`, private ECR image), four individual least-privilege IAM users (`fg-b7ef374e0d-members`, 0 keys, 0 passwords), and a two-AZ HA Application Load Balancer + Auto Scaling Group (`fg-6214602bec`, `Min 2 / Max 3`) that served `1,920/1,920` HTTP 200 requests (`7.58–8.85 ms`, peak `156.0` req/target/min) and scaled `2 → 3 → 2`. See [STOCKHOLM.md](STOCKHOLM.md) and [CLOUD_LAB.md](CLOUD_LAB.md).

![Where the checks run](diagrams/architecture.png)

## Public infrastructure example

Run `.venv\Scripts\python.exe field_example.py` with the local 4B model. The [GOV.UK KMS resource](data/field/kms.tf.txt) remains unchanged. When rotation is disabled in a separate copy, the local gate restores the exact source. See [both recorded replies](experiments/field_runs.json). Neither case enters the benchmark.

## Reproduce the study

Run `.venv\Scripts\python.exe rerun.py` for the exact model, prompt and seed map. Pass a local ID such as `afc6ebf866b9` to generate a separate repeat. Use `py -3.12 -m infra.bundle` to package the offline scoring lab. [The lab runbook](CLOUD_LAB.md) covers the new optional CloudFormation templates. [Stockholm scoring results](STOCKHOLM.md) cover the EC2, Lambda and Fargate jobs, their S3 receipts and CloudWatch monitoring.

- [Installation and troubleshooting](INSTALLATION.md) covers model digests, commands and Linux.
- [Data and annotation](DATASET.md) covers 120 original modules, 26 probes, 72 approval cases and upstream licensing.
- [Architecture and API](ARCHITECTURE.md) defines inputs, decisions and export rules.
- [AWS runbook](AWS_DEPLOYMENT.md) separates fresh inference from private S3 replay.
- [Experiments](EXPERIMENTS.md) lists runs, metrics, raw files and checks. [Testing](TESTING_REPORT.md) describes verification limits.
- [Demonstration](LIVE_DEMO_GUIDE.md) gives a six-minute walkthrough.

The technical repository excludes personal academic material. The delivery archive separately includes the paper, slides, screenshots and discussion guide. Upstream license files accompany the adapted examples and interface icons.

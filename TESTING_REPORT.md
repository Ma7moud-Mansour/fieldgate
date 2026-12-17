# Verification report

## Executed tests

The technical checkout at 909ddc8 passed 480 tests in 17.63 s. An earlier run passed 463 tests in 24.24 s. The Starlette TestClient transport emitted one deprecation warning. Earlier coverage was 86% across backend and deployment.cloud (645 statements, 90 missed). The cloud module reached 41%. Coverage excludes JavaScript, wrappers, charts and the separate provider audit. The 162-test and 324-test transcripts describe earlier versions. Additional tests exercise the rule policy, sample rejection, replay assets, API, graph and archived note results.

Run `py -3.12 scripts/fieldgate.py test` on Windows or `python3.12 scripts/fieldgate.py test` on Linux. The underlying command is `python -m pytest -q --cov=backend --cov=deployment.cloud --cov-report=term-missing` in the project environment.

| Path | Verification |
|---|---|
| Unit and dataset | 120 reference decisions, case consistency, duplicates, cross-family leakage, label mismatch, corrupt and empty inputs, prohibited fields and invalid network ranges |
| Preservation | Missing or renamed resources, hidden findings, invalid dependencies, additional policy failures, unapproved substitutions, unrelated edits and missing context |
| Provider | Malformed replies, empty output, timeout, 404, 429 and 500 responses. Tests isolate faults with controlled substitutes. |
| API and jobs | Health and state, static analysis, request bounds, duplicate methods, active lock, exports, unknown run and interrupted execution with preserved rows |
| Evidence | S3 checksum mismatch simulation, actual archived hashes, aggregate recomputation, C/D pairing, all 400 primary versus cloud rows and zero denominators |
| Extra stress study | 236 invalid variants. 131 validation failures and 105 rejections. No acceptance. These are separate from pytest counts and model trials. |

## Integration and visual checks

The first browser exercise covered desktop and narrow layouts, navigation, filtering, configuration selection, D decisions, JSON and Terraform export, upload and static rescan, experiment progress, history, result exports and cloud telemetry. The revised UI was checked with S3, IAM, missing network approval and the new results. Five current HTTP analyses returned 200 with the expected decision in each case. See live_demo_v3.csv in the delivery evidence. Earlier v1 rejected the database case that v3 repaired.

AWS verification included S3 uploads and read-back, all 400 replay decisions, the loopback API and an additional 100-case evaluation using fresh Qwen3 0.6B inference. verify.py recomputes 6,000 rows across 15 full runs and compares the live archive with the extracted files. replay.py reproduces four local v3 decisions. Separate checks covered 146 labels, 26 supplemental cases and 346 inputs to Terraform validate. See EXPERIMENTS.md for denominators.

The final paper and deck were exported through Word and PowerPoint. All five report pages and eighteen slides were visually checked. The PowerPoint validation covered native charts, font settings, notes, geometry, package integrity and reimport.

## Issues addressed and residual risks

- Conflicting HCL import packages were avoided by retaining bc-python-hcl2. The installer uses uv after the initial dependency resolution failed. Dependency checks passed.
- The lab rejected pip --user in its active environment. The tested bootstrap uses a local target. The integrated distribution adds PID wrappers. All six shell scripts passed bash syntax checks. The updated combined ZIP and wrappers were not run again in a fresh AWS session.
- Slow cold inference can delay the first response. Warm the model before presenting. The application deliberately withholds failed edits.
- Docker was unavailable. The replay file layout passed a separate smoke test, including an actual stored response through TestClient. Terraform validation ran separately from the application. No provider deployment, runtime or cross-browser compatibility claim is made. Only the Windows install and the Academy Linux execution were tested directly. Abrupt process termination may leave a run marked running. The job lock is process-local.
- A blinded review worksheet is provided. The second review was automated. Human annotation and personal contributions remain unverified.

## Lab preparation checks

The latest suite adds the external KMS control, the synthetic mutation, rejected interpolation inputs, altered input hashes and a simulated CLI transport for EC2. The denominator for the coverage number excludes the new infrastructure scripts. Four CloudFormation templates passed cfn-lint 1.63.0 for us-east-1. Moto 5.2.7 exercised the S3 round trip and two scoring handler paths. These tests concern local code only. A one-case fresh repeat with afc6ebf866b9 settings also completed. See the [lab instructions](CLOUD_LAB.md) for the image and scaling tests. See [Stockholm](STOCKHOLM.md) for the live EC2, Lambda and Fargate checks.

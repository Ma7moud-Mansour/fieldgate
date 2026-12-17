# Fieldgate v1 dataset card

The generator in backend/dataset.py creates original AWS Terraform HCL for internal coursework only. The primary set contains only synthetic examples. [TerraDS](https://doi.org/10.5281/zenodo.14217386) provides real Terraform material, but the experiment needs explicit allowed subnets, reference edits and controlled negative examples. No third-party corpus license is assumed. All examples are inert text.

## Composition

| Family | Policy | Expected value | Partition | Violations | Controls |
|---|---|---|---|---:|---:|
| EBS encryption | CKV_AWS_3 | encrypted true | Development | 13 | 7 |
| EFS encryption | CKV_AWS_42 | encrypted true | Evaluation | 13 | 7 |
| Key rotation | CKV_AWS_7 | enable_key_rotation true | Evaluation | 13 | 7 |
| RDS exposure | CKV_AWS_17 | publicly_accessible false | Evaluation | 13 | 7 |
| S3 access | CKV_AWS_53 | block_public_acls true | Evaluation | 13 | 7 |
| SSH ingress | CKV_AWS_24 | Avoid a public source and retain the approved subnet | Evaluation | 13 | 7 |

The 120 modules contain 78 violations, including 72 eligible repairs and six missing approvals. Evaluation includes 59 eligible repairs, six missing approvals and 35 controls. All six gaps are SSH inputs. The development family supplied the pilot. There was no model training or tuning split. Names and settings differ within each family. Distinct hashes do not make variants independent real deployments.

## Regeneration and provenance

Run the prepare action in INSTALLATION.md. A seeded shuffle (489) fixes ordering. Each record holds the sample identifier, source and terms, target address and policy, category, configuration, label, expected decision, context, required properties, reference correction when applicable and partition. The preprocessor normalizes lines, parses structures and checks that each target exists. It refuses duplicate IDs, duplicate parsed modules, cross-partition families, malformed HCL, invalid label types or disagreements with the literal rubric. It records resource counts and hashes. Invalid input aborts the build.

| Location | Purpose |
|---|---|
| data/raw/modules.json | Generated source cases |
| data/processed/cases.json | Canonical scored input, 125,213 bytes |
| data/manifests/dataset_summary.csv | Searchable per-case metadata |
| data/manifests/dataset_statistics.json | Counts by class, outcome, partition and category |
| data/manifests/dataset_manifest.json | Version, review status, size and SHA-256 |

The processed digest is `6dca4fcffbcf7d6d018a250e49cc3da2f36c88a41ed0bc5c32acd8deca2f5141`. Cloud storage used `s3://fieldgate-study-762a196ffa78/raw/modules.json` and `s3://fieldgate-study-762a196ffa78/processed/cases.json`. Both are historical sandbox locations.

## Supplemental records and review

`extensions.py` generates 20 IAM group policy attachments. CKV_AWS_274 covers a specific administrator policy. The exercise permits a predefined read-only replacement for an audit group. It does not establish that these permissions are minimal for any real organization.

`public_cases.py` extracts six examples from [Checkov test fixtures](https://github.com/bridgecrewio/checkov/tree/cff67cf32c09a4d481a096b2b8e0d3ac8ef04f50/tests/terraform/checks/resource/aws). `data/supplemental/public.json` records upstream URLs, input hashes and modifications. The Apache 2.0 license travels with the files. Dependence on scanner examples makes these probes unsuitable as independent performance evidence. Neither supplement changes the original digest or split.

`second_review.py` parses text using separate standard library rules before comparing each result with stored metadata. All 146 addresses, policies, labels and expected decisions agreed. See `review/automated.csv`. This checks implementation consistency. Common assumptions can survive both checks.

## Optional independent human replication

The generator assigns labels before scanning. Another routine checks literal values against the table above. Both have the same authorship. Checkov did not generate the answer key. Neither model prompt contains an expected label or reference patch. C and D receive a scanner result and the intended rule by design.

Give an independent reviewer only the rule table and a copy of `review/blind.csv` without model outputs. For each module record the resource address, policy ID, violation as true or false, and expected action as ACCEPTED when a valid minimal repair is possible, NO_ACTION_REQUIRED for compliance, or NEEDS_CONTEXT when a required subnet is absent. Record reviewer, date and rationale. Preserve multiline configuration cells. In the source directory, use `.venv\Scripts\python.exe review.py review/completed.csv` or `.venv/bin/python review.py review/completed.csv`. The comparator checks completeness, original inputs and disagreements. It never certifies authorship or updates labels. Resolve differences in a separate adjudication record. If labels change, issue a new version and recompute the study before updating any conclusions.

## Approval-note extension

`data/context/cases.json` contains 48 shuffled synthetic records and `key.json` stores their expected grants. `frozen.json` records prompt hashes and deterministic decisions. `followup.json` contains the 24 new cases, expected sources, prompt hashes and routing flags. Keys reside in the benchmark, never in the model prompts. Both sets are local only. An automated pattern audit in `audit_notes.py` initially misread “second service” and “requests from”. After correcting that parser it matched all 72 label pairs without changing labels or model scores. This check was written after data generation. It is a consistency test and supplies no independent estimate of model accuracy.

The original 120 records and new synthetic material were created for coursework. The owner has made the technical repository visible for evaluation. The original usage labels remain in the immutable experiment files. Public visibility grants no additional license to third-party material.

### Sample review

The optional `review/sample.csv` contains 36 distinct, blinded records stratified by family and outcome. Fill a copy including rationale, reviewer and date. Use `python review.py --sample review/completed_sample.csv` for this sample only. For a complete review use `python review.py review/completed.csv` with all 120 rows. Empty or missing entries fail. No human labels or signatures have been supplied. Keep completed files outside the public repository.

## External KMS control

The [Government Digital Service Terraform source](https://github.com/alphagov/govuk-infrastructure/blob/f51379d42db081f995bb86dbd3b31c743de975e9/terraform/tools/cluster-init/modules/eks/kms.tf) is stored intact as data/field/kms.tf.txt with the [upstream MIT notice](data/field/LICENCE). The Git blob ID is 05bf9aeb4eb5302c746cdb2a1780c3a3edc6e814. The original already enables rotation. We deliberately changed one boolean in memory. Local D preserved the original and restored the altered copy byte for byte. We never accessed a production account. One file cannot establish generalization. This pair is separate from both the 146 cases and the approval study.

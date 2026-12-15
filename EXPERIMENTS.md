# Experimental protocol and findings

## Inputs and methods

Use a complete source checkout or ZIP. Run `py -3.12 scripts/fieldgate.py verify` to recompute archived aggregates. For a new Windows run use the commands below. Linux uses `python3.12` in place of `py -3.12`.

```powershell
py -3.12 scripts/fieldgate.py experiment --partition development --limit 4 --seed 489
py -3.12 scripts/fieldgate.py experiment --seed 489
py -3.12 scripts/fieldgate.py experiment --seed 490
py -3.12 scripts/fieldgate.py experiment --seed 491
py -3.12 scripts/fieldgate.py challenge
py -3.12 scripts/fieldgate.py charts
```

Each invocation writes a new run ID. The chart script intentionally uses the archived IDs to reproduce the paper. To plot a different study, work on a copy and update the selected local IDs and matching evidence directory. Keep archived data immutable.

A scans the target with Checkov. B receives HCL, the target field, output contract and allowed operations. C gets policy instructions, Checkov result, relationships and any approved subnet. It tests a bundle of contextual information. D reuses the exact C response and candidate and enforces a separate gate. All proposals receive the same offline audit. Only D includes audit time in its method latency. A does not propose repairs.

## Configurations and measured effects

Temperature is zero with a 2,048 token context, 140 output tokens and at most one retry. Seed 489 defines each primary run. Check `run.json` and per-row `usage` for exact versions and parameters. The Windows host exposed 16 logical CPUs. Ollama served Q4_K_M weights locally. The small tag digest was `7df6b6e09427a769808717c0a93cadc4ae99ed4eb8bf5ca557c90846becea435`. The 4B tag is documented in INSTALLATION.md. Neither setup fine-tunes weights. The AWS generation job selected the smaller model to fit a managed CPU session.

| Location and version | IDs in seed order | B verified | D verified | D F1 | D coverage |
|---|---|---:|---:|---:|---:|
| Original 0.6B v1 | 370510ed5cc1, 88b9f996a6c9, d684f24a2d89 | 0 | 5 | .908 | 100% |
| S3 replay of first v1 run | bfffeab7b6f3 | 0 | 5 | .908 | 100% |
| Local 0.6B v2 | c65539f027d7, 1562dd234200, ed4804860ca6 | 26 | 38 | .860, .818, .818 | 100% |
| Local 4B v2 | 249a385b0f08 | 3 | 39 | .235 | 80% |
| AWS live 0.6B v2 | c62bc4d7cf26 | 27 | 43 | .850 | 100% |
| Local 4B v3 | afc6ebf866b9, ea26870018b4, 0f6879d6cd45 | 51 | 59 | 1.000 | 97% |
| Local 4B v3 timing repeats | d4e85a6c9559, 263487f7ed1c, ec9c35162ee7 | 52 | 59 | 1.000 | 97% |

All repair counts use 59 eligible cases. Each group with three IDs uses seeds 489, 490 and 491. Exclude short smoke runs and interrupted `c1299ee1365c` from all aggregates. The 4B v2 run had 20 contextual processing errors. v2 makes the current literal explicit and reorders response fields. v3 couples classification and action in one field-specific choice with a fixed explanation. This removes conflicting field combinations and limits expressiveness. The changes followed observations of evaluation results. A fresh, independently labeled holdout is needed before estimating generalization.

## Matched comparisons

| Run and method | TP, TN, FP, FN | F1 | Proposals | Preserved | New failures | Releases failing checks |
|---|---|---:|---:|---:|---:|---:|
| A, both | 65, 35, 0, 0 | 1.000 | — | — | — | — |
| AWS B | 0, 30, 5, 65 | 0 | 80 | 54 | 1 | 53 |
| AWS C | 48, 35, 0, 17 | .850 | 81 | 66 | 2 | 38 |
| AWS D | 48, 35, 0, 17 | .850 | 81 | 66 | 2 | 0 |
| Local B | 51, 28, 7, 14 | .829 | 58 | 51 | 7 | 7 |
| Local C | 62, 35, 0, 0 | 1.000 | 59 | 59 | 0 | 0 |
| Local D | 62, 35, 0, 0 | 1.000 | 59 | 59 | 0 | 0 |

Three local contextual abstentions explain why the last two matrices sum to 97. B and C releases mean proposals shown without mandatory enforcement. Only D enables a verified export in the UI. New failures describe the generated candidates before enforcement.

- **Detection.** Checkov matched the provisional labels. C sees scanner output. v2 labels can disagree with actions, explaining AWS B's 27 successful repairs despite zero true positives.
- **Repair.** AWS C gained 16 repairs over B (27.12 percentage points). Local C gained eight (13.56 points). Local D repaired 13 per family for S3, RDS, EFS and KMS plus seven SSH cases. The 54-repair improvement over v1 spans both a schema and a model change.
- **Preservation.** AWS D withheld 36 unchanged proposals and two RDS regressions. Local D had no unacceptable C proposals to block. A separate 236-edit challenge yielded 131 validation failures and 105 rejections. Of these, 46 cleared the targeted rule and 26 introduced a new policy failure. See `experiments/challenge.json`.
- **Escalation.** Both C and D escalated six of six missing approvals. Only one AWS and three local contextual choices explicitly asked for a subnet. The patcher could not use an absent approval. B escalated none in either primary run.

## Supplemental checks

Run `second_review.py` in the project environment. The separate text parser matched all 146 ground-truth records. No human adjudication occurred. Local 4B D repaired 13 violations and retained 13 controls in `experiments/supplement-bounded-v3.jsonl`. Regenerate in an isolated copy by running `extensions.py`, `public_cases.py` with network access, then `extensions.py --run` with Ollama. Preserve the existing supplemental output outside that copy first. The writer refuses to overwrite it.

For the optional schema check install Terraform 1.12.2 on PATH or set TERRAFORM_BIN. Use a local Terraform filesystem mirror via TERRAFORM_MIRROR for offline operation. Otherwise initialization downloads the pinned AWS provider 5.100.0. In a copy run

```bash
python provider_check.py experiments/results/afc6ebf866b9/rows.jsonl experiments/supplement-bounded-v3.jsonl experiments/results/c62bc4d7cf26/rows.jsonl
```

The archive records 33 validation groups by family and source. All 146 originals, 85 references, 59 local, 13 supplemental and 43 AWS accepted candidates passed. The 346 inputs include repeated content. Only initialization without a backend and schema validation run. No infrastructure was planned or applied.

## Metric definitions

The unit is one case with a fixed resource address and policy ID. The runner verifies this pair before counting. A positive prediction means violation. TP and TN are correct decisions. FP is a false alarm and FN is a missed violation. Let N be all rows for a method and K the sum of the four counts. Missing classifications and failed calls do not enter K. A zero denominator yields null or an empty CSV cell. Processing failures stay visible in errors and remain in eligible denominators. The batch status and partial rows identify interruptions.

| Measure | Computation and meaning |
|---|---|
| Coverage and abstention | K/N and (N−K)/N quantify binary decisions and omissions |
| Accuracy | (TP+TN)/K measures correctness among decisions |
| Precision, recall | TP/(TP+FP) measures reliability of flags. TP/(TP+FN) measures detection of positives with a decision. |
| F1 | 2TP/(2TP+FP+FN) combines precision and recall |
| FPR, FNR | FP/(FP+TN) and FN/(FN+TP) measure false alarms and misses |
| Resolution, acceptance | Eligible target passes or fully audited successes divided by all 59 eligible attempts, including KEEP and failures |
| Validity | Structurally rescanned candidates divided by all emitted candidates |
| Preservation | Valid edits retaining required behavior, addresses, relationships and unrelated resources divided by valid edits |
| Regression | Valid edits adding a scoped failure divided by valid edits |
| Unnecessary change | Modified valid edits failing the minimal-change test divided by valid edits |
| Escalation | Correct NEEDS_CONTEXT decisions divided by the six actual gaps. False escalations are counted separately. |
| Timing | Per-method total is the sum of row seconds. Mean is total/N. Throughput is N/total. Joint wall time is measured independently. |
| Usage | Mean inference latency uses all method calls. Token totals use reported counts. CPU seconds are process user plus system deltas. RSS is final resident memory. Cost assumptions are in AWS_DEPLOYMENT.md. |

The original v1 B produced no candidate, so its candidate rates are undefined. For the current timings see below.

## Timings and usage

| Method | Local 4B seconds per 100, mean ± sample SD | AWS 0.6B live seconds per 100 |
|---|---:|---:|
| A | 0.432 ± 0.014 | 0.291 |
| B | 74.725 ± 1.288 | 541.623 |
| C | 70.415 ± 2.149 | 559.425 |
| D | 70.682 ± 2.166 | 560.671 |

The timing series ran sequentially. Other work shared the host during the primary series (D took 186.88 s in the first run). B's verified count differed by one between the two series. These repeated measurements describe one machine and one dataset. The timing chart uses the sample SD across three repeats.

AWS generated 4,190 B and 4,229 C tokens from 16,891 and 22,264 input tokens respectively. Mean inference took 5.413 and 5.591 seconds. D reuses C. Joint time was 1,102.68 seconds or 0.091 modules/s. The Python API consumed 4.13 CPU seconds and ended at 29.48 MiB RSS excluding Ollama. The earlier S3 replay spent 0.179 seconds computing and 1.459 seconds through result storage. Its cost chart models shared S3 operations only.

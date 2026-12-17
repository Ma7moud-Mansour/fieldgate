# Architecture and decision contract

![Implemented data flow](diagrams/architecture.png)

The front end uses static HTML, JavaScript, CSS and local Lucide icons. FastAPI serves the files and JSON on one origin, which avoids a separate Node build in CloudShell. Persisted files allow a reviewer to inspect and recompute results without a database. One process holds the active job lock. There is no authentication layer, public endpoint, distributed queue or automatic recovery of an abruptly killed job.

## Data flow

1. `frontend/app.js` loads case metadata, run history and the recorded cloud receipt. The six views share the same API. File uploads populate an editable text area. Recent interactive results live in the tab. Batch outputs persist in separate directories.
2. `backend/api.py` accepts a request containing text, method and optional CIDR. `backend/policy.py` parses the bounded module in a temporary directory and converts explicit ID references to graph edges. It invokes individual installed Checkov checks. The interactive request never invokes Terraform. An offline provider audit is documented separately.
3. `backend/model.py` implements a provider protocol. Ollama receives HCL and the selected prompt through HTTP POST /api/chat. In v3, a constrained JSON decision maps to a classification, edit action and fixed explanation. Earlier v1 and v2 return the fields separately. Each request has a 45-second HTTP timeout and one retry after 0.4 seconds. Transport faults, malformed replies, empty explanations and truncated output can end in PROCESSING_ERROR. The earlier explanation can disagree with the action.
4. `backend/engine.py` shares C's inference with D. A deterministic patcher applies one selected literal. KEEP and ASK yield no patch. APPROVED uses a supplied subnet. READ_ONLY selects the agreed IAM attachment for the audit group. LOCAL_ONLY is a possible suggestion whose behavior must still match the approved subnet. Only the gate can release a verified D candidate.
5. `backend/run.py` writes rows as cases complete. `backend/metrics.py` scores each method. `charts.py` renders the frozen study. `deployment/cloud.py` uses boto3, S3 read-back checks and a recorded-response provider. `deployment/live.py` instead runs fresh B and C calls against the loopback API in CloudShell. Only the replay needs S3. See [AWS deployment](AWS_DEPLOYMENT.md).

## Decision rules

| Outcome | Interpretation |
|---|---|
| ACCEPTED | Every required check passed on a D proposal. Only this outcome enables HCL export. |
| REJECTED | A finding still needs a proposal or a checked edit violated an invariant. |
| NEEDS_CONTEXT | A public SSH rule requires a missing approved network. Supply the authorized private IPv4 subnet, /16 or narrower. |
| NO_ACTION_REQUIRED | D found no issue and no candidate. B and C use the same label for no action, even when their offline audit disagrees. |
| VALIDATION_FAILED | A proposed configuration could not be parsed or structurally validated. |
| PROCESSING_ERROR | Inference failed. Inspect usage.errors before retrying. |

A returns FINDING or NO_ACTION_REQUIRED. B and C can return PROPOSED. Invalid original inputs receive HTTP 422. A post-edit check compares the address sets, dependency edges, targeted policy, required value, extra changes, untouched parent and newly failed checks. Secondary checks cover RDS storage encryption and S3 public policies. Acceptance requires a change to exactly one intended field. A previously existing secondary issue may remain. Read the remaining findings.

## API guide

| Request | Response |
|---|---|
| GET /api/health | API state, model availability, replay flag and memory |
| GET /api/state | Cases, manifests, persisted run summaries and cloud receipt |
| POST /api/analyze | Single assessment and available candidate, usage and audit |
| POST /api/runs | HTTP 202 and job ID, or 409 when a run is active |
| GET /api/jobs/{rid} | In-memory progress for this process |
| GET /api/runs/{rid}/{asset} | run.json, rows.jsonl or comparison.csv |

Input size is limited to 6,000 characters. Use one supported target with literal values on their own lines. S3 and SSH examples include their single parent. The parser retains one opaque variable name in parentheses in a KMS description for the GOV.UK control. It never evaluates the variable. Comments, directives, computed target values, arbitrary module graphs and unknown attributes remain outside scope. This is an educational structural check. It cannot establish runtime reachability, provider acceptance, complete security or organizational compliance. No benchmark configuration should be applied.

## Rule baseline and note study

POST /api/analyze accepts R for a deterministic single-case audit. R reuses the gate and returns an action and checks, without a model request. Export of HCL remains restricted to accepted D results. The A–D batch protocol is unchanged. GET /api/state includes the frozen R comparison and follow-up counts when present. The Experiments panel displays these as separate local observations. Written grants are evaluated in offline scripts only. The owner must confirm the intended client before a real change.

## Stockholm scoring deployment

On 17 December 2026, EC2, Lambda and Fargate independently recomputed the metrics for 15 archived runs in Stockholm. Each checked the same 6,000 observations against the reference summaries. The earlier CloudShell experiment in us-east-1 generated the AWS model responses. See [observations and data flow](STOCKHOLM.md).

![Retained Stockholm architecture](diagrams/stockholm.png)

## Optional Academy design

![Proposed scoring paths, unprovisioned](diagrams/proposed_lab.png)

See [the configuration and validation limits](CLOUD_LAB.md). The new job reads 15 sets of observations, verifies input hashes and recomputes scores. It generates no new inferences. The implemented and observed CloudShell path remains the first diagram.

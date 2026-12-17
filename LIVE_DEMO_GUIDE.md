# Six-minute demonstration

## Live cloud check

Use the existing Stockholm account. Show the ECR score image and the completed ECS task. Keep the task receipt available if the console no longer displays the finished task. Run `cd ~/fieldgate && python3 -m infra.status` in CloudShell. Show the EC2 result, private storage and alarm. Open the deployed Lambda function and invoke it with {} during the demo. Show the new job receipt and application log, then run the read-only check again. Keep the stacks. This job recomputes saved scores. See [Stockholm](STOCKHOLM.md).

## Before class

Extract the source archive and run the following in PowerShell. On Linux use python3.12 in place of py -3.12.

```powershell
py -3.12 scripts/fieldgate.py install
py -3.12 scripts/fieldgate.py verify
ollama list
py -3.12 scripts/fieldgate.py app
```

Confirm that qwen3:4b is available. Warm the model using the control case. Open http://127.0.0.1:8489 and the saved AWS evidence directory. If an included Academy session is available, prepare the cloud job from AWS_DEPLOYMENT.md before the presentation. Start the live job at least 30 minutes ahead. Keep the downloaded evidence and app ready. Never present a screenshot as a live console. The original trial used provisional labels.

## Timed sequence

| Elapsed | On screen | What to explain |
|---|---|---|
| 0:00–0:40 | Overview and Dataset | 120 synthetic modules, 20 development cases, 100 evaluation cases. Point out the 65 violations and 35 controls. |
| 0:40–1:40 | Active CloudShell and S3, or identified saved evidence | Open raw/modules.json and processed/cases.json in the bucket listing. Show the run ID and checksums. Show the live job log and ZIP digest. In a prepared S3 replay session run `python3 deployment/demo.py` from the fieldgate directory. Identify saved replies explicitly. |
| 1:40–2:15 | Analyzer → TF-216e8e0 → D · Full gate → Run analysis | The S3 setting already passes. NO_ACTION_REQUIRED keeps the module unchanged. |
| 2:15–3:45 | Analyzer → TF-03b2bfc → D → Run analysis | Compare block_public_acls false with true. Scroll to the fixed v3 explanation and TRUE action. The same bucket ID, retained reference and passing checks support ACCEPTED. Export JSON and the approved .tf. Reopen it using Upload .tf and run A to check it again. |
| 3:45–4:30 | Analyzer → TF-6ea3c1f → D, subnet empty | NEEDS_CONTEXT requests the approved subnet. There is no Terraform export. Do not guess a value. |
| 4:30–5:00 | Analyzer → TF-03b2bfc → R | Compare the same one-field S3 repair with D. R needs no inference. The primary comparison matched all 59 edits. |
| 5:00–6:00 | Experiments and Cloud monitor | Contrast 43/59 live AWS with 59/59 local. The 0.179 s replay reused answers. Show the new note table, 19/24 hybrid versus 16/24 phrase rules. Point out the three wrong hybrid edits and explain the review requirement. |

## Recovery and rehearsal

- If CloudShell has expired, open the saved S3, execution, API and usage images under 06_Cloud_Evidence. Use receipt.json and the raw comparison file to support the numbers. Announce the date and recorded nature of the run.
- If Ollama is unavailable, run A live and use `.venv\Scripts\python.exe replay.py` on Windows or `.venv/bin/python replay.py` on Linux. This runs the gate locally on four stored responses. The screenshots document the original interface results.
- If a live response differs, explain its audit and switch to the named run. The study never guarantees a model action. Use the PDF deck if PowerPoint is missing.
- Before presenting, check health, rehearse all four IDs, verify the export directory, confirm cloud evidence is available offline, and ensure each speaker can explain the denominators. Keep files local and never apply the exported module.

## Updated checks for the four speakers

Before starting, confirm all four members are present. Reserve the first minute for the actual AWS console, including the current region and a running job. Show a result with its job ID and matching output in S3 if a new scoring job is authorized. Explain that the scoring job uses archived rows. A live inference demonstration requires the model process. If the lab is unavailable, explicitly identify the fallback as a recording or local run.

For a public input, paste data/field/kms.tf.txt into Analyzer and use D. The key already rotates. Change only the boolean to false in a disposable copy, check the diff and verify that the original description remains intact. For slide 17, 19 of 24 decisions were correct. Three edits were wrong and two actions were missed.

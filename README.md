# Fieldgate

Fieldgate checks small AWS Terraform modules, asks Qwen3 to select a scoped edit and compares the proposal with the original. Only an accepted D decision enables Terraform export. The application operates on educational text. Never deploy these examples.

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

![Where the checks run](diagrams/architecture.png)

## Reproduce the study

- [Installation and troubleshooting](INSTALLATION.md) covers model digests, commands and Linux.
- [Data and annotation](DATASET.md) covers 120 original modules, 26 separate probes and upstream licensing.
- [Architecture and API](ARCHITECTURE.md) defines inputs, decisions and export rules.
- [AWS runbook](AWS_DEPLOYMENT.md) separates fresh inference from private S3 replay.
- [Experiments](EXPERIMENTS.md) lists runs, metrics, raw files and checks. [Testing](TESTING_REPORT.md) describes verification limits.
- [Demonstration](LIVE_DEMO_GUIDE.md) gives a six-minute walkthrough.

The technical repository excludes personal academic material. The delivery archive separately includes the paper, slides, screenshots and discussion guide. Upstream license files accompany the adapted examples and interface icons.

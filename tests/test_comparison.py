import csv
import json
from pathlib import Path
from zipfile import ZipFile
import shutil, os, sys, subprocess
import pytest
from fastapi.testclient import TestClient
from backend.api import app
from backend.dataset import load
from backend.rules import rules_only
from compare_repairs import verify, assess
from note_ablation import inputs, score
from audit_notes import check

CASES = load()


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["sample_id"])
def test_r(case):
    result = rules_only(case["configuration"], case["approved_admin_cidr"])
    assert result["decision"] == case["expected_decision"]
    assert result["prediction"] == case["expected_label"]
    assert "usage" not in result
    assert bool(result["candidate"]) == (case["expected_decision"] == "ACCEPTED")


def test_comparison():
    verify()
    score(Path("experiments/context"), verify=True)
    check()


def test_api():
    c = TestClient(app)
    assert len(c.get("/api/state").json()["comparison"]["followup"]) == 6
    r = c.post("/api/analyze", json={"text": CASES[0]["configuration"], "method": "R"})
    assert (
        r.status_code == 200 and r.json()["decision"] == CASES[0]["expected_decision"]
    )
    assert (
        c.post("/api/analyze", json={"text": "invalid", "method": "R"}).status_code
        == 422
    )


def test_graph():
    cases, _ = inputs()
    for c in cases:
        assert assess(c, "ASK") == ("NEEDS_CONTEXT", None)
        outcomes = [assess(c, k)[0] for k in "ABC"]
        assert (
            outcomes.count("PROPOSED") == 2
            and outcomes.count("NO_ACTION_REQUIRED") == 1
        )
    broken = cases[0].copy()
    broken["configuration"] = broken["configuration"].replace(
        "security_group_id = aws_security_group.db_",
        "security_group_id = aws_security_group.bad_",
    )
    with pytest.raises(ValueError):
        assess(broken, "A")


def test_sample_rejects_blanks(tmp_path):
    base = Path.cwd()
    for name in ["data/processed/cases.json", "review.py"]:
        (tmp_path / name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(name, tmp_path / name)

    def run(*args):
        return subprocess.run(
            [sys.executable, "review.py", *args],
            cwd=tmp_path,
            text=True,
            capture_output=True,
        )

    assert run("--sample").returncode == 0
    sample = tmp_path / "review/sample.csv"
    assert sample.read_text(encoding="utf-8-sig") == (
        base / "review/sample.csv"
    ).read_text(encoding="utf-8-sig")
    assert "Incomplete review" in run("--sample", str(sample)).stderr
    assert "exactly one row" in run(str(sample)).stderr
    with sample.open(encoding="utf-8-sig", newline="") as f:
        data = list(csv.DictReader(f))
    assert len(data) == len({x["sample_id"] for x in data}) == 36


def test_replay_files(tmp_path):
    # Mirror the application files copied into the Docker image without a Docker daemon.
    for d in [
        "backend",
        "frontend",
        "data",
        "deployment",
        "experiments/results/370510ed5cc1",
    ]:
        shutil.copytree(d, tmp_path / d, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile("requirements.txt", tmp_path / "requirements.txt")
    shutil.copyfile("evidence/receipt.json", tmp_path / "receipt.json")
    subprocess.run(
        [sys.executable, "-m", "deployment.bundle", "370510ed5cc1"],
        cwd=tmp_path,
        check=True,
    )
    with ZipFile(tmp_path / "fieldgate.zip") as z:
        z.extract("answers.json", tmp_path)
    code = """from backend.api import app
from fastapi.testclient import TestClient
client=TestClient(app)
assert client.get('/api/health').json()['replay']
case=next(x for x in client.get('/api/state').json()['cases'] if x['sample_id']=='TF-03b2bfc')
r=client.post('/api/analyze',json={'text':case['configuration'],'method':'D'}).json()
assert r['decision']=='ACCEPTED' and r['usage']['recorded']
"""
    subprocess.run(
        [sys.executable, "-c", code],
        cwd=tmp_path,
        env=dict(os.environ, FIELDGATE_REPLAY="1"),
        check=True,
    )

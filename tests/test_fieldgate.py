from pathlib import Path
import json, io
import httpx, pytest
from fastapi.testclient import TestClient
from backend.dataset import load, generate, prepare, sha
from backend.policy import scan, gate, approved, parse
from backend.model import Answer, Ollama, prompt_for
from backend.engine import analyze
from backend import api, run
from backend.metrics import summarize
from deployment.cloud import roundtrip, Recorded

cases = load()
client = TestClient(api.app)


def find(i):
    return next(c for c in cases if c["sample_id"] == i)


s3 = find("TF-03b2bfc")
ssh = find("TF-6ea3c1f")
ok = find("TF-216e8e0")
db = find("TF-c4e373d")


@pytest.mark.parametrize("c", cases, ids=lambda c: c["sample_id"])
def test_reference(c):
    b = scan(c["configuration"])
    assert b["policy"] == c["expected_policy"] and b["resource"] == c["resource"]
    assert b["violation"] == c["expected_label"]
    g = gate(b, c["reference_correction"], c["approved_admin_cidr"])
    assert g["decision"] == c["expected_decision"]
    assert "expected_" not in prompt_for(c["configuration"], b, None, True)


def test_preparation(tmp_path):
    assert prepare(generate(), tmp_path)["sha256"] == sha(
        Path("data/processed/cases.json").read_bytes()
    )
    groups = [
        {c["category"] for c in cases if c["dataset_partition"] == p}
        for p in ["development", "evaluation"]
    ]
    assert not groups[0] & groups[1]
    assert len(cases) == 120


@pytest.mark.parametrize("failure", ["duplicate", "leak", "label", "corrupt"])
def test_dataset_failure(tmp_path, failure):
    rows = generate()
    if failure == "duplicate":
        rows.append(rows[0])
    elif failure == "leak":
        rows[0]["dataset_partition"] = "other"
    elif failure == "label":
        rows[0]["expected_label"] = not rows[0]["expected_label"]
    else:
        rows[0]["configuration"] = "bad{"
    with pytest.raises(ValueError):
        prepare(rows, tmp_path)


@pytest.mark.parametrize(
    "text",
    [
        "",
        " ",
        "bad{",
        'resource "x" "y" {}',
        "locals {x=5}",
        s3["configuration"] + "# checkov:skip=CKV_AWS_53",
        s3["configuration"].replace("false", '"false"'),
        s3["configuration"].replace("finance1.id", "doesnotexist.id"),
    ],
)
def test_bad_input(text):
    assert (
        client.post("/api/analyze", json={"text": text, "method": "A"}).status_code
        == 422
    )


@pytest.mark.parametrize(
    "v", ["0.0.0.0/0", "1.1.1.1/32", "10.0.0.1/24", "123", "::1/128"]
)
def test_invalid_network(v):
    with pytest.raises(ValueError):
        approved(v)


def test_invented_network():
    b = scan(ssh["configuration"])
    bad = ssh["configuration"].replace("0.0.0.0/0", "127.0.0.1/32")
    assert gate(b, bad)["decision"] == "NEEDS_CONTEXT"
    g = gate(b, bad, "10.2.0.0/24")
    assert g["decision"] == "REJECTED" and g["checks"]["Target cleared"]
    assert (
        gate(b, bad.replace("127.0.0.1/32", "10.2.0.0/24"), "10.2.0.0/24")["decision"]
        == "ACCEPTED"
    )


@pytest.mark.parametrize(
    "candidate",
    [
        s3["reference_correction"].split("\n\n")[1],
        s3["reference_correction"].split("\n\n")[0],
        s3["reference_correction"] + "# checkov:skip",
        s3["reference_correction"].replace("finance1.id", "wrong.id"),
        "bad{",
    ],
)
def test_removed_or_hidden(candidate):
    assert gate(scan(s3["configuration"]), candidate)["decision"] == "VALIDATION_FAILED"


def test_regression():
    candidate = s3["reference_correction"].replace(
        "block_public_policy = true", "block_public_policy = false"
    )
    g = gate(scan(s3["configuration"]), candidate)
    assert g["new"] == [s3["resource"] + "/CKV_AWS_54"] and g["decision"] == "REJECTED"
    assert "Minimal change" in g["failed"]


def test_unrelated():
    g = gate(
        scan(s3["configuration"]),
        s3["reference_correction"].replace("study-finance1", "renamed"),
    )
    assert "Unrelated resources intact" in g["failed"]
    assert (
        gate(scan(ok["configuration"]), ok["configuration"])["decision"] == "REJECTED"
    )


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "{}",
        "invalid",
        "null",
        '{"classification":"compliant","action":"bad","explanation":"why"}',
    ],
)
def test_malformed(raw):
    with pytest.raises(ValueError):
        Answer.model_validate_json(raw)


@pytest.mark.parametrize("code", [429, 500, 404, "empty", "timeout"])
def test_provider_failure(monkeypatch, code):
    model = Ollama()

    def reply(req):
        if code == "timeout":
            raise httpx.ReadTimeout("timeout")
        if code == "empty":
            return httpx.Response(200, json={"message": {"content": ""}})
        return httpx.Response(code)

    model.client = httpx.Client(transport=httpx.MockTransport(reply))
    monkeypatch.setattr("backend.model.time.sleep", lambda _: None)
    r = analyze(s3["configuration"], provider=model)["D"]
    assert r["decision"] == "PROCESSING_ERROR" and len(r["usage"]["errors"]) == 2


def test_call_pair():
    class Provider:
        calls = 0

        def predict(self, prompt, seed):
            self.calls += 1
            return dict(
                answer=dict(
                    classification="violation",
                    action="TRUE",
                    explanation="Block public ACLs.",
                )
            )

    p = Provider()
    results = analyze(s3["configuration"], methods="ABCD", provider=p)
    assert (
        p.calls == 2
        and results["D"]["candidate_hash"] == results["C"]["candidate_hash"]
    )
    assert results["D"]["decision"] == "ACCEPTED"


def test_storage_hash():
    class Store:
        def put_object(self, **kwargs):
            self.data = kwargs

        def get_object(self, **kwargs):
            return {"Body": io.BytesIO(b"wrong")}

    with pytest.raises(RuntimeError):
        roundtrip(Store(), "test", "test", b"expected")


def test_api(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "ROOT", tmp_path)
    monkeypatch.setattr(run, "ROOT", tmp_path)
    for endpoint in ["/", "/api/health", "/api/state", "/app.js", "/style.css"]:
        assert client.get(endpoint).status_code == 200
    assert (
        client.post(
            "/api/analyze", json={"text": s3["configuration"], "method": "A"}
        ).json()["decision"]
        == "FINDING"
    )
    assert client.post("/api/runs", json={"methods": "AA"}).status_code == 422
    assert client.post("/api/runs", json={"limit": 500}).status_code == 422
    api.busy.acquire()
    try:
        assert client.post("/api/runs", json={}).status_code == 409
    finally:
        api.busy.release()
    rid = client.post("/api/runs", json={"methods": "A", "limit": 2}).json()["id"]
    assert client.get("/api/jobs/" + rid).json()["status"] == "complete"
    for x in ["rows.jsonl", "comparison.csv", "run.json"]:
        assert client.get("/api/runs/" + rid + "/" + x).status_code == 200
    assert client.get("/api/runs/unknown/run.json").status_code == 404


def test_interruption(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "ROOT", tmp_path)

    def stop(*args):
        raise InterruptedError()

    with pytest.raises(InterruptedError):
        run.run(methods="A", progress=stop, run_id="stop")
    assert (
        json.loads((tmp_path / "stop/run.json").read_bytes())["status"] == "interrupted"
    )
    assert len((tmp_path / "stop/rows.jsonl").read_bytes().splitlines()) == 1


def test_cloud_evidence():
    receipt = Path("evidence/receipt.json")
    if not receipt.exists():
        pytest.skip("Evidence archive not present")
    data = json.loads(receipt.read_bytes())
    for r in data["objects"]:
        if r["key"].startswith("results/"):
            assert r["sha256"] == sha(
                (Path("evidence/experiments") / r["key"]).read_bytes()
            )
    folder = Path("evidence/experiments/results") / data["run"]
    rows = [json.loads(x) for x in (folder / "rows.jsonl").read_bytes().splitlines()]
    assert summarize(rows) == json.loads((folder / "run.json").read_bytes())["metrics"]
    local = [
        json.loads(x)
        for x in (Path("experiments/results") / data["source"] / "rows.jsonl")
        .read_bytes()
        .splitlines()
    ]
    for a, b in zip(rows, local, strict=True):
        for k in ["decision", "id", "prediction", "method", "candidate_hash", "audit"]:
            assert a.get(k) == b.get(k)
    for i in range(0, len(rows), 4):
        assert rows[i + 2]["usage"] == rows[i + 3]["usage"]
        assert rows[i + 2]["candidate"] == rows[i + 3]["candidate"]
    assert len(rows) == 400


def test_zero_denominator():
    s = summarize(
        [
            dict(
                method="A",
                prediction=None,
                label=True,
                seconds=0,
                decision="PROCESSING_ERROR",
            )
        ]
    )["A"]
    assert (
        s["precision"] is None
        and s["f1"] is None
        and s["coverage"] == 0
        and "acceptance" not in s
    )

import json
from pathlib import Path
from collections import Counter
import pytest
from fastapi.testclient import TestClient
from backend import api
from backend.model import unpack, prompt_for
from backend.policy import gate, scan
from backend.engine import analyze
from backend.dataset import load
from backend.metrics import summarize
from deployment.cloud import Recorded
from second_review import inspect_text

extras = sum(
    [
        json.loads((Path("data/supplemental") / (x + ".json")).read_bytes())
        for x in ["iam", "public"]
    ],
    [],
)
all_examples = load() + extras


@pytest.mark.parametrize("c", all_examples, ids=lambda x: x["sample_id"])
def test_rubric(c):
    values = inspect_text(c["configuration"], c["approved_admin_cidr"])
    assert all(c[k] == v for k, v in values.items())
    if c in extras:
        original = scan(c["configuration"])
        assert original["violation"] == c["expected_label"]
        assert (
            gate(original, c["reference_correction"])["decision"]
            == c["expected_decision"]
        )


def test_iam_group_identity():
    source = extras[1]
    assert source["expected_label"]
    b = scan(source["configuration"])
    fixed = source["reference_correction"]
    for invalid in (
        fixed.replace(".name", ".id"),
        fixed.replace(".name", "_missing.name"),
        fixed.replace("ReadOnlyAccess", "NotAnApprovedPolicy"),
    ):
        assert gate(b, invalid)["decision"] == "VALIDATION_FAILED"
    assert (
        gate(b, fixed.replace("accounts-east", "unauthorized"))["decision"]
        == "REJECTED"
    )


@pytest.mark.parametrize(
    "raw",
    [
        "{}",
        '{"decision":"FAIL_SET_FALSE","other":1}',
        '{"decision":"FAIL_USE_APPROVED"}',
        '{"decision":"UNKNOWN"}',
        "[]",
    ],
)
def test_bounded_output(raw):
    with pytest.raises(ValueError):
        unpack(raw, "bounded-v3", "Target field: encrypted")


def test_heldout_runs():
    rows = list(
        map(
            json.loads,
            Path("experiments/supplement-bounded-v3.jsonl").read_bytes().splitlines(),
        )
    )
    assert len(rows) == 104
    assert set(x["id"] for x in rows) == set(c["sample_id"] for c in extras)
    stats = summarize(rows)
    assert stats["D"]["verified"] == 13 and not stats["D"]["errors"]


def test_v3_pairing_and_replay():
    path = Path("experiments/results/afc6ebf866b9")
    rows = list(map(json.loads, (path / "rows.jsonl").read_bytes().splitlines()))
    lookup = {x["sample_id"]: x for x in load()}
    assert (
        len(rows) == 400
        and summarize(rows) == json.loads((path / "run.json").read_bytes())["metrics"]
    )
    for i in range(0, 400, 4):
        a, b, c, d = rows[i : i + 4]
        x = lookup[d["id"]]
        recorded = Recorded({"C": c["usage"], "B": b["usage"]})
        scored = analyze(
            x["configuration"], x["approved_admin_cidr"], "ABCD", 489, recorded
        )
        for row in (a, b, c, d):
            for key in ("prediction", "decision", "candidate_hash", "audit"):
                assert json.loads(
                    json.dumps(scored[row["method"]].get(key))
                ) == row.get(key)
    with pytest.raises(ValueError):
        Recorded({"C": c["usage"]}, "D").predict("mismatched input", 489)


def test_api_supplement():
    client = TestClient(api.app)
    state = client.get("/api/state").json()
    assert len(state["cases"]) == 120 and len(state["supplemental"]) == 26
    r = client.post(
        "/api/analyze", json={"text": extras[1]["configuration"], "method": "A"}
    )
    assert r.json()["original"]["policy"] == "CKV_AWS_274"


def test_provider_audit():
    runs = json.loads(Path("experiments/provider_checks.json").read_bytes())["checks"]
    assert all(r["valid"] and not r["errors"] for r in runs)
    assert sum(r["count"] for r in runs if r["source"] == "afc6ebf866b9") == 59


@pytest.mark.parametrize("rid", ["370510ed5cc1", "c62bc4d7cf26", "afc6ebf866b9"])
def test_recorded_interfaces(rid):
    rows = list(
        map(
            json.loads,
            (Path("experiments/results") / rid / "rows.jsonl")
            .read_bytes()
            .splitlines(),
        )
    )
    state = {r["sample_id"]: r for r in load()}
    for i in range(0, len(rows), 4):
        a, b, c, d = rows[i : i + 4]
        x = state[a["id"]]
        out = analyze(
            x["configuration"],
            x["approved_admin_cidr"],
            "ABCD",
            489,
            Recorded({"B": b["usage"], "C": c["usage"]}),
        )
        for row in (a, b, c, d):
            assert row["decision"] == out[row["method"]]["decision"]
            assert row.get("candidate_hash") == out[row["method"]].get("candidate_hash")
            if rid == "c62bc4d7cf26" and row["method"] != "A":
                assert (
                    not row["usage"].get("recorded")
                    and row["usage"]["output_tokens"] > 0
                )


@pytest.mark.parametrize("version", ["bounded-v1", "bounded-v2", "bounded-v3"])
def test_wire_response(version):
    import httpx
    from backend.model import Ollama

    provider = Ollama()
    provider.client.close()
    provider.version = version

    def reply(request):
        args = json.loads(request.content)
        if version == "bounded-v3":
            assert "decision" in args["format"]["required"]
            response = {"decision": "PASS_KEEP"}
        else:
            response = dict(
                classification="compliant", action="KEEP", explanation="Setting passes."
            )
        return httpx.Response(
            200,
            json={
                "message": {"content": json.dumps(response)},
                "eval_count": 8,
                "prompt_eval_count": 99,
            },
        )

    provider.client = httpx.Client(transport=httpx.MockTransport(reply))
    try:
        result = analyze(all_examples[0]["configuration"], provider=provider)["D"]
        assert result["usage"]["answer"]["action"] == "KEEP"
    finally:
        provider.client.close()

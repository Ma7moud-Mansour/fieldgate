import json
import zipfile
from pathlib import Path

import pytest

from backend.engine import analyze
from backend.policy import scan
from field_example import original
from infra.prepare import prepare
from infra.worker import process, score
from rerun import recipes


def test_source_trace():
    src = original()
    traces = json.loads(Path("experiments/field_runs.json").read_bytes())
    for record, text, expected in zip(
        traces,
        [src, src.replace("= true", "= false")],
        ["NO_ACTION_REQUIRED", "ACCEPTED"],
        strict=True,
    ):
        from deployment.cloud import Recorded

        replay = Recorded({"C": record["usage"]}, "D")
        result = analyze(text, methods="D", provider=replay)["D"]
        assert result["decision"] == record["decision"] == expected
        assert result["candidate"] == record["candidate"]
    assert traces[1]["candidate"] == src


@pytest.mark.parametrize(
    "value", ["var.x + 1", "file(x)", "local.secret", "var.a.b", "var.a[1]"]
)
def test_display_placeholder_is_opaque(value):
    with pytest.raises(ValueError):
        scan(original().replace("var.environment_name", value))


def test_no_variable_in_target():
    with pytest.raises(ValueError):
        scan(original().replace("= true", "= " + chr(36) + "{var.flag}"))


@pytest.fixture(scope="module")
def bundle(tmp_path_factory):
    root = tmp_path_factory.mktemp("kit")
    sha = prepare(root)
    return root, sha


def test_offline_artifacts(bundle):
    root, sha = bundle
    recipes_by_id = dict(recipes())
    assert len(recipes_by_id) == 15
    assert recipes_by_id["370510ed5cc1"] == ("qwen3:0.6b", "bounded-v1", 489)
    assert recipes_by_id["afc6ebf866b9"] == ("qwen3:4b", "bounded-v3", 489)
    with zipfile.ZipFile(root / "code/worker.zip") as z:
        assert len(z.namelist()) == 5 and all(n.endswith(".py") for n in z.namelist())
    assert len(sha) == 64


@pytest.mark.parametrize(
    "tamper",
    [
        "processed/manifest.json",
        "raw/modules.json",
        "processed/cases.json",
        "processed/afc6ebf866b9.jsonl.gz",
    ],
)
def test_integrity(bundle, tamper):
    root, sha = bundle
    with pytest.raises(ValueError):
        score(lambda k: b"corrupted" if k == tamper else (root / k).read_bytes(), sha)


def test_write_must_roundtrip(bundle):
    root, sha = bundle
    with pytest.raises(ValueError, match="verification failed"):
        process(
            lambda k: (
                b"altered" if k.startswith("results/") else (root / k).read_bytes()
            ),
            lambda k, data: None,
            "offline",
            sha,
        )


def test_private_worker_cli(bundle, monkeypatch):
    import shutil

    from infra import instance

    folder, sha = bundle
    monkeypatch.setenv("BUCKET", "lab")
    monkeypatch.setenv("SERVE", "no")
    monkeypatch.setenv("INPUT_SHA", sha)

    def local_copy(cmd, check):
        assert cmd[:3] == ["aws", "s3", "cp"] and check
        src, dst = [
            folder / p[9:] if p.startswith("s3://lab/") else Path(p) for p in cmd[3:5]
        ]
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)

    monkeypatch.setattr(instance.subprocess, "run", local_copy)
    instance.main()
    receipt = json.loads(next((folder / "logs/ec2").glob("*.json")).read_bytes())
    result = json.loads((folder / receipt["key"]).read_bytes())
    assert result["metrics"]["c62bc4d7cf26"]["D"]["verified"] == 43
    assert result["metrics"]["afc6ebf866b9"]["D"]["verified"] == 59

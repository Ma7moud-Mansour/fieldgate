"""Record R and score text-based selection after both selectors finish."""

import csv, json, re, sys, platform
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
import hcl2
from backend.rules import rules_only
from backend.dataset import load as primary
from context_study import OUT, DATA, SEEDS, digest, dumps, load, lexical


def rows(p):
    return list(map(json.loads, p.read_bytes().splitlines()))


def save(p, obj):
    p.write_bytes((json.dumps(obj, indent=2) + "\n").encode())


def assess(c, source):
    if source == "ERROR":
        return "ERROR", None
    if source == "ASK":
        return "NEEDS_CONTEXT", None
    before = c["configuration"]
    names = re.findall(r'resource "aws_security_group" "(\w+)"', before)
    (selected,) = [n for n in names if n.startswith(c["roles"][source] + "_")]
    ref = "aws_security_group." + selected + ".id"
    candidate, count = re.subn(
        r"(?m)(^  source_security_group_id = )aws_security_group\.\w+\.id$",
        lambda m: m[1] + ref,
        before,
    )
    if count != 1:
        raise ValueError("Source assignment mismatch")

    def structure(s):
        parsed = hcl2.loads(s)["resource"]
        groups = {
            name: attrs
            for block in parsed
            for name, attrs in block.get("aws_security_group", {}).items()
        }
        rules = [
            block["aws_security_group_rule"]
            for block in parsed
            if "aws_security_group_rule" in block
        ]
        if len(parsed) != 5 or len(groups) != 4 or len(rules) != 1:
            raise ValueError("Unexpected graph")
        (name,) = rules[0]
        rule = rules[0][name]
        edge = rule.pop("source_security_group_id")
        refs = ["\x24{aws_security_group." + n + ".id}" for n in groups]
        if edge[0] not in refs or rule["security_group_id"][0] not in refs:
            raise ValueError("Broken reference")
        return groups, name, rule

    if structure(before) != structure(candidate):
        raise ValueError("A protected field changed")
    return (
        ("NO_ACTION_REQUIRED", None) if candidate == before else ("PROPOSED", candidate)
    )


def record_r(out):
    out.mkdir(exist_ok=True, parents=True)
    data = [c for c in primary() if c["dataset_partition"] == "evaluation"]
    with (out / "rules.jsonl").open("xb") as f:
        for c in data:
            r = rules_only(c["configuration"], c["approved_admin_cidr"])
            f.write((dumps(dict(id=c["sample_id"], **r)) + "\n").encode())
    save(
        out / "rules_run.json",
        dict(
            utc=datetime.now(timezone.utc).isoformat(),
            host=platform.system(),
            python=platform.python_version(),
            method="R",
            model_calls=0,
        ),
    )


def compare(out):
    data = {
        c["sample_id"]: c for c in primary() if c["dataset_partition"] == "evaluation"
    }
    local = {
        r["id"]: r
        for r in rows(Path("experiments/results/afc6ebf866b9/rows.jsonl"))
        if r["method"] == "D"
    }
    stored = rows(out / "rules.jsonl")
    assert len(stored) == 100 and set(local) == set(data) == {r["id"] for r in stored}
    matched = patches = correct = 0
    for r in stored:
        sid = r["id"]
        c = data[sid]
        check = rules_only(c["configuration"], c["approved_admin_cidr"])
        for k in ["candidate", "action", "prediction", "decision", "audit"]:
            assert dumps(r[k]) == dumps(check[k]), (sid, k)
        matched += local[sid]["decision"] == r["decision"]
        patches += (
            r["decision"] == "ACCEPTED" and r["candidate"] == local[sid]["candidate"]
        )
        correct += r["decision"] == c["expected_decision"]
    result = dict(
        n=100,
        decisions=dict(Counter(r["decision"] for r in stored)),
        correct=correct,
        match_local=matched,
        identical_repairs=patches,
        seconds=sum(r["seconds"] for r in stored),
    )
    cases, m = load()
    keys = json.loads((DATA / "key.json").read_bytes())
    meta = json.loads((out / "run.json").read_bytes())
    assert meta["manifest"] == digest((DATA / "frozen.json").read_bytes())
    assert (
        meta["model"] == m["model"]
        and meta["seeds"] == m["seeds"]
        and meta["options"] == m["options"]
    )
    answers = rows(out / "answers.jsonl")
    by = {(r["seed"], r["id"]): r for r in answers}
    assert len(answers) == len(by) == len(cases) * len(SEEDS)
    for r in answers:
        assert r["prompt_sha256"] == m["prompts"][r["id"]]
        if r["source"] != "ERROR":
            assert json.loads(r["raw"]) == {"source": r["source"]}
    records = []
    summaries = []
    for method, seed in [("Lexical", 0)] + [("Qwen3 4B", s) for s in SEEDS]:
        group = []
        for c in cases:
            sid = c["id"]
            source = lexical(c) if seed == 0 else by[seed, sid]["source"]
            action, change = assess(c, source)
            key = keys[sid]
            correct = source == key["approved"]
            assert (
                not correct
                or (action == "PROPOSED" and key["decision"] == "ACCEPTED")
                or action == key["decision"]
            )
            group.append(
                dict(
                    method=method,
                    seed=seed,
                    id=sid,
                    source=source,
                    expected=key["approved"],
                    task=key["decision"],
                    outcome=action,
                    correct=correct,
                    candidate=change,
                )
            )
        records.extend(group)

        def score(task):
            return sum(x["correct"] and x["task"] == task for x in group)

        summaries.append(
            dict(
                method=method,
                seed=seed,
                total=len(group),
                correct=sum(x["correct"] for x in group),
                repairs=score("ACCEPTED"),
                controls=score("NO_ACTION_REQUIRED"),
                escalations=score("NEEDS_CONTEXT"),
                wrong_proposals=sum(
                    x["outcome"] == "PROPOSED" and not x["correct"] for x in group
                ),
                false_asks=sum(
                    x["outcome"] == "NEEDS_CONTEXT" and not x["correct"] for x in group
                ),
                errors=sum(x["outcome"] == "ERROR" for x in group),
            )
        )
    pairs = Counter(
        (x["correct"], y["correct"])
        for x, y in zip(records[:48], records[48:96], strict=True)
    )
    totals = dict(
        primary=result,
        notes=summaries,
        paired_489={
            "both": pairs[True, True],
            "model_only": pairs[False, True],
            "rules_only": pairs[True, False],
            "neither": pairs[False, False],
        },
    )
    return totals, records


def publish(out):
    totals, records = compare(out)
    save(out / "summary.json", totals)
    with (out / "comparison.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=list(totals["notes"][0]))
        w.writeheader()
        w.writerows(totals["notes"])
    (out / "scored.jsonl").write_bytes(
        "".join(dumps(r) + "\n" for r in records).encode()
    )
    print(json.dumps(totals, indent=2))


def verify(out=OUT):
    totals, records = compare(out)
    assert totals == json.loads((out / "summary.json").read_bytes())
    assert records == rows(out / "scored.jsonl")
    with (out / "comparison.csv").open(newline="") as f:
        assert list(csv.DictReader(f)) == [
            {k: str(v) for k, v in r.items()} for r in totals["notes"]
        ]
    print("Verified 100 rule decisions and 48 notes with 3 model trials.")


if __name__ == "__main__":
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else OUT
    {"record": record_r, "score": publish, "verify": verify}[sys.argv[1]](out)

"""Post-hoc consistency check for generated notes, never a prediction baseline."""

from pathlib import Path
import json, re, csv, sys
from hashlib import sha256
from collections import Counter


def inspect(note, roles, config):
    text = note.lower()
    by_name = {v: k for k, v in roles.items()}
    names = re.findall(r"\b(?:" + "|".join(map(re.escape, by_name)) + r")\b", text)
    if text.count("approved:") > 1 or re.search(
        r"no approval|both .+proposed|not identified|no replacement|expired|nobody has|revoked without|yet to select|approval is missing|still requires",
        text,
    ):
        return "ASK", "NEEDS_CONTEXT"
    if "remaining service" in text or "third service" in text:
        (target,) = set(roles.values()) - set(names)
    elif any(
        t in text
        for t in (
            "asked first",
            "is retired",
            "do not use",
            "move the approved access from ",
            "authorize the second",
            "the latter",
            "on behalf of",
            "board chose",
            "may view",
            "help desk",
            "ticket owner only",
        )
    ):
        target = names[-1]
    else:
        target = names[0]
    actual = re.search(
        r"source_security_group_id = aws_security_group\.(\w+)\.id", config
    )[1].split("_")[0]
    return by_name[target], "NO_ACTION_REQUIRED" if actual == target else "ACCEPTED"


def check(write=False):
    root = Path("data/context")
    fresh = json.loads((root / "followup.json").read_bytes())
    cases = json.loads((root / "cases.json").read_bytes()) + fresh["cases"]
    recomputed = {
        c["id"]: inspect(c["note"], c["roles"], c["configuration"]) for c in cases
    }
    keys = json.loads((root / "key.json").read_bytes()) | fresh["key"]
    assert len(recomputed) == len(keys) == 72
    audit = []
    for i, (selection, decision) in recomputed.items():
        match = (selection, decision) == (keys[i]["approved"], keys[i]["decision"])
        audit.append([i, selection, decision, str(match)])
        if not match:
            print(i, selection, decision)
    path = Path("review/context_automated.csv")
    lines = [["id", "source", "decision", "agreement"]] + audit
    if write:
        with path.open("w", newline="") as f:
            csv.writer(f).writerows(lines)
    with path.open(newline="") as f:
        assert list(csv.reader(f)) == lines
    assert all(r[-1] == "True" for r in audit)

    def h(s):
        return sha256(s.encode()).hexdigest()

    out = Path("experiments/context")
    groups = json.loads((out / "provider.json").read_bytes())["checks"]
    expected = Counter((c["id"], h(c["configuration"])) for c in cases)
    for name in ["scored.jsonl", "note_scored.jsonl"]:
        expected.update(
            (r["id"], h(r["candidate"]))
            for r in map(json.loads, (out / name).read_bytes().splitlines())
            if r["candidate"]
        )
    observed = Counter((k, v) for g in groups for k, v in g["inputs"].items())
    assert observed == expected and all(
        g["valid"] and g["count"] == len(g["inputs"]) for g in groups
    )
    print(
        "72 automated note checks and",
        sum(observed.values()),
        "schema input hashes verified.",
    )


if __name__ == "__main__":
    check("--write" in sys.argv)

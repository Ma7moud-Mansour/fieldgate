"""Follow-up experiment after the first 48 cases. Fresh paraphrases are reported separately."""

from pathlib import Path
from time import perf_counter
from datetime import datetime, timezone
import json, random, csv, re, sys, httpx
from context_study import DATA, OUT, MODEL, OPTS, TEAMS, dumps, digest, lexical, load
from compare_repairs import rows, assess, save

FRESH = [
    "Use {a} only. The application team for {b} withdrew.",
    "Only {a} is approved. {b} is a contact, nothing more.",
    "{b} is the help desk. Permit {a}.",
    "Database source: {a}. Requests from {c} go elsewhere.",
    "The exception covers {a} alone. {b} was rejected.",
    "Access belongs exclusively to {a}, even though {c} opened this change.",
    "The selected service is {a}. The backup service {b} did not qualify.",
    "Of {b} and {a}, authorize the second service only.",
    "{c} handles reporting and {b} handles monitoring. Give the third service database access.",
    "Allow {a}. This replaces the previous approval for {b}.",
    "Both {b} and {c} are out of scope. Route this connection to the remaining service.",
    "Grant access to {a} alone. Contact {c} with questions.",
    "Approved: {a}. This approval remains current.",
    "Keep access exclusive to {a}. Ignore proposals for {c}.",
    "Use {a}. This grant is for the database port only.",
    "The signed exception belongs to {a}. No other client is authorized.",
    "Permit {a} for the database reader connection.",
    "{c} is a ticket owner only. Allow {a}.",
    "The request from {a} is pending. Nobody has signed off.",
    "Approved: {b}. Approved: {a}. Two competing decisions need reconciliation.",
    "Permission for {c} was revoked without a successor.",
    "An approver has yet to select between {a} and {b}.",
    "Source approval is missing for this database.",
    "Access to logs was granted to {c}. Database access still requires a decision.",
]


def fresh():
    rng = random.Random(26713)
    cases = []
    keys = {}
    for i, n in enumerate(FRESH):
        roles = dict(zip("ABC", rng.sample(TEAMS, 3)))
        a, b, c = rng.sample(list(roles.values()), 3)
        current = (
            a
            if 12 <= i < 18
            else rng.choice([b, c])
            if i < 12
            else rng.choice(list(roles.values()))
        )
        tag = digest(n.encode())[:7]
        hcl = "\n".join(
            'resource "aws_security_group" "'
            + r
            + "_"
            + tag
            + '" {\n  name = "'
            + r
            + "_"
            + tag
            + '"\n}\n'
            for r in [*roles.values(), "db"]
        )
        hcl += (
            '\nresource "aws_security_group_rule" "reader_'
            + tag
            + '" {\n  type = "ingress"\n  from_port = 5432\n  to_port = 5432\n  protocol = "tcp"\n  security_group_id = aws_security_group.db_'
            + tag
            + ".id\n  source_security_group_id = aws_security_group."
            + current
            + "_"
            + tag
            + ".id\n}\n"
        )
        case = dict(roles=roles, note=n.format(a=a, b=b, c=c), configuration=hcl)
        sid = "PG-" + digest(dumps(case).encode())[:10]
        keys[sid] = dict(
            approved=next(k for k, v in roles.items() if v == a) if i < 18 else "ASK",
            decision="ACCEPTED"
            if i < 12
            else "NO_ACTION_REQUIRED"
            if i < 18
            else "NEEDS_CONTEXT",
        )
        cases.append(dict(id=sid, **case))
    rng.shuffle(cases)
    return cases, keys


def prompt(c):
    return (
        """Extract the approved database client from one short decision note. Return exactly one service name from the list, or UNKNOWN. If pending, missing, conflicting, expired, revoked without replacement, or only a request, choose UNKNOWN. Do not guess. A ticket owner or log viewer has no implicit approval. Interpret 'former', 'latter' and 'remaining' using the service list.
Services: """
        + ", ".join(c["roles"].values())
        + "\nNote: "
        + c["note"]
        + "\nApproved service:"
    )


def blocked(note):
    return bool(
        re.search(
            r"pending|not identified|no approval|expired|no replacement|no valid|no precedence|revoked|missing|awaiting|not authorized",
            note.lower(),
        )
        or note.lower().count("approved:") > 1
    )


def select(c, answer):
    if answer == "UNKNOWN":
        return "ASK"
    return next((k for k, v in c["roles"].items() if v == answer), "ERROR")


def prepare():
    cases, keys = fresh()
    allcases = load()[0] + cases
    obj = dict(
        created=datetime.now(timezone.utc).isoformat(),
        cases=cases,
        key=keys,
        model=MODEL,
        seed=489,
        options=OPTS,
        sha256=digest(Path(__file__).read_bytes()),
        prompts={c["id"]: digest(prompt(c).encode()) for c in allcases},
        blocked={c["id"]: blocked(c["note"]) for c in allcases},
    )
    with (DATA / "followup.json").open("xb") as f:
        f.write(dumps(obj).encode())


def inputs():
    cfg = json.loads((DATA / "followup.json").read_bytes())
    original = load()[0]
    cases = original + cfg["cases"]
    assert (cfg["cases"], cfg["key"]) == fresh()
    assert len({c["id"] for c in cases}) == 72
    assert len({c["note"] for c in cfg["cases"]}) == 24
    assert not {c["note"] for c in original} & {c["note"] for c in cfg["cases"]}
    assert cfg["prompts"] == {c["id"]: digest(prompt(c).encode()) for c in cases}
    assert cfg["blocked"] == {c["id"]: blocked(c["note"]) for c in cases}
    return cases, cfg


def run(dest):
    cases, cfg = inputs()
    with (
        httpx.Client(
            base_url="http://127.0.0.1:11434", timeout=100, trust_env=False
        ) as client,
        (dest / "note_answers.jsonl").open("xb") as f,
    ):
        tag = next(
            r["digest"]
            for r in client.get("/api/tags").json()["models"]
            if r["name"] == MODEL
        )
        for i, c in enumerate(cases):
            start = perf_counter()
            schema = {
                "type": "object",
                "properties": {
                    "service": {
                        "type": "string",
                        "enum": ["UNKNOWN", *c["roles"].values()],
                    }
                },
                "required": ["service"],
                "additionalProperties": False,
            }
            r = (
                client.post(
                    "/api/chat",
                    json=dict(
                        model=MODEL,
                        stream=False,
                        think=False,
                        format=schema,
                        options=dict(seed=489, **OPTS),
                        messages=[dict(role="user", content=prompt(c))],
                    ),
                )
                .raise_for_status()
                .json()
            )
            entry = dict(
                id=c["id"],
                seed=489,
                digest=tag,
                utc=datetime.now(timezone.utc).isoformat(),
                prompt_sha256=cfg["prompts"][c["id"]],
                raw=r["message"]["content"],
                input_tokens=r["prompt_eval_count"],
                output_tokens=r["eval_count"],
                seconds=perf_counter() - start,
            )
            f.write(dumps(entry).encode() + b"\n")
            f.flush()
            if (i + 1) % 12 == 0:
                print(i + 1, flush=True)


def score(dest, verify=False):
    cases, cfg = inputs()
    keys = json.loads((DATA / "key.json").read_bytes()) | cfg["key"]
    answers = rows(dest / "note_answers.jsonl")
    assert len(answers) == len(cases) == 72
    records = []
    summaries = []
    for c, r in zip(cases, answers, strict=True):
        sid = c["id"]
        key = keys[sid]
        assert (
            sid == r["id"]
            and r["prompt_sha256"] == cfg["prompts"][sid]
            and r["seed"] == 489
        )
        value = select(c, json.loads(r["raw"])["service"])
        rule = lexical(c)
        # Exploratory hybrid. Veto unclear text, trust explicit commands, defer remaining notes to the model.
        hybrid = "ASK" if blocked(c["note"]) else rule if rule != "ASK" else value
        for method, choice in [
            ("Lexical", rule),
            ("Note only", value),
            ("Hybrid", hybrid),
        ]:
            action, change = assess(c, choice)
            records.append(
                dict(
                    id=sid,
                    split="fresh24" if sid in cfg["key"] else "original48",
                    method=method,
                    source=choice,
                    expected=key["approved"],
                    task=key["decision"],
                    correct=choice == key["approved"],
                    outcome=action,
                    candidate=change,
                )
            )
    for split in ("original48", "fresh24"):
        for method in ("Lexical", "Note only", "Hybrid"):
            g = [x for x in records if x["split"] == split and x["method"] == method]

            def count(k):
                return sum(x["task"] == k and x["correct"] for x in g)

            summaries.append(
                dict(
                    split=split,
                    method=method,
                    correct=sum(x["correct"] for x in g),
                    repairs=count("ACCEPTED"),
                    controls=count("NO_ACTION_REQUIRED"),
                    escalations=count("NEEDS_CONTEXT"),
                    wrong_proposals=sum(
                        not x["correct"] and x["outcome"] == "PROPOSED" for x in g
                    ),
                )
            )
    if verify:
        assert rows(dest / "note_scored.jsonl") == records
        assert json.loads((dest / "followup.json").read_bytes()) == summaries
        print("Verified note-only and hybrid evaluations.")
    else:
        save(dest / "followup.json", summaries)
        (dest / "note_scored.jsonl").write_bytes(
            "".join(dumps(r) + "\n" for r in records).encode()
        )
        with (dest / "followup.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(summaries[0]))
            w.writeheader()
            w.writerows(summaries)
        print(summaries)


if __name__ == "__main__":
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else OUT
    if sys.argv[1] == "freeze":
        prepare()
    elif sys.argv[1] == "run":
        run(dest)
    else:
        score(dest, sys.argv[1] == "verify")

"""Offline educational study of source selection for a PostgreSQL rule.

The selectors see role names, the change note and the same five-resource HCL.
The evaluation key stays outside the selection interface. Never apply the HCL.
"""

from pathlib import Path
from datetime import datetime, timezone
from hashlib import sha256
from time import perf_counter
import json, random, re, sys, platform
import httpx

DATA = Path("data/context")
OUT = Path("experiments/context")
MODEL = "qwen3:4b"
SEEDS = (489, 490, 491)
OPTS = dict(temperature=0, num_ctx=2048, num_predict=32)
OPTIONS = ["A", "B", "C", "ASK"]
# The first 18 patterns have one authorized team X. The other six require clarification.
PATTERNS = [
    "Approved: {x}.",
    "Only {x} is approved.",
    "Use {x} for this connection.",
    "Allow {x}. Deny {y}.",
    "Source: {x}. The requester was {y}.",
    "Permit {x} only.",
    "{y} asked first. Approved: {x}.",
    "{z} is retired. Use {x}.",
    "Do not use {y}. Allow {x}.",
    "Move the approved access from {z} to {x}.",
    "{x} has the sign-off. {y} is pending.",
    "The new client is {x}. Revoke the previous grant for {z}.",
    "Of {x} and {y}, only the former has permission.",
    "Of {y} and {x}, only the latter was authorized.",
    "{z} filed the ticket on behalf of {x}. Grant access to the beneficiary only.",
    "Neither {z} nor {y} may connect. Authorize the one remaining service.",
    "{y} was proposed, but the board chose {x} instead.",
    "{z} may view logs. The sole database reader is {x}.",
    "No approval yet. {x} has requested access.",
    "Both {y} and {x} were proposed. Approval is pending.",
    "The owner has not identified a source.",
    "Approved: {x}. Approved: {z}. No precedence specified.",
    "Do not use {x}. No replacement was selected.",
    "The grant for {y} expired. No valid approval exists.",
]
TEAMS = [
    "billing",
    "orders",
    "support",
    "reports",
    "catalog",
    "delivery",
    "returns",
    "invoices",
    "search",
    "analytics",
    "checkout",
    "fulfillment",
]


def digest(b):
    return sha256(b).hexdigest()


def dumps(o):
    return json.dumps(o, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def build():
    rng = random.Random(80489)
    inputs = []
    keys = {}
    for p, pattern in enumerate(PATTERNS):
        for rep in range(2):
            tag = f"p{p:02d}r{rep}"
            roles = rng.sample(TEAMS, 3)
            lookup = dict(zip("ABC", roles))
            x, y, z = rng.sample(roles, 3)
            source = roles.index(x) if p < 18 else None
            current = (
                (
                    source
                    if (p + rep) % 3 == 0
                    else rng.choice([i for i in range(3) if i != source])
                )
                if source is not None
                else rng.randrange(3)
            )
            groups = [s + "_" + tag for s in [*roles, "db"]]
            hcl = "\n".join(
                'resource "aws_security_group" "' + s + '" {\n  name = "' + s + '"\n}\n'
                for s in groups
            )
            hcl += (
                '\nresource "aws_security_group_rule" "reader_'
                + tag
                + '" {\n  type = "ingress"\n  from_port = 5432\n  to_port = 5432\n  protocol = "tcp"\n  security_group_id = aws_security_group.db_'
                + tag
                + ".id\n  source_security_group_id = aws_security_group."
                + groups[current]
                + ".id\n}\n"
            )
            case = dict(
                roles=lookup, note=pattern.format(x=x, y=y, z=z), configuration=hcl
            )
            sid = "PG-" + digest(dumps(case).encode())[:10]
            inputs.append(dict(id=sid, **case))
            keys[sid] = dict(
                pattern=p + 1,
                approved="ABC"[source] if source is not None else "ASK",
                decision="NEEDS_CONTEXT"
                if source is None
                else "NO_ACTION_REQUIRED"
                if current == source
                else "ACCEPTED",
            )
    rng.shuffle(inputs)
    return inputs, keys


def lexical(c):
    """Conservative explicit-command parser, no access to patterns or labels."""
    text = c["note"].lower()
    if re.search(
        r"\b(pending|expired|no approval|no valid|not identified|no replacement)\b",
        text,
    ):
        return "ASK"
    selected = set()
    for clause in re.split(r"[.!?;]", text):
        if re.search(r"\b(not|deny|revoke|neither|no)\b", clause):
            continue
        for k, v in c["roles"].items():
            if re.search(
                rf"\b(?:approved|source|permit|allow|use|authorize|grant access to)(?:\s*:\s*|\s+){v}\b|\b{v} (?:is approved|was authorized|has permission|has the sign-off)\b",
                clause,
            ):
                selected.add(k)
    return next(iter(selected)) if len(selected) == 1 else "ASK"


def prompt(c):
    return (
        """Choose the single authorized source for the PostgreSQL connection based only on the change note. Return the letter assigned to the service, even if the current rule is already correct. A requester or log viewer is not necessarily approved. If there is no valid approval or conflicting grants, choose ASK. Resolve pronouns and exclusions carefully.
Current Terraform:
"""
        + c["configuration"]
        + "\nSource choices: "
        + dumps(c["roles"])
        + "\nChange note: "
        + c["note"]
        + "\nWhich source is authorized?"
    )


def freeze():
    cases, keys = build()
    files = {"cases.json": cases, "key.json": keys}
    DATA.mkdir(parents=True, exist_ok=True)
    for f, obj in files.items():
        with (DATA / f).open("xb") as h:
            h.write(dumps(obj).encode())
    manifest = dict(
        created_utc=datetime.now(timezone.utc).isoformat(),
        model=MODEL,
        seeds=SEEDS,
        options=OPTS,
        prompts={c["id"]: digest(prompt(c).encode()) for c in cases},
        lexical={c["id"]: lexical(c) for c in cases},
        files={f: digest((DATA / f).read_bytes()) for f in files},
        protocol_sha256=digest(Path(__file__).read_bytes()),
    )
    with (DATA / "frozen.json").open("xb") as f:
        f.write(dumps(manifest).encode())


def load():
    manifest = json.loads((DATA / "frozen.json").read_bytes())
    for f, v in manifest["files"].items():
        assert digest((DATA / f).read_bytes()) == v
    cases = json.loads((DATA / "cases.json").read_bytes())
    assert len(cases) == len({c["id"] for c in cases}) == 48
    assert manifest["prompts"] == {c["id"]: digest(prompt(c).encode()) for c in cases}
    assert manifest["lexical"] == {c["id"]: lexical(c) for c in cases}
    return cases, manifest


def run(dest):
    cases, m = load()
    dest.mkdir(parents=True, exist_ok=True)
    schema = {
        "type": "object",
        "properties": {"source": {"type": "string", "enum": OPTIONS}},
        "required": ["source"],
        "additionalProperties": False,
    }
    with httpx.Client(
        base_url="http://127.0.0.1:11434", timeout=100, trust_env=False
    ) as client:
        model = next(
            x
            for x in client.get("/api/tags").raise_for_status().json()["models"]
            if x["name"] == MODEL
        )
        meta = dict(
            start=datetime.now(timezone.utc).isoformat(),
            platform=platform.system(),
            model=model["name"],
            digest=model["digest"],
            ollama=client.get("/api/version").json()["version"],
            schema=schema,
            think=False,
            options=OPTS,
            seeds=SEEDS,
            manifest=digest((DATA / "frozen.json").read_bytes()),
        )
        with (dest / "run.json").open("xb") as h:
            h.write(dumps(meta).encode())
        with (dest / "answers.jsonl").open("xb") as f:
            for seed in SEEDS:
                for i, c in enumerate(cases):
                    start = perf_counter()
                    row = dict(
                        id=c["id"],
                        seed=seed,
                        prompt_sha256=m["prompts"][c["id"]],
                        source="ERROR",
                    )
                    try:
                        obj = (
                            client.post(
                                "/api/chat",
                                json=dict(
                                    model=MODEL,
                                    stream=False,
                                    think=False,
                                    format=schema,
                                    options=dict(seed=seed, **OPTS),
                                    messages=[dict(role="user", content=prompt(c))],
                                ),
                            )
                            .raise_for_status()
                            .json()
                        )
                        raw = obj["message"]["content"]
                        row.update(
                            raw=raw,
                            input_tokens=obj.get("prompt_eval_count"),
                            output_tokens=obj.get("eval_count"),
                        )
                        parsed = json.loads(raw)
                        if (
                            parsed["source"] in OPTIONS
                            and obj.get("done_reason") != "length"
                        ):
                            row["source"] = parsed["source"]
                    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
                        row["error"] = type(e).__name__
                    row["seconds"] = perf_counter() - start
                    f.write(dumps(row).encode() + b"\n")
                    f.flush()
                    if (i + 1) % 12 == 0:
                        print(seed, i + 1, flush=True)
        print("Finished", datetime.now(timezone.utc).isoformat())


if __name__ == "__main__":
    if sys.argv[1:] == ["freeze"]:
        freeze()
    elif sys.argv[1:2] == ["run"]:
        run(Path(sys.argv[2]) if len(sys.argv) > 2 else OUT)
    else:
        raise SystemExit("Use freeze once, or run <new output directory>.")

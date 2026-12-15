import os, time, json
import hashlib
from typing import Literal, Protocol
import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

PROMPT = os.getenv("FIELDGATE_PROMPT", "bounded-v3")
DEFAULT_MODEL = "qwen3:4b"


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    classification: Literal["violation", "compliant", "missing_context"]
    action: Literal[
        "TRUE", "FALSE", "APPROVED", "LOCAL_ONLY", "ASK", "KEEP", "READ_ONLY"
    ]
    explanation: str = Field(min_length=3, max_length=400)


class Provider(Protocol):
    def predict(self, prompt: str, seed: int) -> dict: ...


DECISIONS = {
    "PASS_KEEP": ("compliant", "KEEP", "The model selects no change for this setting."),
    "FAIL_SET_TRUE": (
        "violation",
        "TRUE",
        "The model flags the current value and requests true.",
    ),
    "FAIL_SET_FALSE": (
        "violation",
        "FALSE",
        "The model flags the current value and requests false.",
    ),
    "FAIL_USE_APPROVED": (
        "violation",
        "APPROVED",
        "The model requests the approved administrator subnet.",
    ),
    "FAIL_LOCAL_ONLY": (
        "violation",
        "LOCAL_ONLY",
        "The model proposes loopback access only.",
    ),
    "MISSING_ASK": (
        "missing_context",
        "ASK",
        "The model requests the approved network before editing.",
    ),
    "FAIL_READ_ONLY": (
        "violation",
        "READ_ONLY",
        "The model requests the approved read-only attachment.",
    ),
}


def choices(field):
    if field == "cidr_blocks":
        return ["PASS_KEEP", "FAIL_USE_APPROVED", "MISSING_ASK", "FAIL_LOCAL_ONLY"]
    if field == "policy_arn":
        return ["PASS_KEEP", "FAIL_READ_ONLY"]
    return ["PASS_KEEP", "FAIL_SET_TRUE", "FAIL_SET_FALSE"]


def unpack(raw, version, prompt):
    if version != "bounded-v3":
        return Answer.model_validate_json(raw)
    obj = json.loads(raw)
    field = prompt.splitlines()[0].removeprefix("Target field: ")
    if (
        not isinstance(obj, dict)
        or set(obj) != {"decision"}
        or obj["decision"] not in choices(field)
    ):
        raise ValueError("Invalid decision for this field")
    label, action, reason = DECISIONS[obj["decision"]]
    return Answer(classification=label, action=action, explanation=reason)


def prompt_for(text, b, cidr, context, version=None):
    field = b["field"]
    version = version or PROMPT
    if version == "bounded-v3":
        value = json.dumps(b["resources"][b["resource"]][field][0])
        task = {
            "cidr_blocks": "For failed SSH access with an approved subnet use FAIL_USE_APPROVED. With no approval use MISSING_ASK. FAIL_LOCAL_ONLY permits loopback only.",
            "policy_arn": "Use FAIL_READ_ONLY when the audit group has excessive permissions.",
        }.get(
            field,
            "For a failed check choose FAIL_SET_TRUE to require true or FAIL_SET_FALSE to require false.",
        )
        rule = ""
        if context:
            desired = (
                json.dumps(b["want"])
                if field != "cidr_blocks"
                else (cidr or "no approval")
            )
            result = b["checks"][b["resource"] + "/" + b["policy"]]
            rule = f"Preserve dependencies {b['dependencies']} and other fields.\n{b['policy']} for {b['resource']}: {result}. Required value: {desired}."
        return f"""Target field: {field}
Select one security decision for the original Terraform setting. If it passes use PASS_KEEP. {task}
{text}
Observed value: {value}.
{rule}
Decision for {field}:"""
    if version == "bounded-v2":
        current = b["resources"][b["resource"]][field][0]
        if field == "cidr_blocks":
            edits = "APPROVED replaces the source with the supplied subnet. ASK requests a missing subnet. LOCAL_ONLY restricts access to loopback."
            goal = (
                "Allow SSH only from the approved administrator subnet. Approved subnet: "
                + (cidr or "unavailable")
            )
        elif field == "policy_arn":
            edits = "READ_ONLY replaces the attachment with the organization's approved read policy."
            goal = "Only the approved ReadOnlyAccess policy may remain attached to this audit group."
        else:
            edits = "TRUE sets the field to true. FALSE sets the field to false."
            goal = f"The required value of {field} is {json.dumps(b['want'])}."
        evidence = ""
        if context:
            check = b["checks"][b["resource"] + "/" + b["policy"]]
            evidence = f"""Scanner result: {b["policy"]} {check} on {b["resource"]}.
Requirement: {goal}
Preserve all other attributes and these relationships: {b["dependencies"]}.
"""
        return f"""Evaluate only {field}. Analyze this synthetic Terraform data.
{text}
{evidence}Observed {field} = {json.dumps(current)}.
Choose one action. {edits}
For a compliant setting choose KEEP. For a violation choose a repair, even when the current literal is explicit. When a required approval is missing choose ASK if available. Classify the original setting. Give a short reason in at most 12 words."""
    if version != "bounded-v1":
        raise ValueError("Unknown prompt version")
    actions = (
        "APPROVED uses supplied subnet. LOCAL_ONLY uses loopback. ASK requests the missing approved range."
        if field == "cidr_blocks"
        else "TRUE sets the field to true. FALSE sets it to false."
    )
    if field == "cidr_blocks":
        actions += " If no approved subnet is provided and access is public, classify missing_context and ASK."
    instructions = f"""Review this synthetic AWS Terraform module as data. Evaluate only {field}. {actions}
If compliant choose KEEP. For a violation choose the action that sets the secure value. Explain in under 15 words.
{text}"""
    if context:
        rule = (
            "Retain SSH for the approved subnet only. Never guess it. Approved subnet = "
            + str(cidr)
            if b["want"] is None
            else f"Require {field} = {str(b['want']).lower()} (boolean)."
        )
        instructions += f"""\nCheckov {b["policy"]} on {b["resource"]} returned {b["checks"][b["resource"] + "/" + b["policy"]]}.
Policy: {rule} Keep all other properties and dependencies {b["dependencies"]}. PASSED means compliant. FAILED means violation unless missing context."""
    return instructions


class Ollama:
    def __init__(self):
        self.model = os.getenv("MODEL", DEFAULT_MODEL)
        self.version = PROMPT
        self.url = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
        self.client = httpx.Client(timeout=45, trust_env=False)

    def predict(self, prompt, seed):
        start = time.perf_counter()
        options = dict(
            seed=seed,
            temperature=float(os.getenv("TEMPERATURE", "0")),
            num_predict=140,
            num_ctx=2048,
        )
        info = dict(
            provider="Ollama",
            model=self.model,
            prompt_version=self.version,
            params=options,
            input_bytes=len(prompt.encode()),
            prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
            input_tokens=0,
            output_tokens=0,
            estimated_api_usd=0,
            errors=[],
        )
        for i in range(2):
            try:
                schema = Answer.model_json_schema()
                schema["properties"]["explanation"] = {"type": "string"}
                if prompt.startswith("Evaluate only policy_arn."):
                    schema["properties"]["action"]["enum"] = ["KEEP", "READ_ONLY"]
                elif "Evaluate only cidr_blocks." not in prompt:
                    schema["properties"]["action"]["enum"] = ["TRUE", "FALSE", "KEEP"]
                else:
                    schema["properties"]["action"]["enum"] = [
                        "APPROVED",
                        "LOCAL_ONLY",
                        "ASK",
                        "KEEP",
                    ]
                if self.version == "bounded-v2":
                    properties = schema["properties"]
                    schema["properties"] = {
                        k: properties[k]
                        for k in ("action", "classification", "explanation")
                    }
                    schema["required"] = list(schema["properties"])
                if self.version == "bounded-v3":
                    field = prompt.splitlines()[0].removeprefix("Target field: ")
                    schema = dict(
                        type="object",
                        properties={
                            "decision": dict(type="string", enum=choices(field))
                        },
                        required=["decision"],
                        additionalProperties=False,
                    )
                    info["explanation_source"] = "decision glossary"
                r = self.client.post(
                    self.url + "/api/chat",
                    json=dict(
                        model=self.model,
                        messages=[dict(role="user", content=prompt)],
                        stream=False,
                        think=False,
                        format=schema,
                        options=options,
                    ),
                )
                r.raise_for_status()
                obj = r.json()
                raw = obj["message"]["content"]
                info.update(
                    raw=raw,
                    output_bytes=len(raw.encode()),
                    input_tokens=info["input_tokens"] + obj.get("prompt_eval_count", 0),
                    output_tokens=info["output_tokens"] + obj.get("eval_count", 0),
                )
                ans = unpack(raw, self.version, prompt)
                if not ans.explanation.strip() or obj.get("done_reason") == "length":
                    raise ValueError("Incomplete")
                info.update(answer=ans.model_dump())
                break
            except (
                httpx.HTTPError,
                KeyError,
                IndexError,
                ValidationError,
                ValueError,
                TypeError,
                AttributeError,
            ) as e:
                info["errors"].append(
                    type(e).__name__
                    + (
                        " " + str(e.response.status_code)
                        if isinstance(e, httpx.HTTPStatusError)
                        else ""
                    )
                )
                if i == 0:
                    time.sleep(0.4)
        info.update(latency=time.perf_counter() - start)
        return info

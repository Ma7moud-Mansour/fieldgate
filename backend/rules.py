"""Deterministic repair R without labels or model access."""

import time
from .policy import scan, gate, patch, approved


def rules_only(text, cidr=None):
    start = time.perf_counter()
    cidr = approved(cidr)
    b = scan(text)
    if not b["violation"]:
        action = "KEEP"
    elif b["want"] is None:
        action = "APPROVED" if cidr else "ASK"
    elif isinstance(b["want"], bool):
        action = "TRUE" if b["want"] else "FALSE"
    elif b["field"] == "policy_arn":
        action = "READ_ONLY"
    else:
        raise ValueError("Unsupported rule")
    candidate = patch(text, b["field"], action, cidr)
    verdict = gate(b, candidate, cidr, action == "ASK")
    return dict(
        original=b,
        candidate=candidate,
        decision=verdict["decision"],
        prediction=b["violation"],
        action=action,
        reason=verdict["reason"],
        audit=verdict,
        seconds=time.perf_counter() - start,
    )

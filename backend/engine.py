import time, hashlib
from .model import Ollama, prompt_for, Provider, Answer
from .policy import scan, gate, patch, approved


def analyze(text, cidr=None, methods="D", seed=489, provider: Provider | None = None):
    cidr = approved(cidr)
    start = time.perf_counter()
    b = scan(text)
    scan_time = time.perf_counter() - start
    results = {}
    if "A" in methods:
        results["A"] = dict(
            prediction=b["violation"],
            seconds=scan_time,
            original=b,
            reason=b["description"],
            decision="FINDING" if b["findings"] else "NO_ACTION_REQUIRED",
        )
    for contextual, group in [(False, "B"), (True, "CD")]:
        requested = [m for m in group if m in methods]
        if not requested:
            continue
        provider = provider or Ollama()
        start = time.perf_counter()
        info = provider.predict(
            prompt_for(text, b, cidr, contextual, getattr(provider, "version", None)),
            seed,
        )
        if not info.get("answer"):
            for m in requested:
                results[m] = dict(
                    prediction=None,
                    original=b,
                    usage=info,
                    seconds=time.perf_counter() - start + scan_time,
                    decision="PROCESSING_ERROR",
                    reason="Inference failed: " + ", ".join(info["errors"]),
                )
            continue
        ans = Answer.model_validate(info["answer"])
        pred = {"violation": True, "compliant": False, "missing_context": None}[
            ans.classification
        ]
        candidate = patch(text, b["field"], ans.action, cidr)
        base = time.perf_counter() - start + scan_time
        t = time.perf_counter()
        verdict = gate(b, candidate, cidr, ans.action == "ASK")
        audit = time.perf_counter() - t
        for m in requested:
            # Baselines publish proposals without enforcing the post-hoc audit.
            decision = (
                verdict["decision"]
                if m == "D"
                else (
                    "PROPOSED"
                    if candidate
                    else "NEEDS_CONTEXT"
                    if ans.action in ("ASK", "APPROVED")
                    else "NO_ACTION_REQUIRED"
                )
            )
            results[m] = dict(
                prediction=pred,
                original=b,
                usage=info,
                seconds=base + (audit if m == "D" else 0),
                audit_s=audit,
                candidate=candidate,
                candidate_hash=hashlib.sha256(candidate.encode()).hexdigest()
                if candidate
                else None,
                audit=verdict,
                decision=decision,
                reason=verdict["reason"] if m == "D" else ans.explanation,
            )
    return results

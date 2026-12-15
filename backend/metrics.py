"""Null is undefined. Each row corresponds to a single policy/resource pair."""

from statistics import mean


def ratio(a, b):
    return a / b if b else None


def summarize(rows):
    stats = {}
    for m in "ABCD":
        a = [r for r in rows if r["method"] == m]
        if not a:
            continue
        n = len(a)
        tp, tn, fp, fn = [
            sum(x["label"] == t and x["prediction"] is v for x in a)
            for t, v in [(1, True), (0, False), (0, True), (1, False)]
        ]
        seconds = sum(x["seconds"] for x in a)
        counts = tp + tn + fp + fn
        s = dict(
            n=n,
            tp=tp,
            tn=tn,
            fp=fp,
            fn=fn,
            coverage=counts / n,
            abstention=(n - counts) / n,
            accuracy=ratio(tp + tn, counts),
            precision=ratio(tp, tp + fp),
            recall=ratio(tp, tp + fn),
            f1=ratio(2 * tp, 2 * tp + fp + fn),
            fpr=ratio(fp, fp + tn),
            fnr=ratio(fn, fn + tp),
            seconds=seconds,
            mean_s=seconds / n,
            throughput=ratio(n, seconds),
            errors=sum(x["decision"] == "PROCESSING_ERROR" for x in a),
        )
        stats[m] = s
        if m == "A":
            continue
        attempts = [x for x in a if x["expected"] == "ACCEPTED"]
        gaps = [x for x in a if x["expected"] == "NEEDS_CONTEXT"]
        candidates = [x for x in a if x.get("candidate")]
        valid = [x for x in candidates if x["audit"]["corrected"]]
        released = [x for x in candidates if x["decision"] in ("PROPOSED", "ACCEPTED")]
        accepted = sum(
            x.get("audit", {}).get("decision") == "ACCEPTED" for x in attempts
        )

        def passed(x, k):
            return x.get("audit", {}).get("checks", {}).get(k, False)

        def kept(x):
            return all(
                passed(x, k)
                for k in (
                    "Required behavior",
                    "Resources retained",
                    "Relationships intact",
                    "Unrelated resources intact",
                )
            )

        s.update(
            attempts=len(attempts),
            verified=accepted,
            acceptance=ratio(accepted, len(attempts)),
            resolution=ratio(
                sum(passed(x, "Target cleared") for x in attempts), len(attempts)
            ),
            gaps=len(gaps),
            escalation=ratio(
                sum(x["decision"] == "NEEDS_CONTEXT" for x in gaps), len(gaps)
            ),
            false_escalations=sum(
                x["decision"] == "NEEDS_CONTEXT" and x not in gaps for x in a
            ),
            candidates=len(candidates),
            valid=len(valid),
            validity=ratio(len(valid), len(candidates)),
            preservation=ratio(sum(kept(x) for x in valid), len(valid)),
            regression=ratio(sum(bool(x["audit"]["new"]) for x in valid), len(valid)),
            unnecessary=ratio(
                sum(
                    bool(x["audit"]["modified"]) and not passed(x, "Minimal change")
                    for x in valid
                ),
                len(valid),
            ),
            released=len(released),
            unsafe_released=sum(x["audit"]["decision"] != "ACCEPTED" for x in released),
            changed_resources=sum(len(x["audit"]["modified"]) for x in valid),
            mean_audit_s=mean(x.get("audit_s", 0) for x in a),
            inference_s=mean(x["usage"]["latency"] for x in a),
            input_tokens=sum(x["usage"]["input_tokens"] for x in a),
            output_tokens=sum(x["usage"]["output_tokens"] for x in a),
        )
    return stats

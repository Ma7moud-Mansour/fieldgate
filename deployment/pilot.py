"""Live API rehearsal, returning the actual results for review."""

import json, os, httpx, platform, hashlib, time
from pathlib import Path
from backend.run import now


def main():
    with httpx.Client(
        base_url="http://127.0.0.1:8080", timeout=125, trust_env=False
    ) as api:
        info = api.get("/api/health").raise_for_status().json()
        assert (
            info["available"] and not info["replay"] and info["prompt"] == "bounded-v3"
        )
        cases = api.get("/api/state").raise_for_status().json()["cases"]
        results = {
            "health": info,
            "started": now(),
            "os": platform.platform(),
            "service": os.environ.get("AWS_EXECUTION_ENV", "Local"),
            "region": os.environ.get("AWS_REGION"),
            "results": [],
        }
        print(
            now(),
            results["service"],
            results["region"],
            "live",
            info["model"],
            "web",
            api.get("/").status_code,
        )
        for i in ["TF-216e8e0", "TF-03b2bfc", "TF-6ea3c1f", "TF-c4e373d"]:
            c = next(x for x in cases if x["sample_id"] == i)
            response = (
                api.post(
                    "/api/analyze",
                    json=dict(
                        text=c["configuration"],
                        method="D",
                        cidr=c["approved_admin_cidr"],
                    ),
                )
                .raise_for_status()
                .json()
            )
            print(
                i,
                response["decision"],
                response["usage"]["output_tokens"],
                "generated tokens",
                round(response["seconds"], 3),
                "s",
            )
            assert response["usage"]["output_tokens"] > 0 and not response["usage"].get(
                "recorded"
            )
            results["results"].append(dict(id=i, **response))
        results["finished"] = now()
        p = Path("pilot-results.json")
        p.write_bytes(json.dumps(results).encode())
        print("SHA256", hashlib.sha256(p.read_bytes()).hexdigest())
        print(p.resolve())


if __name__ == "__main__":
    main()

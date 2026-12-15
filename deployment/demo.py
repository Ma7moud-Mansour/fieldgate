"""Exercise the cloud API while preview.sh is running."""

import json
import urllib.request as http

url = "http://127.0.0.1:8080"
print("Web index", http.urlopen(url).status)
print("API status", json.load(http.urlopen(url + "/api/health")))
s = json.load(http.urlopen(url + "/api/state"))
print("S3", s["cloud"]["bucket"], "Cases", len(s["cases"]))
for c in s["cases"]:
    if c["sample_id"] in ["TF-03b2bfc", "TF-6ea3c1f", "TF-216e8e0", "TF-c4e373d"]:
        body = json.dumps(
            dict(text=c["configuration"], method="D", cidr=c["approved_admin_cidr"])
        ).encode()
        req = http.Request(
            url + "/api/analyze",
            data=body,
            headers={"Content-Type": "application/json"},
        )
        r = json.load(http.urlopen(req))
        print(
            c["sample_id"],
            r["original"]["policy"],
            r["decision"],
            "recorded inference:",
            r["usage"]["recorded"],
        )
        assert (
            r["decision"] == c["expected_decision"]
            or c["sample_id"] == "TF-c4e373d"
            and r["decision"] == "REJECTED"
        )

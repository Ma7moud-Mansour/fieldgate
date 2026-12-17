"""AL2023 uses the installed AWS CLI and the instance profile."""

import json
import os
import subprocess
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from infra.worker import process


def main():
    root = "s3://" + os.environ["BUCKET"] + "/"

    def cp(a, b):
        subprocess.run(["aws", "s3", "cp", a, b, "--only-show-errors"], check=True)

    with tempfile.TemporaryDirectory() as tmp:

        def read(k):
            cp(root + k, tmp + "/blob")
            return Path(tmp + "/blob").read_bytes()

        def write(k, blob):
            Path(tmp + "/out").write_bytes(blob)
            cp(tmp + "/out", root + k)

        receipt = process(read, write, "ec2", os.environ["INPUT_SHA"])
        result = json.loads(read(receipt["key"]))
    if os.environ.get("SERVE") != "yes":
        return
    # Serve aggregate results only. No raw configuration or write endpoint.
    report = json.dumps(
        {k: v["D"]["verified"] for k, v in result["metrics"].items()}
    ).encode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path not in ("/health", "/verified"):
                self.send_error(404)
                return
            body = b"ok" if self.path == "/health" else report
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()


if __name__ == "__main__":
    main()

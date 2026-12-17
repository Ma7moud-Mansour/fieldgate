"""Local AWS API simulation. Launch only under Moto with fake, scoped credentials."""

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import boto3
from moto import mock_aws

from infra.prepare import prepare
from infra.worker import handler


@mock_aws
def simulate():
    from deployment.sync import transfer

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        key = prepare(folder)
        client = boto3.client("s3", region_name="us-east-1")
        name = "fieldgate-offline-fixture"
        client.create_bucket(Bucket=name)
        client.put_bucket_versioning(
            Bucket=name, VersioningConfiguration={"Status": "Enabled"}
        )
        for path in folder.glob("*/*"):
            client.put_object(
                Bucket=name,
                Key=path.relative_to(folder).as_posix(),
                Body=path.read_bytes(),
                ServerSideEncryption="AES256",
            )
        source = folder / "processed/cases.json"
        assert (
            transfer(client, name, "processed/live/cases.json", source)
            == source.read_bytes()
        )
        with patch.dict(
            os.environ,
            {"BUCKET": name, "INPUT_SHA": key, "AWS_DEFAULT_REGION": "us-east-1"},
        ):
            for context in (object(), None):
                receipt = handler({}, context)
                output = json.loads(
                    client.get_object(Bucket=name, Key=receipt["key"])["Body"].read()
                )
                for rid, score in output["metrics"].items():
                    assert (
                        score
                        == json.loads(
                            Path("experiments/results", rid, "run.json").read_bytes()
                        )["metrics"]
                    )
                assert len(output["metrics"]) == 15
                print(
                    "SIMULATED", receipt["engine"], "handler: all 15 aggregates match"
                )
        print("No AWS deployment. Moto used in memory.")


if __name__ == "__main__":
    simulate()

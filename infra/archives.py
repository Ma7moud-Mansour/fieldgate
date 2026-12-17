"""The fixed evaluation subset excludes any new or partial runs."""

from pathlib import Path

IDS = [
    "370510ed5cc1",
    "88b9f996a6c9",
    "d684f24a2d89",
    "bfffeab7b6f3",
    "c65539f027d7",
    "1562dd234200",
    "ed4804860ca6",
    "249a385b0f08",
    "afc6ebf866b9",
    "ea26870018b4",
    "0f6879d6cd45",
    "d4e85a6c9559",
    "263487f7ed1c",
    "ec9c35162ee7",
    "c62bc4d7cf26",
]


def summaries():
    for rid in IDS:
        yield Path("experiments/results", rid, "run.json")

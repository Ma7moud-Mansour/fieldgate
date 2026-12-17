"""Package only the source files required by a live AWS CloudShell session."""

from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

with ZipFile("fieldgate-live.zip", "w", ZIP_DEFLATED) as z:
    for f in [
        *Path("backend").glob("*.py"),
        *Path("frontend").glob("*"),
        Path("requirements.txt"),
        *[
            Path("deployment") / x
            for x in [
                "__init__.py",
                "cpu.py",
                "live.py",
                "sync.py",
                "live.sh",
                "pilot.py",
                "pilot.sh",
            ]
        ],
    ]:
        z.writestr(f.as_posix(), f.read_bytes().replace(b"\r\n", b"\n"))

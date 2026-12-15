"""Extract only Ollama and its CPU libraries from the official Linux archive."""

import sys, tarfile, shutil
from pathlib import Path
import zstandard

base = Path(sys.argv[1]).resolve()
reader = zstandard.ZstdDecompressor().stream_reader(
    sys.stdin.buffer, read_across_frames=True
)
with tarfile.open(fileobj=reader, mode="r|") as archive:
    for item in archive:
        path = Path(item.name)
        if not item.isfile() or not (
            path.as_posix() == "bin/ollama"
            or (
                path.as_posix().startswith("lib/ollama/")
                and not any(
                    x in item.name.lower()
                    for x in ("cuda", "rocm", "vulkan", "nvidia", "hipblas")
                )
            )
        ):
            continue
        dest = (base / path).resolve()
        if not dest.is_relative_to(base):
            raise ValueError("Invalid archive path")
        dest.parent.mkdir(parents=True, exist_ok=True)
        with archive.extractfile(item) as f, dest.open("wb") as out:
            shutil.copyfileobj(f, out)
        dest.chmod(0o700)
for library in (base / "lib/ollama").glob("*.so.1.*"):
    for suffix in (".so.1", ".so"):
        alias = library.with_name(library.name.split(".so.")[0] + suffix)
        if not alias.exists():
            alias.symlink_to(library.name)
if not (base / "bin/ollama").exists():
    raise ValueError("Missing executable")
print("CPU runtime ready")

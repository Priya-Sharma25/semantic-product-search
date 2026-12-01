"""Download and unpack the deploy archive (used by Render's build command).

Reads RL_ARTIFACT_URL (where reviewlens-artifacts.tar.gz is hosted) and, if set, RL_ARTIFACT_SHA256
to verify the download. Unpacks into the artifacts folder:  index/lite, eval/, tuning/.

    RL_ARTIFACT_URL=https://... python -m pipeline.fetch_artifacts
"""
import hashlib
import os
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from app.config import get_settings


def safe_extract(tar: tarfile.TarFile, dest: Path) -> None:
    dest = dest.resolve()
    for m in tar.getmembers():
        target = (dest / m.name).resolve()
        if not str(target).startswith(str(dest)) or m.issym() or m.islnk():
            raise SystemExit(f"Refusing unsafe archive entry: {m.name}")
    tar.extractall(dest)


def main() -> None:
    url = os.environ.get("RL_ARTIFACT_URL")
    if not url:
        sys.exit("Set RL_ARTIFACT_URL to the address of reviewlens-artifacts.tar.gz.")
    expected = os.environ.get("RL_ARTIFACT_SHA256", "").strip().lower()
    dest = get_settings().artifacts_dir
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".tar.gz") as tmp:
        print(f"downloading {url} …", flush=True)
        with urllib.request.urlopen(url, timeout=300) as r:
            h = hashlib.sha256()
            while chunk := r.read(1 << 20):
                tmp.write(chunk)
                h.update(chunk)
        tmp.flush()
        if expected and h.hexdigest() != expected:
            sys.exit(f"Checksum mismatch: got {h.hexdigest()}, expected {expected}.")
        with tarfile.open(tmp.name, "r:gz") as tar:
            safe_extract(tar, dest)
    print(f"unpacked into {dest}: " + ", ".join(sorted(p.name for p in dest.iterdir())))


if __name__ == "__main__":
    main()

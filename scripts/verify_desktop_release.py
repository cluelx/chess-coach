"""Validate the exact application artifact set before producing a draft."""
import base64
import hashlib
from pathlib import Path
import re
import sys


def verify(root: Path, version: str) -> None:
    import yaml

    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Invalid version")
    prefix = f"chess-coach-{version}"
    win = f"{prefix}-windows-x64-portable.zip"
    mac_zip = f"{prefix}-arm64.zip"
    dmg = f"{prefix}-arm64.dmg"
    channels = {"latest-mac.yml": (mac_zip, dmg)}
    checksum = win + ".sha256"
    allowed = set(channels) | {win, checksum, mac_zip, dmg}
    allowed.update(name + ".blockmap" for name in (mac_zip, dmg))
    for file in root.iterdir():
        if file.is_symlink() or not file.is_file() or file.name not in allowed or not file.stat().st_size:
            raise ValueError(f"Unexpected or empty artifact: {file.name}")
    with (root / win).open("rb") as handle:
        win_digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if (root / checksum).read_text(encoding="ascii").strip() != f"{win_digest}  {win}":
        raise ValueError("Bad Windows ZIP digest")
    for name, expected in channels.items():
        metadata = yaml.safe_load((root / name).read_text(encoding="utf-8"))
        if metadata["version"] != version or metadata.get("path") not in expected:
            raise ValueError(f"Invalid version or path in {name}")
        files = metadata["files"]
        if sorted(item["url"] for item in files) != sorted(expected):
            raise ValueError(f"Wrong file list in {name}")
        for item in files:
            path = root / item["url"]
            with path.open("rb") as handle:
                digest = base64.b64encode(hashlib.file_digest(handle, "sha512").digest()).decode()
            if item["sha512"] != digest or item["size"] != path.stat().st_size:
                raise ValueError(f"Bad digest or size for {path.name}")
            if metadata["path"] == path.name and metadata["sha512"] != digest:
                raise ValueError(f"Bad default digest in {name}")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), sys.argv[2])

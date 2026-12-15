"""Download the official Stockfish binary for the current (or selected) platform.

Usage:
    python scripts/fetch_engine.py                      # auto-detect platform/arch
    python scripts/fetch_engine.py --platform win --arch x64 --output desktop-resources/engine
    python scripts/fetch_engine.py --version 17.1

The binary is stored as <output>/stockfish(.exe). Distribution notes are written
next to it because Stockfish is GPLv3.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import platform
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

REPO = "official-stockfish/Stockfish"
API = "https://api.github.com/repos/{repo}/releases/{ref}"


def detect_target() -> tuple[str, str]:
    system = sys.platform
    if system.startswith("win"):
        plat = "win"
    elif system == "darwin":
        plat = "mac"
    else:
        plat = "linux"
    machine = platform.machine().lower()
    arch = "arm64" if machine in ("arm64", "aarch64") else "x64"
    return plat, arch


def asset_patterns(plat: str, arch: str) -> list[list[str]]:
    """Ordered preference of required substrings for release asset names."""
    if plat == "win":
        return [["windows", "x86-64", "avx2"], ["windows", "x86-64"]]
    if plat == "mac":
        if arch == "arm64":
            return [["macos", "m1"], ["macos", "apple-silicon"], ["macos", "arm64"]]
        return [["macos", "x86-64", "avx2"], ["macos", "x86-64"]]
    return [["ubuntu", "x86-64", "avx2"], ["ubuntu", "x86-64"], ["linux", "x86-64"]]


def pick_asset(assets: list[dict], plat: str, arch: str) -> dict | None:
    candidates = [
        a for a in assets
        if a.get("name", "").lower().endswith((".zip", ".tar"))
    ]
    for group in asset_patterns(plat, arch):
        for asset in candidates:
            name = asset["name"].lower()
            if all(part in name for part in group):
                return asset
    return None


def fetch_release(version: str | None) -> dict:
    ref = f"tags/{version}" if version else "latest"
    request = urllib.request.Request(
        API.format(repo=REPO, ref=ref),
        headers={"Accept": "application/vnd.github+json", "User-Agent": "chess-coach-build"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read(2 * 1024 * 1024).decode("utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def extract_binary(archive: Path, target: Path, plat: str) -> Path:
    wanted = "stockfish.exe" if plat == "win" else "stockfish"
    workdir = Path(tempfile.mkdtemp(prefix="stockfish-"))
    try:
        if archive.suffix == ".zip":
            with zipfile.ZipFile(archive) as zf:
                zf.extractall(workdir)
        else:
            with tarfile.open(archive) as tf:
                tf.extractall(workdir, filter="data")
        # 官方 Release 包内文件名带平台后缀，例如 stockfish-windows-x86-64-avx2.exe /
        # stockfish-ubuntu-x86-64-avx2 / stockfish-macos-m1-apple-silicon。
        candidates: list[Path] = []
        for path in sorted(workdir.rglob("*")):
            if not path.is_file():
                continue
            name = path.name.lower()
            if not name.startswith("stockfish"):
                continue
            if plat == "win" and not name.endswith(".exe"):
                continue
            if plat != "win" and path.suffix.lower() in (".txt", ".md", ".json", ".zip", ".tar", ".exe"):
                continue
            candidates.append(path)
        if not candidates:
            names = ", ".join(str(p.relative_to(workdir)) for p in workdir.rglob("*") if p.is_file())
            raise SystemExit(f"压缩包内文件：{names}\n未找到匹配的 {wanted}")
        candidates.sort(key=lambda p: (p.name.lower() != wanted, len(p.name), str(p).lower()))
        final = target / wanted
        final.parent.mkdir(parents=True, exist_ok=True)
        if final.exists():
            final.unlink()
        final.write_bytes(candidates[0].read_bytes())
        if plat != "win":
            final.chmod(0o755)
        return final
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def write_notices(target: Path, release: dict, asset_name: str, sha: str) -> None:
    notice = (
        "Stockfish — UCI chess engine\n"
        f"Version / tag: {release.get('tag_name')}\n"
        f"Asset: {asset_name}\n"
        f"Source: https://github.com/{REPO}/releases/tag/{release.get('tag_name')}\n"
        "License: GNU General Public License v3.0 (GPLv3)\n"
        "This package redistributes the Stockfish binary unmodified. Corresponding source code:\n"
        f"https://github.com/{REPO}/tree/{release.get('tag_name')}\n"
    )
    (target / "STOCKFISH_NOTICE.txt").write_text(notice, encoding="utf-8")
    license_path = target / "GPLv3.txt"
    if not license_path.is_file():
        # GPLv3 要求随二进制分发许可证全文；下载失败不阻塞构建（仓库内已有同文件）。
        try:
            request = urllib.request.Request(
                "https://www.gnu.org/licenses/gpl-3.0.txt", headers={"User-Agent": "chess-coach-build"}
            )
            with urllib.request.urlopen(request, timeout=30) as response:
                license_path.write_bytes(response.read())
        except Exception as exc:  # noqa: BLE001
            print(f"warning: 未能下载 GPLv3 全文（{exc}），请确认 GPLv3.txt 已随包提供", file=sys.stderr)
    (target / "engine.json").write_text(
        json.dumps(
            {
                "name": "stockfish",
                "tag": release.get("tag_name"),
                "asset": asset_name,
                "sha256": sha,
                "source": f"https://github.com/{REPO}/releases/tag/{release.get('tag_name')}",
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def main() -> int:
    default_plat, default_arch = detect_target()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=["win", "mac", "linux"], default=default_plat)
    parser.add_argument("--arch", choices=["x64", "arm64"], default=default_arch)
    parser.add_argument("--output", type=Path, default=Path("desktop-resources/engine"))
    parser.add_argument("--version", default=os.environ.get("STOCKFISH_VERSION") or "")
    args = parser.parse_args()

    release = fetch_release(args.version or None)
    asset = pick_asset(release.get("assets") or [], args.platform, args.arch)
    if asset is None:
        available = ", ".join(a.get("name", "") for a in release.get("assets") or [])
        raise SystemExit(f"没有匹配 {args.platform}/{args.arch} 的资产。可用：{available}")
    print(f"Downloading {asset['name']} from {asset['browser_download_url']}", flush=True)
    target = args.output.resolve()
    target.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(asset["browser_download_url"], timeout=300) as response:
        data = response.read()
    known_sha = (asset.get("digest") or "").replace("sha256:", "").lower()
    actual_sha = hashlib.sha256(data).hexdigest()
    if known_sha and known_sha != actual_sha:
        raise SystemExit(f"SHA256 不匹配：API={known_sha} 实际={actual_sha}")
    suffix = ".zip" if asset["name"].lower().endswith(".zip") else ".tar"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
        handle.write(data)
        archive = Path(handle.name)
    try:
        binary = extract_binary(archive, target, args.platform)
    finally:
        archive.unlink(missing_ok=True)
    write_notices(target, release, asset["name"], actual_sha)
    print(f"Saved {binary} ({binary.stat().st_size} bytes, sha256={actual_sha})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

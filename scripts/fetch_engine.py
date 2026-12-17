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
        return [["windows", "x86-64"]] if arch == "x64" else []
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
            if plat == "win" and not name.endswith(("-windows-x86-64.zip", "-windows-x86-64.tar")):
                continue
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


def verify_arch(data: bytes, plat: str, arch: str) -> None:
    if plat == "win":
        offset = int.from_bytes(data[60:64], "little")
        if arch != "x64" or data[:2] != b"MZ" or data[offset:offset + 6] != b"PE\0\0\x64\x86":
            raise SystemExit("Stockfish 不是 Windows x64 PE")
    if plat == "mac":
        cpu = {"arm64": 0x0100000C, "x64": 0x01000007}[arch]
        if data[:4] != bytes.fromhex("cffaedfe") or int.from_bytes(data[4:8], "little") != cpu:
            raise SystemExit("Stockfish Mach-O 架构不匹配")


def extract_binary(archive: Path, target: Path, plat: str, arch: str | None = None) -> Path:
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
        data = candidates[0].read_bytes()
        if arch:
            verify_arch(data, plat, arch)
        with tempfile.NamedTemporaryFile(dir=target, delete=False) as handle:
            handle.write(data)
            temp_file = Path(handle.name)
        try:
            os.replace(temp_file, final)
        finally:
            temp_file.unlink(missing_ok=True)
        if plat != "win":
            final.chmod(0o755)
        return final
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def copy_corresponding_source(archive: Path, target: Path) -> None:
    """Keep source files from the same verified official asset, not an unrelated HEAD."""
    with zipfile.ZipFile(target / "stockfish-source.zip", "w", zipfile.ZIP_DEFLATED) as out:
        def keep(name):
            p = Path(name)
            if p.is_absolute() or ".." in p.parts or not p.parts:
                return False
            return "src" in p.parts or "scripts" in p.parts or p.name in (
                "AUTHORS", "Copying.txt", "README.md", "CONTRIBUTING.md", "CITATION.cff")
        if archive.suffix.lower() == ".zip":
            with zipfile.ZipFile(archive) as src:
                for item in src.infolist():
                    if not item.is_dir() and keep(item.filename):
                        out.writestr(item.filename, src.read(item))
        else:
            with tarfile.open(archive) as src:
                for item in src.getmembers():
                    if item.isfile() and keep(item.name):
                        out.writestr(item.name, src.extractfile(item).read())
        if not any(n.endswith("src/main.cpp") for n in out.namelist()):
            raise RuntimeError("Missing Stockfish source in official asset")


def write_notices(target: Path, release: dict, asset_name: str, sha: str) -> None:
    notice = (
        "Stockfish — UCI chess engine\n"
        f"Version / tag: {release.get('tag_name')}\n"
        f"Asset: {asset_name}\n"
        f"Source: https://github.com/{REPO}/releases/tag/{release.get('tag_name')}\n"
        "License: GNU General Public License v3.0 (GPLv3)\n"
        "This package redistributes the Stockfish binary unmodified. See stockfish-source.zip.\n"
        "Corresponding source code:\n"
        f"https://github.com/{REPO}/tree/{release.get('tag_name')}\n"
    )
    (target / "STOCKFISH_NOTICE.txt").write_text(notice, encoding="utf-8")
    license_path = target / "GPLv3.txt"
    if not license_path.is_file():
        source = Path(__file__).resolve().parents[1] / "desktop-resources/engine/GPLv3.txt"
        if not source.is_file():
            raise SystemExit("缺少 Stockfish GPLv3 许可文件")
        shutil.copy2(source, license_path)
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
    parser.add_argument("--sha256", default=os.environ.get("STOCKFISH_SHA256", ""))
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+", args.version) or not re.fullmatch(r"[a-fA-F0-9]{64}", args.sha256):
        raise SystemExit("请指定 --version 和该平台官方归档的 --sha256，不自动安装 latest")
    if args.version == "sf_18" and (args.platform, args.arch) in (("win", "x64"), ("mac", "arm64")):
        # GitHub's unauthenticated API is often rate-limited on build machines.
        # These are exact release assets, not a best-match or a changing latest.
        name, digest = {
            ("win", "x64"): ("stockfish-windows-x86-64.zip", "40cc975817e7eee270b03f354810d20956df565420d320f6dd37d454dc81a139"),
            ("mac", "arm64"): ("stockfish-macos-m1-apple-silicon.tar", "4d77c4aa3ad9bd1ea8111f2ac5a4620fe7ebf998d6893bf828d49ccd579c8cb0"),
        }[(args.platform, args.arch)]
        release = {"tag_name": args.version, "assets": [{"name": name, "digest": "sha256:" + digest,
                   "browser_download_url": f"https://github.com/{REPO}/releases/download/{args.version}/{name}"}]}
    else:
        release = fetch_release(args.version)
    if release.get("tag_name") != args.version or release.get("draft"):
        raise SystemExit("Stockfish Release 与固定版本不符")
    asset = pick_asset(release.get("assets") or [], args.platform, args.arch)
    if asset is None:
        available = ", ".join(a.get("name", "") for a in release.get("assets") or [])
        raise SystemExit(f"没有匹配 {args.platform}/{args.arch} 的资产。可用：{available}")
    print(f"Downloading {asset['name']} from {asset['browser_download_url']}", flush=True)
    target = args.output.resolve()
    target.mkdir(parents=True, exist_ok=True)
    if not asset["browser_download_url"].startswith(f"https://github.com/{REPO}/releases/download/{args.version}/"):
        raise SystemExit("不是预期的官方发布地址")
    with urllib.request.urlopen(asset["browser_download_url"], timeout=300) as response:
        data = response.read(256 * 1024 * 1024 + 1)
    if len(data) > 256 * 1024 * 1024:
        raise SystemExit("引擎文件过大")
    known_sha = (asset.get("digest") or "").replace("sha256:", "").lower()
    actual_sha = hashlib.sha256(data).hexdigest()
    if actual_sha != args.sha256.lower() or (known_sha and known_sha != actual_sha):
        raise SystemExit(f"SHA256 不匹配：API={known_sha} 实际={actual_sha}")
    suffix = ".zip" if asset["name"].lower().endswith(".zip") else ".tar"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
        handle.write(data)
        archive = Path(handle.name)
    try:
        binary = extract_binary(archive, target, args.platform, args.arch)
        copy_corresponding_source(archive, target)
    finally:
        archive.unlink(missing_ok=True)
    write_notices(target, release, asset["name"], actual_sha)
    print(f"Saved {binary} ({binary.stat().st_size} bytes, sha256={actual_sha})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

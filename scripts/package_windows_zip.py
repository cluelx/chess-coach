"""Verify a Windows build and atomically replace the portable ZIP."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
GUIDE = "使用说明.txt"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_content(app, manifest):
    required = {"Chess Coach.exe", "resources/backend/chess-coach-backend.exe", "resources/app.asar",
                "resources/engine/stockfish.exe", "resources/engine/stockfish-source.zip",
                "resources/engine/GPLv3.txt", "resources/engine/STOCKFISH_NOTICE.txt",
                "resources/models/fenshot/current/chess-tiles-v2.onnx", "resources/models/fenshot/LICENSE",
                "resources/notices/python-dependencies.zip", "resources/seed/chess_coach.db",
                "resources/THIRD_PARTY_NOTICES.md", "resources/backend/_internal/vendor/binprop/LICENSE"}
    assert not required - manifest.keys(), required - manifest.keys()
    assert manifest["resources/engine/stockfish.exe"] == "9bde420202717ce083412027fbfb8c5c935b537591d712be8a8a8bae92f6e8d6"
    for name in manifest:
        n = name.lower()
        if any(x in n for x in ("silman", "/web/tutorials/", "codebuddy-headless", "codebuddy-profile",
                                ".env", ".npmrc", "secrets.bin", "cookies.sqlite", "credentials.json", "/lessons/")):
            raise ValueError("Unexpected content: " + name)
        if n.endswith((".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3", ".log", ".whl", ".mp4", ".wav")) and n != "resources/seed/chess_coach.db":
            raise ValueError("Unexpected private data or extra package: " + name)
    prefix = "resources/backend/_internal"
    assert prefix+"/web/review-lab/features.js" in manifest,"Missing reachable concept visualization"
    assert "resources/knowledge/chess_kb_collection.zip" in manifest,"Missing public opening data"
    required_runtime = ("vendor/video-parser/PARSER-MANIFEST.json", "vendor/whisper-tiny/model.bin",
                        "src/concept-stability-sha256.json", "web/academy/ui.js",
                        "web/first-game/course.zh-CN.json", "web/first-game/player.js")
    for rel in required_runtime:
        if f"{prefix}/{rel}" not in manifest:
            raise ValueError(f"Missing runtime file: {rel}")
    lock = json.loads((ROOT / "desktop/locks/media-assets.json").read_text(encoding="utf-8"))["ffmpeg"]
    media = {**lock["files"], **lock["archives"]}
    media.pop(lock["binary_archive"])
    for rel, spec in media.items():
        if manifest.get(f"{prefix}/vendor/ffmpeg/{rel}") != spec["sha256"]:
            raise ValueError(f"Bundled FFmpeg file is missing or invalid: {rel}")
    for program in ("ffmpeg.exe", "ffprobe.exe"):
        executable = app / prefix / "vendor/ffmpeg/bin" / program
        subprocess.run([str(executable), "-version"], check=True, timeout=30)
    db = app / "resources" / "seed" / "chess_coach.db"
    with sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True) as conn:
        assert conn.execute("pragma integrity_check").fetchone()[0] == "ok"
        tables = conn.execute("select name from sqlite_master where type='table'").fetchall()
        populated = {}
        for name, in tables:
            total = conn.execute('select count(*) from "' + name.replace('"', '""') + '"').fetchone()[0]
            if total:
                populated[name] = total
        assert populated == {"puzzle": 34745, "puzzle_theme": 104568}, populated
    print("[ok] engine verified; seed integrity and only populated tables:", populated, flush=True)



def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    app = args.app.resolve()
    output = args.output.resolve()
    files = {p.relative_to(app).as_posix(): digest(p) for p in sorted(app.rglob("*")) if p.is_file()}
    check_content(app, files)
    guide = (ROOT / "desktop/PORTABLE.zh-CN.txt").read_text(encoding="utf-8")
    guide = guide.replace("\n", "\r\n").encode("utf-8-sig")
    expected = {**files, GUIDE: hashlib.sha256(guide).hexdigest()}
    with tempfile.TemporaryDirectory(prefix=".portable-", dir=output.parent) as stage:
        temporary = Path(stage) / output.name
        with zipfile.ZipFile(temporary, "x", zipfile.ZIP_DEFLATED, compresslevel=4) as archive:
            for rel in files:
                archive.write(app / rel, "Chess Coach/" + rel)
            archive.writestr("Chess Coach/" + GUIDE, guide)
        with zipfile.ZipFile(temporary) as archive:
            names = archive.namelist()
            if len(names) != len(expected) or set(names) != {"Chess Coach/" + rel for rel in expected}:
                raise ValueError("ZIP manifest does not match application.")
            for rel, sha in expected.items():
                with archive.open("Chess Coach/" + rel) as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
                        raise ValueError("ZIP content mismatch: " + rel)
        checksum = digest(temporary)
        os.replace(temporary, output)
    output.with_suffix(".zip.sha256").write_text(f"{checksum}  {output.name}\n", encoding="ascii")
    print(f"Verified {len(expected)} ZIP entries, {output.stat().st_size:,} bytes, SHA256 {checksum}")


if __name__ == "__main__":
    main()

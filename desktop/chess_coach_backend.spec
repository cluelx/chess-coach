# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir spec for the Chess Coach desktop backend.

Build from repository root:
    pyinstaller desktop/chess_coach_backend.spec --noconfirm \
        --distpath dist-backend --workpath build/backend
"""
from pathlib import Path
import hashlib
import json
import os

from PyInstaller.config import CONF
from PyInstaller.utils.hooks import (collect_submodules, collect_data_files, collect_dynamic_libs,
                                   collect_delvewheel_libs_directory, copy_metadata)

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821 - SPECPATH is the spec's directory
SRC = ROOT / "src"
BUILD_FULL = os.getenv('CHESS_COACH_BUILD_EDITION')=='full'

datas = []

# Web UI assets. tutorial/ is kept (editor template); tutorials/ (old courses including
# third-party material) is deliberately excluded from desktop distribution.
for path in sorted((ROOT / "web").rglob("*")):
    if not path.is_file():
        continue
    rel = path.relative_to(ROOT / "web")
    if rel.parts and (rel.parts[0] == "tutorials" or rel.as_posix() == "vendor/tmp.js"):
        continue
    if "__pycache__" in rel.parts:
        continue
    datas.append((str(path), str((Path("web") / rel).parent)))

# JSON data files that live next to modules
for rel in ("learning_modules/terms.json", "coach_video_catalog.json"):
    source = SRC / rel
    if source.is_file():
        datas.append((str(source), str((Path("src") / rel).parent)))

# Record source provenance before compilation without shipping or shadowing Python modules.
stability_sources = json.loads((SRC / "concept_stability_sources.json").read_text(encoding="utf-8"))
stability_hashes = {}
for rel in stability_sources:
    source = ROOT / rel
    if source.is_symlink() or not source.resolve().is_relative_to(ROOT) or not source.is_file():
        raise ValueError("Invalid concept stability provenance source: " + rel)
    stability_hashes[rel] = hashlib.sha256(source.read_bytes()).hexdigest()
stability_manifest = Path(CONF["workpath"]) / "concept-stability-sha256.json"
stability_manifest.parent.mkdir(parents=True, exist_ok=True)
stability_manifest.write_text(json.dumps(stability_hashes, indent=2) + "\n", encoding="utf-8")
datas.append((str(stability_manifest), "src"))

# BinProp concept library (Python runner + JSON libraries + LICENSE)
vendor_root = ROOT / "vendor" / "binprop"
for path in sorted(vendor_root.rglob("*")):
    if not path.is_file() or "__pycache__" in path.parts:
        continue
    rel = path.relative_to(vendor_root)
    datas.append((str(path), str((Path("vendor") / "binprop" / rel).parent)))

for source, dest in (
    (ROOT / "data" / "demos.json", "data"),
    (ROOT / "VERSION", "."),
):
    if source.is_file():
        datas.append((str(source), dest))

DATA_RESOURCES = [(ROOT/"desktop"/"locks"/"media-assets.json","desktop/locks")]
if BUILD_FULL:
    parser = (ROOT/"vendor"/"video-parser").resolve()
    lock = json.loads((parser/"PARSER-MANIFEST.json").read_text(encoding="utf-8"))
    names = json.loads((parser/"release-files.json").read_text(encoding="utf-8"))
    if not isinstance(names, list) or len(set(names)) != len(names) or "chess_video_parser/__main__.py" not in names:
        raise ValueError("Invalid video parser release file list")
    files = {}
    for name in names:
        p = parser / name
        if p.suffix != ".py" or not p.resolve().is_relative_to(parser) or p.is_symlink() or not p.is_file():
            raise ValueError("Invalid video parser source: "+name)
        files[name] = hashlib.sha256(p.read_bytes()).hexdigest()
        DATA_RESOURCES.append((p,str((Path("vendor/video-parser")/name).parent)))
    lock["source_sha256"] = files
    lock["snapshot_id"] = "stage1-integrated-" + hashlib.sha256(json.dumps(files,sort_keys=True).encode("utf-8")).hexdigest()
    frozen_manifest = Path(CONF["workpath"]) / "PARSER-MANIFEST.json"
    frozen_manifest.parent.mkdir(parents=True,exist_ok=True)
    frozen_manifest.write_text(json.dumps(lock,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    DATA_RESOURCES.append((frozen_manifest,"vendor/video-parser"))
    DATA_RESOURCES.append((parser/"README.md","vendor/video-parser"))
    assets = Path(os.getenv("CHESS_COACH_BUILD_ASSETS", str(ROOT / ".build/assets")))
    ffmpeg = Path(os.environ["CHESS_COACH_BUILD_FFMPEG"])
    manifest = json.loads(DATA_RESOURCES[0][0].read_text(encoding="utf-8"))
    for asset_root, installed, files in (
        (assets / "asr-tiny", Path("vendor/whisper-tiny"), manifest["asr"]["files"]),
        (ffmpeg, Path("vendor/ffmpeg"), manifest["ffmpeg"]["files"]),
        (ffmpeg, Path("vendor/ffmpeg"), {
            name: info for name, info in manifest["ffmpeg"]["archives"].items()
            if name != manifest["ffmpeg"]["binary_archive"]
        }),
    ):
        for name, info in files.items():
            source = asset_root / name
            if not source.is_file() or source.stat().st_size != info["size"]:
                raise ValueError("Missing build asset: " + str(source))
            with source.open("rb") as file:
                if hashlib.file_digest(file, "sha256").hexdigest() != info["sha256"]:
                    raise ValueError("Build asset SHA256 mismatch: " + str(source))
            DATA_RESOURCES.append((source, str((installed / name).parent)))
datas.extend((str(p), dest) for p, dest in DATA_RESOURCES)

hiddenimports = [
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "src.coach_worker",
    "src.desktop_sdk",
    "typing_extensions",
    "anyio._backends._asyncio",
    "anyio.streams.text",
    "anyio.streams.memory",
    "src.coach_auth_worker",
    "src.mcp_server",
    "src.probe_chess_video",
    "src.video_intake",
    "src.model_manager",
    "src.desktop_api",
    "src.fenshot",
    "src.fenshot.detect",
    "src.fenshot.recognize",
    "src.fenshot.scan",
    "src.fenshot.service",
] + collect_submodules("uvicorn")

additional_binaries = []
if BUILD_FULL:
    hiddenimports += ["cv2","av","requests","faster_whisper","ctranslate2","tokenizers","huggingface_hub",
                      "yt_dlp.extractor.lazy_extractors"]
    for p in ("yt_dlp","faster_whisper","ctranslate2","av","tokenizers"):
        hiddenimports += collect_submodules(p)
        datas += collect_data_files(p)
        additional_binaries += collect_dynamic_libs(p)
    for p in ("opencv-python-headless","av","yt-dlp","faster-whisper","ctranslate2","requests","huggingface-hub"):
        datas += copy_metadata(p)
    for p in ("av","cv2","ctranslate2"):
        datas,additional_binaries=collect_delvewheel_libs_directory(p,datas=datas,binaries=additional_binaries)
# Windows uses the pinned FFmpeg CLI. CodeBuddy is acquired by the user.

excludes = [
    "torch",
    "torchvision",
    "imageio_ffmpeg",
    "codebuddy_agent_sdk",
    "playwright",
    "pytest",
    "IPython",
    "matplotlib",
    "pandas",
    "scipy",
    "tkinter",
    "PyQt5",
    "PyQt6",
    "PySide2",
    "PySide6",
] + ([] if BUILD_FULL else ['cv2','yt_dlp','av','faster_whisper','ctranslate2','tokenizers','huggingface_hub'])

a = Analysis(  # noqa: F821
    [str(ROOT / "desktop" / "backend_entry.py")],
    pathex=[str(ROOT)],
    binaries=additional_binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [("X utf8", None, "OPTION")],
    exclude_binaries=True,
    name="chess-coach-backend",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
)

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="chess-coach-backend",
)

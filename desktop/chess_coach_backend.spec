# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir spec for the Chess Coach desktop backend.

Build from repository root:
    pyinstaller desktop/chess_coach_backend.spec --noconfirm \
        --distpath dist-backend --workpath build/backend
"""
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821 - SPECPATH is the spec's directory
SRC = ROOT / "src"

datas = []

# Web UI assets. tutorial/ is kept (editor template); tutorials/ (old courses including
# third-party material) is deliberately excluded from desktop distribution.
for path in sorted((ROOT / "web").rglob("*")):
    if not path.is_file():
        continue
    rel = path.relative_to(ROOT / "web")
    if rel.parts and rel.parts[0] == "tutorials":
        continue
    if "__pycache__" in rel.parts:
        continue
    datas.append((str(path), str((Path("web") / rel).parent)))

# JSON data files that live next to modules
for rel in ("learning_modules/terms.json", "coach_video_catalog.json"):
    source = SRC / rel
    if source.is_file():
        datas.append((str(source), str((Path("src") / rel).parent)))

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

hiddenimports = [
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "src.coach_worker",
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

# Desktop v1 deliberately excludes heavy optional stacks (video/audio/SDK CLI).
excludes = [
    "torch",
    "torchvision",
    "cv2",
    "yt_dlp",
    "av",
    "faster_whisper",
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
]

a = Analysis(  # noqa: F821
    [str(ROOT / "desktop" / "backend_entry.py")],
    pathex=[str(ROOT)],
    binaries=[],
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
    [],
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

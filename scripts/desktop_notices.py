"""Create distributable dependency notices directly from the isolated build env."""
from __future__ import annotations

import argparse
from importlib import metadata as md
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "desktop-resources" / "notices"
PACKAGES = (
    "annotated-types", "anyio", "chess", "click", "fastapi", "flatbuffers", "h11", "idna", "numpy",
    "onnxruntime", "packaging", "pillow", "protobuf", "pydantic", "pydantic-core", "pyinstaller",
    "starlette", "typing-inspection", "typing-extensions", "uvicorn", "zstandard",
    "av", "opencv-python-headless", "yt-dlp", "requests", "urllib3", "certifi", "charset-normalizer",
    "ctranslate2", "faster-whisper", "tokenizers", "huggingface-hub", "hf-xet", "tqdm", "fsspec", "filelock", "PyYAML",
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=OUT)
    out = parser.parse_args().output
    out.mkdir(parents=True, exist_ok=True)
    modules = {}
    with zipfile.ZipFile(out / "python-dependencies.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for name in PACKAGES:
            try:
                package = md.distribution(name)
            except md.PackageNotFoundError:
                continue
            modules[name] = package.version
            for file in package.files or ():
                rel = Path(str(file))
                if rel.is_absolute() or ".." in rel.parts:
                    continue
                if (rel.name.upper().startswith(("LICENSE", "COPYING", "THIRDPARTYNOTICES", "NOTICE"))
                        or name == "chess" and rel.suffix == ".py" and rel.parts[0] == "chess"):
                    candidate=package.locate_file(file)
                    if candidate.is_file():z.write(candidate,name + "/" + rel.as_posix())
        for path in (Path(sys.base_prefix) / "LICENSE.txt", Path(sys.base_prefix) / "LICENSE",
                     Path(sys.base_prefix) / "lib" / "python{}.{}".format(*sys.version_info) / "LICENSE.txt"):
            if path.is_file():
                z.write(path, "python/LICENSE.txt")
                break
        z.writestr("versions.json", json.dumps(modules, indent=2))
        if "chess/chess/__init__.py" not in z.namelist():
            raise RuntimeError("Missing python-chess source")
    print("Packaged Python dependency notices and python-chess source:", len(modules))


if __name__ == "__main__":
    main()

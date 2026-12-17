"""Validate a FENShot ONNX model and build a model-release bundle.

Outputs (in --output):
    <model_file>      copied weights
    manifest.json     fields required by src/model_manager.py
    SHA256SUMS        checksum of the weights
    RELEASE_NOTES.md  release body

Usage:
    python scripts/package_model_release.py --version 1.0.1 \
        --model models/fenshot/current/chess-tiles-v2.onnx --output release-model
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

MODEL_NAME = "fenshot"
TAG_PREFIX = "fenshot-v"
RUNTIME_VERSION = ">=1.20.0,<2.0.0"
PREPROCESS_VERSION = "fenshot-tiles-1.0.0"
POSTPROCESS_VERSION = "fenshot-detect-py-1.0.0"
LICENSE = "MIT (fenshot, SORTINO LABS S.R.L.)"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_onnx(model: Path) -> tuple[tuple[int, ...], float]:
    """Load the ONNX model and run one deterministic inference; returns output shape and empty ratio."""
    import numpy as np
    import onnxruntime as ort

    session = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])
    inputs = session.get_inputs()
    if not inputs:
        raise SystemExit("模型没有输入")
    outputs = session.run(None, {inputs[0].name: np.full((64, 1024), 0.5, dtype=np.float32)})
    probabilities = np.asarray(outputs[0])
    if probabilities.shape != (64, 13):
        raise SystemExit(f"输出形状异常：{probabilities.shape}，期望 (64, 13)")
    if not np.isfinite(probabilities).all():
        raise SystemExit("输出包含非有限值")
    labels = np.array(list("1KQRBNPkqrbnp"))
    prediction = labels[probabilities.argmax(axis=1)]
    if not set(prediction.tolist()) <= set("1KQRBNPkqrbnp"):
        raise SystemExit("输出标签异常")
    return tuple(probabilities.shape), float((prediction == "1").mean())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True, help="模型版本号，例如 1.0.1")
    parser.add_argument("--model", type=Path, required=True, help="ONNX 权重文件")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--min-app-version", default="1.0.0")
    parser.add_argument("--release-tag", default="")
    parser.add_argument("--notes", default="")
    args = parser.parse_args()

    version = args.version.strip().lstrip("vV")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit(f"版本号必须是 x.y.z：{args.version}")
    if not re.fullmatch(r"\d+\.\d+\.\d+", args.min_app_version.strip()):
        raise SystemExit(f"min_app_version 必须是 x.y.z：{args.min_app_version}")
    model = args.model.resolve()
    if not model.is_file():
        raise SystemExit(f"模型文件不存在：{model}")
    if model.stat().st_size > 256 * 1024 * 1024:
        raise SystemExit("模型文件超过 256MB 上限")

    tag = args.release_tag.strip() or f"{TAG_PREFIX}{version}"
    if tag != f"{TAG_PREFIX}{version}":
        raise SystemExit("Release tag 必须匹配模型版本")
    if model.name != "chess-tiles-v2.onnx":
        raise SystemExit("模型文件名必须是 chess-tiles-v2.onnx")
    output = args.output.resolve()
    if output.exists():
        raise SystemExit("输出目录已存在，请使用全新的输出目录")
    output.mkdir(parents=True, exist_ok=False)
    license_file = Path(__file__).resolve().parents[1] / "models/fenshot/LICENSE"
    shutil.copy2(license_file, output / "LICENSE")

    shape, empty_ratio = validate_onnx(model)
    sha = sha256_file(model)
    target = output / model.name
    shutil.copy2(model, target)
    manifest = {
        "schema_version": 1,
        "model_name": MODEL_NAME,
        "model_version": tag,
        "release_tag": tag,
        "model_file": model.name,
        "sha256": sha,
        "size_bytes": model.stat().st_size,
        "runtime": "onnxruntime",
        "runtime_version": RUNTIME_VERSION,
        "preprocess_version": PREPROCESS_VERSION,
        "postprocess_version": POSTPROCESS_VERSION,
        "min_app_version": args.min_app_version.strip(),
        "license": LICENSE,
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (output / "SHA256SUMS").write_text(f"{sha}  {model.name}\n", encoding="utf-8")
    notes = args.notes.strip() or (
        f"FENShot 模型 {tag}\n\n"
        f"- 文件：`{model.name}`（{model.stat().st_size} 字节）\n"
        f"- SHA256：`{sha}`\n"
        f"- 运行时：onnxruntime `{RUNTIME_VERSION}`\n"
        f"- 预处理 / 后处理：`{PREPROCESS_VERSION}` / `{POSTPROCESS_VERSION}`\n"
        f"- 最低软件版本：`{args.min_app_version.strip()}`\n"
        "- 本 Release 仅承载模型，不是软件版本；应用内「模型更新」独立于软件更新。\n"
    )
    (output / "RELEASE_NOTES.md").write_text(notes, encoding="utf-8")
    print(f"model {tag} ok: shape={shape} empty_ratio={empty_ratio:.2f} sha256={sha} size={model.stat().st_size}")
    print(f"bundle: {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

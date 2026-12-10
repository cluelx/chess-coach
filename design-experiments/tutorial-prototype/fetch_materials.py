"""Prototype driver: run the real subtitle + parse tool functions on one video.

Wraps exactly the functions the SDK tools use, so a sample is produced by the same
code path as production:
  src.video_tool.acquire_video  - access check / download / ASR, cache aware
  src.parser_tool.parse_video   - chess-video-parser CLI, resume aware

Usage (from repo root):
  python design-experiments/tutorial-prototype/fetch_materials.py <video-url>
  python design-experiments/tutorial-prototype/fetch_materials.py <24-hex-artifact-id>
"""
import asyncio
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def progress(kind, **data):
    text = data.get("text") or data.get("stage") or data.get("status") or kind
    print(f"  [{kind}] {str(text)[:140]}", flush=True)


async def run(target):
    from src.video_tool import acquire_video
    from src.parser_tool import parse_video

    if re.fullmatch("[a-f0-9]{24}", target):
        artifact = target
        print(f"复用已有媒体产物 {artifact}（跳过字幕获取）")
    else:
        started = time.monotonic()
        result = await acquire_video(target, progress)
        artifact = result["id"]
        print(f"字幕工具完成：artifact={artifact} cached={result['cached']} "
              f"segments={len(result['transcript']['segments'])} "
              f"source={result['transcript'].get('source')} 耗时={time.monotonic() - started:.1f}s")

    started = time.monotonic()
    parsed = await parse_video(artifact, progress)
    print(f"识谱工具完成：status={parsed['status']} 耗时={time.monotonic() - started:.1f}s")
    print(json.dumps({"artifact_id": artifact, "video_id": parsed["video_id"],
                      "part": parsed["part"], "media_sha256": parsed["media_sha256"],
                      "summary": parsed["summary"], "pending_reviews": len(parsed["pending_reviews"]),
                      "graph": parsed["artifacts"]["graph"],
                      "note": parsed["note"]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1]))

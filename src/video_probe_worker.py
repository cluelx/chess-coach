"""Spawn the common video-probe entry point and handle its JSON protocol."""
from __future__ import annotations

import asyncio
import json
import os
import subprocess

from . import paths, runtime
from .video_diagnostics import VideoFailure, report


async def run_probe(source: str, *, timeout: float = 180, reference: str = "") -> dict:
    process = None
    try:
        try:
            process = await asyncio.create_subprocess_exec(
                *runtime.worker_command("probe-video", source),
                cwd=str(paths.app_root()), env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            async with asyncio.timeout(timeout):
                raw, stderr = await process.communicate()
        except TimeoutError:
            exc = VideoFailure("worker_timeout", f"Probe exceeded {timeout:g}s")
            report(exc, worker="probe-video", reference=reference)
            raise exc from None
        except OSError as cause:
            exc = VideoFailure("worker_failed", f"{type(cause).__name__}: {cause}")
            report(exc, worker="probe-video", reference=reference)
            raise exc from None

        out = raw.decode("utf-8", errors="replace").strip()
        try:
            result = json.loads(out.splitlines()[-1])
            if not isinstance(result, dict):
                raise ValueError("not an object")
        except (ValueError, IndexError):
            result = {}
        if process.returncode or result.get("status") != "completed":
            record = result.get("failure")
            if not isinstance(record, dict):
                record = {}
            exc = VideoFailure(record.get("code") or "worker_failed",
                               record.get("diagnostic") or result.get("error") or out[-1600:])
            report(exc, worker="probe-video", reference=reference, exit_code=process.returncode,
                   stderr=stderr.decode("utf-8", errors="replace"))
            raise exc
        return result
    finally:
        if process is not None and process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            await process.wait()


def rejection(result: dict) -> VideoFailure:
    codes = {
        "insufficient_decoded_frames": "decode",
        "no_board_in_sampled_frames": "no_board",
        "persistently_low_recognition_quality": "low_quality",
    }
    reasons = result.get("reasons", [])
    summary = {"reasons": reasons, "metrics": result.get("metrics", {}),
               "frames": [{k: s[k] for k in ("requested_s", "error", "ffmpeg_exit", "diagnostic") if k in s}
                          for s in result.get("samples", []) if s.get("error")]}
    return VideoFailure(next((codes[x] for x in reasons if x in codes), "uncertain"),
                        json.dumps(summary, ensure_ascii=False))

"""Sparse compatibility probe using the same Stage1 modules and model as parse."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
from urllib.parse import parse_qs, urlsplit
import uuid

from . import paths
from .video_diagnostics import safe_detail, stage, VideoFailure


class _QuietExtractor:
    """Do not print raw downloader diagnostics, request headers, or media URLs."""
    def debug(self, msg):
        pass

    warning = error = debug


def _remote(source):
    from yt_dlp import YoutubeDL
    from .video_access import check_access
    from .video_intake import canonical_url

    with stage("source_link"):
        canonical = canonical_url(source)
    parts = urlsplit(canonical)
    bilibili = parts.hostname == "www.bilibili.com"
    part = int(parse_qs(parts.query).get("p", ["1"])[0])
    with YoutubeDL({
        "quiet": True, "noplaylist": True, "logger": _QuietExtractor(),
        "format": "bestvideo[height<=720]/best[height<=720]",
        "socket_timeout": 15, "retries": 1,
    }) as ydl:
        if bilibili:
            with stage("access_unknown"):
                # Never begin remote frame reads if independent access checks fail.
                check_access(ydl, canonical)
        with stage("metadata"):
            info = ydl.extract_info(canonical, download=False)
            if not isinstance(info, dict) or not info.get("url"):
                raise ValueError("No playable stream in extracted metadata")
        with stage("access_unknown"):
            check_access(ydl, canonical, info)
    if bilibili:
        expected = parts.path.rstrip("/").split("/")[-1]
        ids = (expected, expected + "_p1") if part == 1 else (f"{expected}_p{part}",)
        if info.get("id") not in ids:
            raise VideoFailure("media_identity", "Resolved video ID/part differs from candidate")
    duration = info.get("duration")
    if not duration:
        raise VideoFailure("metadata", "Unknown remote duration")
    # Only harmless standard headers are needed for these anonymous probes.
    headers = {k: v for k, v in (info.get("http_headers") or {}).items()
               if str(k).lower() in {"user-agent", "referer", "accept", "origin", "accept-language"}
               and "\r" not in str(v) and "\n" not in str(v)}
    provenance = {"canonical_url": canonical, "video_id": info.get("id"),
                  "title": info.get("title"), "part": part, "method": "ffmpeg_remote_seek"}
    return info["url"], duration, headers, provenance


def _remote_frame(np, cv2, ffmpeg, media, headers, stamp, row):
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "info", "-rw_timeout", "8000000"]
    if headers:
        cmd += ["-headers", "".join(f"{k}: {v}\r\n" for k, v in headers.items())]
    cmd += ["-ss", str(float(stamp)), "-copyts", "-i", media, "-an", "-frames:v", "1",
            "-vf", "showinfo", "-f", "image2pipe", "-vcodec", "png", "pipe:1"]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=12,
                              creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except subprocess.TimeoutExpired:
        row["error"] = "remote_frame_timeout"
        return False, None
    with stage("ffmpeg"):
        diagnostics = proc.stderr.decode("utf-8", errors="replace")
        times = re.findall(r"pts_time:([0-9.]+)", diagnostics)
        row["time_s"] = float(times[0]) if times else None
        row["timestamp_verified"] = bool(times)
        frame = cv2.imdecode(np.frombuffer(proc.stdout, dtype=np.uint8), cv2.IMREAD_COLOR) if proc.stdout else None
        ok = proc.returncode == 0 and frame is not None
        if not ok:
            row["error"] = "remote_frame_extraction_failed"
            row["diagnostic"] = safe_detail(diagnostics[-3000:], 480)
            row["ffmpeg_exit"] = proc.returncode
        return ok, frame


def probe(source, samples=12):
    with stage("components"):
        import cv2
        import numpy as np
        import onnxruntime as ort
        from .media_runtime import setup_parser, ffmpeg
        selected = setup_parser()
        from localize import detect
        from recognize_tiles import predict
        with selected.model.open("rb") as stream:
            model_sha256 = hashlib.file_digest(stream, "sha256").hexdigest()

    started = time.monotonic()
    remote = source.startswith(("https://", "http://"))
    cap = None
    evidence = paths.data_root() / "video-probes" / uuid.uuid4().hex
    provenance = {"model_sha256": model_sha256, "model_source": selected.model_source,
                  "parser": "stage1-adapter" if selected.refine_crop else "stage1-external",
                  "remote": remote, "cache_used": False, "probe_id": evidence.name}
    try:
        if remote:
            media, duration, headers, resolved = _remote(source)
            provenance.update(resolved)  # Only the canonical page URL, never the CDN URL.
            with stage("ffmpeg"):
                exe = ffmpeg()
        else:
            with stage("local_media"):
                cap = cv2.VideoCapture(source)
                if not cap.isOpened():
                    raise ValueError("Cannot open video")
                fps, count = cap.get(cv2.CAP_PROP_FPS), cap.get(cv2.CAP_PROP_FRAME_COUNT)
                if fps <= 0 or count <= 0:
                    raise ValueError("Unknown duration or invalid FPS/frame count")
                duration = count / fps
                provenance.update(local_path=str(Path(source).resolve()), method="local_seek")
        evidence.mkdir(parents=True)
        with stage("recognition"):
            options = ort.SessionOptions()
            options.intra_op_num_threads = 1
            options.inter_op_num_threads = 1
            session = ort.InferenceSession(str(selected.model), sess_options=options, providers=["CPUExecutionProvider"])
        records = []
        for stamp in np.linspace(duration * .04, duration * .96, samples):
            row = {"requested_s": round(float(stamp), 3)}
            records.append(row)
            if time.monotonic() - started > 80:
                row.update(decoded=False, error="probe_time_budget_exhausted")
                continue
            if remote:
                with stage("ffmpeg"):
                    ok, frame = _remote_frame(np, cv2, exe, media, headers, stamp, row)
            else:
                with stage("local_media"):
                    cap.set(cv2.CAP_PROP_POS_MSEC, float(stamp) * 1000)
                    ok, frame = cap.read()
                    row["time_s"] = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
            if ok and remote and (row.get("time_s") is None or abs(row["time_s"] - stamp) > max(1, duration * .01)):
                ok = False
                row["error"] = "unverified_or_mismatched_sample_timestamp"
            row["decoded"] = bool(ok)
            if not ok:
                continue
            with stage("recognition"):
                image = evidence / f"{len(records):03d}.jpg"
                encoded, pixels = cv2.imencode(".jpg", frame)
                if not encoded:
                    row["error"] = "sample_image_encoding_failed"
                    continue
                payload = pixels.tobytes()
                image.write_bytes(payload)
                row.update(evidence_file=str(image), image_sha256=hashlib.sha256(payload).hexdigest())
                box, score = detect(frame)
                row.update(grid_score=score, box=box)
                if box is None:
                    continue
                x, y, side = box
                pred = predict(session, frame[y:y+side, x:x+side])
                matrix, conf = np.array(pred["matrix"]), np.array(pred["confidence"])
                occupied = matrix != "1"
                plausible = bool((matrix == "K").sum() == 1 and (matrix == "k").sum() == 1
                                 and not np.isin(matrix[[0, 7]], ["P", "p"]).any()
                                 and occupied.sum() <= 32)
                row.update(confidence_p10=float(np.quantile(conf, .1)),
                           occupied_confidence=float(conf[occupied].mean()) if occupied.any() else 0,
                           plausible=plausible,
                           normalized_box=[x / frame.shape[1], y / frame.shape[0], side / min(frame.shape[:2])])
        decoded = [r for r in records if r["decoded"]]
        found = [r for r in decoded if r.get("box")]
        good = [r for r in found if r["plausible"] and r["confidence_p10"] >= .75 and r["occupied_confidence"] >= .85]
        decision, reasons = "uncertain", []
        if len(decoded) < samples * .8:
            reasons.append("insufficient_decoded_frames")
        elif len(good) >= max(3, samples // 2):
            decision = "compatible"
        elif not found:
            decision = "incompatible"
            reasons.append("no_board_in_sampled_frames")
        elif len(found) >= samples * .6 and not good:
            decision = "incompatible"
            reasons.append("persistently_low_recognition_quality")
        else:
            reasons.append("insufficient_consistent_evidence")
        stability = float(np.median(np.std([r["normalized_box"] for r in found], axis=0))) if found else None
        metrics = {"decoded_frames": len(decoded), "board_frames": len(found), "good_frames": len(good),
                   "detection_rate": len(found) / max(1, len(decoded)), "box_dispersion": stability}
        result = {"provenance": provenance, "status": "completed", "decision": decision,
                  "scope": "sampled_frames_only", "board_style": "unknown", "board_verified": False,
                  "reasons": reasons, "metrics": metrics, "samples": records,
                  "threshold_profile": "experimental-v1-unvalidated",
                  "cost": {"downloaded_bytes": None, "network_budget": "time_limited_not_byte_metered"},
                  "elapsed_s": round(time.monotonic() - started, 2)}
        (evidence / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return result
    finally:
        if cap is not None:
            cap.release()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("source")
    p.add_argument("--samples", type=int, default=12)
    a = p.parse_args()
    if not 4 <= a.samples <= 24:
        p.error("samples must be 4..24")
    try:
        with stage("worker_failed"):
            result = probe(a.source, a.samples)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except VideoFailure as exc:
        print(json.dumps({"status": "failed", "decision": "uncertain", "error": str(exc),
                          "failure": exc.detail_record()}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())

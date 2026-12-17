import asyncio
import io
import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from src import media_runtime, model_manager, paths, probe_chess_video
from src.video_diagnostics import VideoFailure, safe_detail
from src.video_probe_worker import rejection, run_probe


@pytest.fixture(autouse=True)
def clean_parser_options(monkeypatch):
    for key in ("CHESS_COACH_PARSER_ROOT", "CHESS_COACH_VIDEO_MODEL", "FENSHOT_MODEL",
                "CHESS_COACH_DESKTOP", "CHESS_COACH_EDITION"):
        monkeypatch.delenv(key, raising=False)


def test_shared_default_and_external_model_precedence(tmp_path, monkeypatch):
    stock = tmp_path / "managed.onnx"
    stock.write_bytes(b"fixture")
    monkeypatch.setattr(model_manager, "local_model_path", lambda: stock)
    bundled = media_runtime.parser_environment()
    assert bundled.root == paths.resource_path("vendor", "video-parser").resolve()
    assert bundled.model == stock and bundled.refine_crop

    ext = tmp_path / "中文 stage1"
    entry = ext / "chess_video_parser" / "__main__.py"
    entry.parent.mkdir(parents=True)
    entry.write_text("", encoding="utf-8")
    v3 = ext / "models" / "fenshot-v3" / "finetuned.onnx"
    v3.parent.mkdir(parents=True)
    v3.write_bytes(b"fixture")
    monkeypatch.setenv("CHESS_COACH_PARSER_ROOT", str(ext))
    external = media_runtime.parser_environment()
    assert external.root == ext and external.model == v3 and not external.refine_crop

    monkeypatch.setenv("CHESS_COACH_VIDEO_MODEL", str(stock))
    monkeypatch.setenv("FENSHOT_MODEL", str(v3))
    assert media_runtime.parser_environment().model == stock
    monkeypatch.setenv("CHESS_COACH_VIDEO_MODEL", "missing/relative.onnx")
    with pytest.raises(media_runtime.MissingComponent, match="绝对路径"):
        media_runtime.parser_environment()


def test_bad_external_root_does_not_silently_fall_back(tmp_path, monkeypatch):
    monkeypatch.setenv("CHESS_COACH_PARSER_ROOT", str(tmp_path))
    with pytest.raises(media_runtime.MissingComponent, match="CHESS_COACH_PARSER_ROOT"):
        media_runtime.parser_environment()


def test_restricted_video_stops_before_extractor():
    class PublicAPI:
        def __init__(self, options):
            assert "cookiefile" not in options

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def urlopen(self, url):
            return io.BytesIO(b'{"code":0,"data":{"is_upower_exclusive":true,"rights":{"pay":0}}}')

        def extract_info(self, *args, **kwargs):
            pytest.fail("Restricted videos may not proceed to playback extraction")

    with patch("yt_dlp.YoutubeDL", PublicAPI), pytest.raises(VideoFailure) as blocked:
        probe_chess_video._remote("https://www.bilibili.com/video/BVUnitProbe?p=1")
    assert blocked.value.code == "access_restricted"
    assert "is_upower_exclusive" in blocked.value.detail


def test_no_signed_url_or_secret_in_probe_diagnostics(caplog):
    class FakeProcess:
        returncode = 1

        async def communicate(self):
            data = {"status": "failed", "failure": {"code": "access_restricted",
                    "diagnostic": "HTTP 403 at https://edge.bilivideo.com/live?wsSecret=NOT_SHAREABLE"}}
            return json.dumps(data).encode(), b"Cookie: INTERNAL_TEST_SECRET\r\nwrapped-value"

    async def spawn(*args, **kwargs):
        return FakeProcess()

    with patch("asyncio.create_subprocess_exec", spawn), pytest.raises(VideoFailure) as failed:
        asyncio.run(run_probe("https://www.bilibili.com/video/BVUnitProbe?p=1"))
    assert failed.value.code == "access_restricted"
    assert "未开始下载" in str(failed.value)
    assert "HTTP 403" in caplog.text and "access_restricted" in caplog.text
    for sensitive in ("edge.bilivideo.com", "wsSecret", "NOT_SHAREABLE", "INTERNAL_TEST_SECRET", "wrapped-value"):
        assert sensitive not in caplog.text
        assert sensitive not in json.dumps(failed.value.public_record())
    assert "unsafe.jwt" not in safe_detail("Authorization: Bearer unsafe.jwt")


def test_malformed_worker_keeps_failure_code_and_redacts_stderr(caplog):
    class FakeProcess:
        returncode = 2

        async def communicate(self):
            return b"not JSON", b"could not open https://example.invalid/signed?token=hidden"

    async def spawn(*args, **kwargs):
        return FakeProcess()

    with patch("asyncio.create_subprocess_exec", spawn), pytest.raises(VideoFailure) as failed:
        asyncio.run(run_probe("some-local-file.mp4"))
    assert failed.value.code == "worker_failed"
    assert "could not open" in caplog.text and "token=hidden" not in caplog.text


def test_inconclusive_probe_has_stage_specific_message():
    failed = rejection({"decision":"uncertain","reasons":["insufficient_decoded_frames"],
                        "metrics":{"decoded_frames":0},
                        "samples":[{"error":"remote_frame_timeout","requested_s":1}]})
    assert failed.code == "decode"
    assert "有效视频帧不足" in str(failed)
    assert "remote_frame_timeout" in failed.detail


def test_parser_atomic_replace_retries_windows_share_violation(tmp_path):
    import runpy
    from unittest.mock import patch

    ns=runpy.run_path(str(paths.resource_path("vendor","video-parser","chess_video_parser","files.py")))
    old = tmp_path / "manifest.json"
    temp = tmp_path / ".complete"
    old.write_text("old",encoding="utf8")
    temp.write_text("new",encoding="utf8")
    replace = os.replace
    attempts=[]
    def sharing_once(source,target):
        attempts.append(1)
        if len(attempts)==1:
            sharing=PermissionError("fixture: file open in a concurrent reader")
            sharing.winerror=32
            raise sharing
        replace(source,target)
    with patch.object(os,"replace",sharing_once):
        ns["replace_file"](temp,old)
    assert len(attempts)==2 and old.read_text(encoding="utf8")=="new" and not temp.exists()

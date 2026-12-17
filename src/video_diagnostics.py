"""Public reason codes and secret-safe local diagnostics for video workers."""
from __future__ import annotations

from contextlib import contextmanager
import logging
import re

log = logging.getLogger("chess_coach.video")
_URL = re.compile(r"""(?i)(?:[a-z][a-z0-9+.-]*://|https?%3a(?:%2f){2}|www\.|//)[^\s<>"']+""")
# If a tool echoed a header or any recognizable authentication material, omit
# that whole detail. Credentials can include arbitrary continuation lines.
_SECRET = re.compile(
    r"(?i)\b(?:auth(?:orization|[_-]?key)?|cookie(?:file)?|proxy-authorization|token|[a-z0-9_-]+[_-]token|"
    r"api[_ -]?key|bearer|private[_ -]?key|password|secret|sessdata|bili_jct|buvid3|"
    r"dedeuserid|w_rid|wssecret|wstime|x-amz-[a-z-]+|sign(?:ature)?)\b"
)
_MESSAGES = {
    "components": "兼容性检测无法启动：视频识谱依赖、解析器或模型不可用。",
    "access_restricted": "该 B 站分集是充电专属、付费、试看或需要登录，已跳过，未开始下载。",
    "access_unknown": "无法确认该 B 站分集是否公开或取得完整时长，未开始下载。",
    "source_link": "视频链接或分集无效，请使用完整的 HTTPS 视频地址。",
    "metadata": "未能取得视频分集或播放信息，请核对链接、网络或平台可用性。",
    "media_identity": "平台返回的不是请求的分集，已停止，未开始下载。",
    "ffmpeg": "视频抽帧所需的 FFmpeg 不可用。",
    "local_media": "无法读取本地视频或确认其时长。",
    "decode": "抽取的有效视频帧不足，未开始完整下载或识谱。",
    "recognition": "棋盘检测或棋子识别失败，请检查模型和视频格式。",
    "no_board": "抽样画面中没有识别到棋盘，未开始下载和识谱。",
    "low_quality": "抽样画面的棋盘识别置信度不足，未开始下载和识谱。",
    "uncertain": "抽样结果不足以确认视频可识谱，未开始下载。",
    "worker_failed": "视频兼容性检测未返回有效结果，请查看本地诊断。",
    "worker_timeout": "视频兼容性检测超时，未开始下载。",
    "parse_failed": "视频识谱没有成功生成棋谱，请查看本地诊断。",
}


def safe_detail(value: str, limit: int = 2400) -> str:
    """Drop URLs, all credential/header dumps, control characters and long tails."""
    value = _URL.sub("[网址已隐藏]", str(value))
    if _SECRET.search(value):
        return "[已省略含有认证信息的诊断]"
    value = "; ".join(line.strip() for line in value.splitlines() if line.strip())
    return re.sub(r"[\x00-\x1f\x7f]", "", value)[:limit]


class VideoFailure(ValueError):
    def __init__(self, code: str, detail: str = ""):
        self.code = code if code in _MESSAGES else "worker_failed"
        self.detail = safe_detail(detail)
        super().__init__(_MESSAGES[self.code])

    def detail_record(self) -> dict:
        return {"code": self.code, "message": str(self), "diagnostic": self.detail}

    def public_record(self) -> dict:
        return {"code": self.code, "message": str(self),
                "retryable": self.code not in ("access_restricted", "no_board", "low_quality")}


@contextmanager
def stage(code: str):
    try:
        yield
    except VideoFailure:
        raise
    except Exception as exc:
        raw = str(exc)
        # Keep legacy video_access errors typed without relying on localized text.
        for known in ("access_restricted", "access_unknown"):
            if raw.startswith(known + ":"):
                code = known
                break
        raise VideoFailure(code, f"{type(exc).__name__}: {raw}") from None


def report(failure: VideoFailure, *, worker: str, exit_code: int | None = None,
           stderr: str = "", reference: str = "") -> None:
    log.warning("%s ref=%s code=%s exit=%s detail=%s stderr=%s",
                worker, safe_detail(reference, 64), failure.code, exit_code,
                failure.detail, safe_detail(stderr[:6000], 1200))

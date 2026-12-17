"""Original Stage1 video-only CLI download, limited to public BV parts."""
from urllib.parse import urlsplit
import os
import tempfile

import requests
from .artifacts import write


def download(bvid, directory, *, part=1):
    with requests.Session() as session:
        session.trust_env = False
        session.headers.update({"User-Agent": "Mozilla/5.0", "Referer": "https://www.bilibili.com/"})

        def request(method, url, **kwargs):
            try:
                resp = method(url, **kwargs)
                resp.raise_for_status()
                return resp
            except requests.RequestException as exc:
                status = getattr(exc.response, "status_code", None)
                raise RuntimeError(f"Bilibili request failed ({status or type(exc).__name__})") from None

        def api(path, params):
            with request(session.get, "https://api.bilibili.com/" + path, params=params, timeout=40) as response:
                payload = response.json()
            if payload.get("code") != 0:
                raise RuntimeError(f"Bilibili API rejected {path}")
            return payload["data"]

        view = api("x/web-interface/view", {"bvid": bvid})
        rights = view.get("rights") or {}
        if view.get("is_upower_exclusive") or any(
            rights.get(k) for k in ("pay", "ugc_pay", "ugc_pay_preview", "arc_pay")
        ):
            raise ValueError("access_restricted: 充电专属、付费或试看视频，已跳过")
        page = next((p for p in view.get("pages", []) if p.get("page") == part), None)
        if not page or not page.get("cid") or not page.get("duration", 0):
            raise ValueError("access_unknown: 无法确认分集和完整时长")
        # Recheck public access before returning cached video. Keep p=1's
        # legacy name and isolate other parts (the old CLI silently used p=1).
        dest = directory / (bvid + ("" if part == 1 else f"_p{part}") + ".mp4")
        if dest.is_file():
            return dest
        play = api("x/player/playurl", {"bvid": bvid, "cid": page["cid"], "qn": 64, "fnval": 16})
        if play.get("is_preview") or abs(play.get("timelength", 0) / 1000 - page["duration"]) > max(3, page["duration"] * .02):
            raise ValueError("incomplete_media: 播放信息未确认完整分集，停止下载")
        streams = play.get("dash", {}).get("video", [])
        url = (max(streams, key=lambda x: (x["height"], x["bandwidth"]))["baseUrl"]
               if streams else play["durl"][0]["url"])
        parts = urlsplit(url)
        if parts.scheme != "https" or not (parts.hostname or "").endswith((".bilivideo.com", ".bilivideo.cn", ".bilibili.com")):
            raise ValueError("媒体服务地址不受支持")
        directory.mkdir(parents=True, exist_ok=True)
        # Never persist signed stream URLs or HTTP headers in parser artifacts.
        with tempfile.TemporaryDirectory(dir=directory, prefix=".download-") as staging:
            temp = directory / staging / dest.name
            with request(session.get, url, stream=True, timeout=90) as response, temp.open("wb") as f:
                try:
                    for chunk in response.iter_content(1048576):
                        f.write(chunk)
                except requests.RequestException as exc:
                    raise RuntimeError(f"Media stream interrupted ({type(exc).__name__})") from None
            os.replace(temp, dest)
        write(directory / ("source.json" if part == 1 else f"source_p{part}.json"),
              {"view": {"bvid": bvid, "title": view.get("title"), "cid": page["cid"],
                        "part": part, "duration": page["duration"]}, "quality": play.get("quality")})
        return dest

"""No-network replay of the same intake/parse/tutorial path with an authored MP4."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


async def main(clip, bundled_ffmpeg, scratch, source_mode=False):
    with tempfile.TemporaryDirectory(dir=scratch,prefix="online-fixture-",ignore_cleanup_errors=True) as case:
        dest=Path(case)
        os.environ.update(CHESS_COACH_DESKTOP="1",CHESS_COACH_EDITION="full",HOME=case,USERPROFILE=case,APPDATA=case,LOCALAPPDATA=case,
            CHESS_COACH_HOME=case,CHESS_COACH_DATA_DIR=str(dest/"data"),CHESS_COACH_KNOWLEDGE_DIR=str(dest/"knowledge"),
            CHESS_COACH_DB_PATH=str(dest/"isolated.db"),CHESS_COACH_MODELS_DIR=str(dest/"models"),
            CHESS_COACH_BUNDLED_MODELS_DIR=str(ROOT/"models"),CHESS_COACH_LOG_DIR=str(dest/"logs"),CHESS_COACH_TOKEN="q"*64)
        if source_mode:
            os.environ.pop("CHESS_COACH_DESKTOP",None)
            os.environ["IMAGEIO_FFMPEG_EXE"]=str(bundled_ffmpeg/"bin"/"ffmpeg.exe")
        from src import video_intake, video_access
        import yt_dlp
        from src import parser_tool, media_runtime, model_manager, tutorial_page, app, tutorial_routes, db, learning_system, learning_tasks, coach_agent, material_tools
        fixed_url="https://www.bilibili.com/video/BVQA0001?p=1"
        stages=[]
        class Response:
            def __enter__(self):return self
            def __exit__(self,*e):return False
            def read(self):return clip.with_name("lecture.srt").read_bytes()
        class PublicFixture:
            def __init__(self,opts):
                self.opts=opts
            def __enter__(self):return self
            def __exit__(self,*e):return False
            def extract_info(self,url,download=False):
                assert url==fixed_url
                return {"title":"Authorized offline fixture on a mocked public BV source","duration":14.4,
                    "extractor_key":"Bilibili","id":"BVQA0001","subtitles":{"en":[{"ext":"srt","url":"https://fixture.invalid/sub.srt"}]}}
            def process_info(self,info):
                assert Path(self.opts["ffmpeg_location"]).is_file()
                output=Path(self.opts["outtmpl"].split(".%(",1)[0]+".mp4")
                assert output.is_relative_to(dest)
                shutil.copyfile(clip,output)
            def urlopen(self,url):
                assert url=="https://fixture.invalid/sub.srt"
                return Response()
        def prevent_network(event,args):
            if event in ("socket.connect","socket.getaddrinfo"):
                raise OSError("Network is prohibited in this QA replay")
        sys.addaudithook(prevent_network)
        media_runtime.ffmpeg_root = lambda: bundled_ffmpeg
        assert Path(media_runtime.ffmpeg()).parent.parent == bundled_ffmpeg
        model_manager.ensure_seeded()
        from src.video_probe_worker import run_probe
        async def replay_probe(url, *, require_compatible=False, reference=""):
            assert url==fixed_url and require_compatible
            result=await run_probe(str(clip))
            assert result["decision"]=="compatible", result["metrics"]
            stages.append("actual_local_probe_in_place_of_remote_transport")
            return result["decision"]

        async def replay_acquire(url, progress):
            def on_event(**ev):
                stage=ev.pop("type")
                stages.append(stage)
                progress(stage, **ev)
            # Retain the application's intake, integrity checks, subtitle parsing,
            # media_ready event and parallel Stage1 branch; only transport is mocked.
            return video_intake.acquire(url, on_event)

        lid=db.local_learner_id()
        session=coach_agent.new_conversation()["id"]
        resource=learning_system.resource(lid,"video","QA replay",fixed_url,source="qa")
        with patch.object(yt_dlp,"YoutubeDL",PublicFixture), patch.object(video_access,"check_access",
                    lambda client,url,info=None:{"expected_duration_s":14.4,"status":"public_fixture"}), \
             patch.object(learning_tasks,"probe_video",replay_probe), patch.object(material_tools,"acquire_video",replay_acquire):
            queued=await learning_tasks.start(lid,session,resource["id"],keep_video=True)
            async with asyncio.timeout(90):
                while (job:=learning_tasks.job(lid,queued["id"]))["status"] in ("queued","running"):
                    await asyncio.sleep(.1)
        assert job["status"]=="completed", job["progress"]
        tutorial=job["result"]["tutorial"]
        aid=tutorial["artifact_id"]
        archive=video_intake.CACHE/aid
        transcript=json.loads((archive/"transcript.json").read_text(encoding="utf8"))
        media=json.loads((archive/"media.json").read_text(encoding="utf8"))
        graph=json.loads((dest/"data/video-parses"/media["sha256"]/"result/graph.json").read_text(encoding="utf8"))
        assert graph["summary"]["nodes"]==6 and "media_ready" in stages and transcript["source"]=="original"
        assert tutorial["url"].endswith(aid) and tutorial_routes.media_path(aid).is_file()
        print("NO NETWORK: real source learning job -> mocked public Bilibili transport -> platform subtitle -> actual Stage1 worker -> retained tutorial")
        print(json.dumps({"nodes":graph["summary"]["nodes"],"transcript_source":transcript["source"],
                          "cues":len(transcript["segments"]),"stages":stages},ensure_ascii=False))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("clip",type=Path)
    p.add_argument("ffmpeg_root",type=Path)
    p.add_argument("scratch",type=Path)
    p.add_argument("--source",action="store_true")
    args=p.parse_args()
    asyncio.run(main(args.clip.resolve(),args.ffmpeg_root.resolve(),args.scratch.resolve(),args.source))

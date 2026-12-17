"""Offline smoke through the source entry points and the real media/parser workers."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def configure(case, output):
    for k in list(os.environ):
        if re.match(r"^(CHESS_COACH_|OPENAI_|ANTHROPIC_|DEEPSEEK_|CODEBUDDY_|HF_TOKEN)",k):
            del os.environ[k]
    os.environ.update(HOME=str(case), USERPROFILE=str(case), APPDATA=str(case), LOCALAPPDATA=str(case),
        PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1",
        CHESS_COACH_HOME=str(case), CHESS_COACH_DATA_DIR=str(case/"data"),
        CHESS_COACH_KNOWLEDGE_DIR=str(case/"knowledge"), CHESS_COACH_DB_PATH=str(case/"case.db"),
        CHESS_COACH_MODELS_DIR=str(case/"models"), CHESS_COACH_BUNDLED_MODELS_DIR=str(ROOT/"models"),
        CHESS_COACH_LOG_DIR=str(output))
    # Never load the developer's original knowledge archive during this fixture.
    target = case/"empty-cc0.zip"
    import zipfile
    with zipfile.ZipFile(target, "w") as archive:
        for code in "abcde":
            archive.writestr(f"raw/openings/{code}.tsv","eco\tname\tpgn\n")
    os.environ["CHESS_COACH_KB_ARCHIVE"]=str(target)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def verified_moves(pgn):
    import chess.pgn
    with pgn.open(encoding="utf-8") as f:
        game = chess.pgn.read_game(f)
    board = game.board()
    san = []
    for move in game.mainline_moves():
        san.append(board.san(move))
        board.push(move)
    assert san == ["e4","e5","Nf3","Nc6","Bc4"],san
    return san


async def check_local(clip, subtitle):
    from src.video_probe_worker import run_probe
    from src import parser_tool, desktop_media
    signature=sha(clip)
    evidence=await run_probe(str(clip))
    assert evidence["status"]=="completed" and evidence["decision"]=="compatible",evidence["metrics"]
    out=Path(os.environ["CHESS_COACH_DATA_DIR"])/"video-parses"/signature
    parser,graph=await parser_tool.run_parser(clip,out)
    assert graph["summary"]["nodes"]==6 and graph["summary"]["trees"]==1
    manifest=json.loads((out/"manifest.json").read_text(encoding="utf-8"))
    assert evidence["provenance"]["model_sha256"]==manifest["model"]["sha256"]
    assert Path(manifest["model"]["path"]).is_file()
    assert (out/"result/graph.json").is_file() and (out/"result/review.html").is_file()
    for name,digest in manifest["code_sha256"].items():
        assert sha(ROOT/"vendor/video-parser"/name)==digest
    tutorial=desktop_media.build_local_tutorial(clip,subtitle,signature,desktop_media.describe(clip))
    assert sha(clip)==signature
    return evidence["metrics"], parser["status"], verified_moves(out/"result/all.pgn"), tutorial["tutorial_url"]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("clip",type=Path)
    p.add_argument("subtitle",type=Path)
    p.add_argument("--scratch",type=Path,required=True)
    args=p.parse_args()
    output=args.scratch.resolve()
    output.mkdir(parents=True,exist_ok=True)
    case=Path(tempfile.mkdtemp(prefix="source-",dir=output))
    configure(case,output)
    # No remote or model call should occur; child workers only receive local paths.
    def no_network(event, args):
        dest = args[1] if event == "socket.connect" else args[0] if event == "socket.getaddrinfo" else None
        host = dest[0] if isinstance(dest, tuple) else dest
        # asyncio on Windows creates an internal loopback socketpair.
        if dest is not None and host not in ("127.0.0.1", "::1", "localhost"):
            raise OSError("Non-loopback traffic is forbidden in this offline replay")
    sys.addaudithook(no_network)
    clip,subs=args.clip.resolve(),args.subtitle.resolve()
    assert any(ord(c)>127 for c in str(clip.parent)), "Use a non-ASCII fixture path"
    metrics,status,moves,tutorial=asyncio.run(check_local(clip,subs))
    from fastapi.testclient import TestClient
    from src.app import app
    with TestClient(app) as client:
        page=client.get(tutorial)
        assert page.status_code==200 and '<!doctype html>' in page.text[:150].lower(), (page.status_code,page.text[:180])
        media=client.get(tutorial+"/media",headers={"Range":"bytes=0-1023"})
        assert media.status_code==206 and len(media.content)==1024
    print(json.dumps({"mode":"source","probe":metrics,"parser":status,"moves":moves,
                      "source_path_unicode":True,"tutorial_html":page.status_code,
                      "media_range":media.status_code},ensure_ascii=False))


if __name__=="__main__":
    main()

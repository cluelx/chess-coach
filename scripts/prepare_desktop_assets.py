"""Prepare licensed release assets from pinned origins; no credentials."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path
import tempfile
import urllib.parse
import urllib.request
import zipfile

ROOT=Path(__file__).resolve().parents[1]
ALLOW={"huggingface.co","cas-bridge.xethub.hf.co","cdn-lfs.huggingface.co","cdn-lfs-us-1.huggingface.co",
       "cdn-lfs.hf.co","cdn-lfs-us-1.hf.co","us.aws.cdn.hf.co","eu.aws.cdn.hf.co",
       "raw.githubusercontent.com", "github.com", "codeload.github.com", "release-assets.githubusercontent.com",
       "objects.githubusercontent.com"}


def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


class PinnedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urllib.parse.urlsplit(newurl)
        if u.scheme!="https" or u.hostname not in ALLOW or u.username or u.password or u.port not in (None,443):
            raise ValueError("Unexpected redirect host")
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def prepare(p,info):
    size=info["size"]
    if p.is_file() and p.stat().st_size==size and digest(p)==info["sha256"]:
        return
    url=info["url"]
    u=urllib.parse.urlsplit(url)
    if u.scheme!="https" or u.hostname not in ALLOW:
        raise ValueError("Non-pinned asset URL")
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".asset-",dir=p.parent) as td:
        tmp=Path(td)/"asset"
        with urllib.request.build_opener(PinnedRedirect()).open(url,timeout=45) as r,tmp.open("xb") as f:
            length=0
            while b:=r.read(1024*1024):
                length+=len(b)
                if length>size:raise ValueError("Asset exceeds locked size")
                f.write(b)
        if length!=size or digest(tmp)!=info["sha256"]:
            raise ValueError("Asset not equal to locked size and SHA256: "+p.name)
        os.replace(tmp,p)


def prepare_media(cache, target, model):
    spec = model["ffmpeg"]
    for name, info in spec["archives"].items():
        prepare(cache / name, info)
    archive = spec["binary_archive"]
    with zipfile.ZipFile(cache / archive) as binary:
        for name, info in spec["files"].items():
            member = binary.getinfo(f"{Path(archive).stem}/{name}")
            if member.file_size != info["size"]:
                raise ValueError(f"Unexpected FFmpeg file size: {name}")
            destination = target / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            with binary.open(member) as source, destination.open("wb") as output:
                shutil.copyfileobj(source, output)
            if digest(destination) != info["sha256"]:
                raise ValueError(f"Unexpected FFmpeg file SHA256: {name}")
    for name in spec["archives"]:
        if name != archive:
            shutil.copyfile(cache / name, target / name)
    for name, info in model["asr"]["files"].items():
        prepare(cache / "asr-tiny" / name, info)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache-root", type=Path, required=True)
    parser.add_argument("--ffmpeg-output", type=Path, required=True)
    parser.add_argument("--knowledge-output", type=Path, required=True)
    args = parser.parse_args()
    locks = ROOT / "desktop/locks"
    cache = args.cache_root
    model = json.loads((locks / "media-assets.json").read_text(encoding="utf-8"))
    prepare_media(cache, args.ffmpeg_output, model)
    openings=json.loads((locks/"openings.json").read_text(encoding="utf-8"))
    for name,info in openings["files"].items():
        prepare(cache/"opening-tables"/name,info)
    out = args.knowledge_output / "chess_kb_collection.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent,prefix=".openings-") as td:
        tmp=Path(td)/out.name
        with zipfile.ZipFile(tmp,"x",compression=zipfile.ZIP_DEFLATED) as z:
            for name in sorted(openings["files"]):
                p=cache/"opening-tables"/name
                info=zipfile.ZipInfo(name,(2026,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED
                z.writestr(info,p.read_bytes())
            info=zipfile.ZipInfo("PROVENANCE.json",(2026,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,json.dumps({"license":"CC0-1.0","project":openings["project"],"commit":openings["commit"],
                                         "tsv_rows":3865,"contents":"Opening reference lines only"},indent=2))
        os.replace(tmp,out)
    print("Available and hash verified public assets:","CC0 openings, Whisper and LGPL FFmpeg")


if __name__ == "__main__":
    main()

"""Fail closed before importing src. No path fallback to a development database."""
from __future__ import annotations
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import tempfile

APP = Path(__file__).resolve().parents[1]
DATA = APP.with_name("cc-integration-qa")
HOME = None
DB = None
PROFILE = None

def private(root: Path, path: Path) -> Path:
    root, path = Path(root), Path(path)
    if not root.is_absolute() or not path.is_absolute() or not path.is_relative_to(root):
        raise PermissionError("实验路径越界")
    if ".." in path.parts or any(":" in p or p.endswith((" ", ".")) for p in path.parts[1:]):
        raise PermissionError("实验路径无效")
    if path.resolve() != path or root.resolve() != root:
        raise PermissionError("实验路径禁止链接或目录联接")
    if path.exists():
        s = path.lstat()
        if getattr(s,"st_file_attributes",0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or (not path.is_dir() and s.st_nlink != 1):
            raise PermissionError("实验文件禁止硬链接或重解析点")
    return path


def local(*parts: str) -> Path:
    if HOME is None:
        raise RuntimeError("请通过 run.py 选择隔离学员")
    return private(HOME,HOME.joinpath(*parts))


def expected(profile: str, port: int):
    if not re.fullmatch("[a-z][a-z0-9-]{0,24}",profile) or not 1024<=port<=65535 or port==8765:
        raise ValueError("实验学员或端口无效")
    root = private(DATA, DATA/profile)
    dirs = {"HOME":"","DATA_DIR":"data","DB_PATH":"data/chess_coach.db","LOG_DIR":"logs",
            "KNOWLEDGE_DIR":"knowledge","TUTORIAL_INDEX":"knowledge/tutorial-index-v1.sqlite3",
            "MODELS_DIR":"models","ENGINE_DIR":"data/engine"}
    vals={"CHESS_COACH_"+k:str(private(root,root/v)) for k,v in dirs.items()}
    vals.update(CHESS_COACH_PORT=str(port), COACH_TEST_PROFILE=profile, PYTHONDONTWRITEBYTECODE="1",
                PYTHONUTF8="1", TMP=str(root/"tmp"), TEMP=str(root/"tmp"), TMPDIR=str(root/"tmp"),
                XDG_CACHE_HOME=str(root/"cache"), HF_HOME=str(root/"cache"/"hf"), HF_HUB_OFFLINE="1",
                MPLCONFIGDIR=str(root/"cache"/"mpl"), NUMBA_CACHE_DIR=str(root/"cache"/"numba"),
                CODEBUDDY_CODE_DEBUG_LOGS_DIR=str(root/"logs"/"sdk"),
                CODEBUDDY_DISABLE_AUTO_MEMORY="1", DISABLE_AUTOUPDATER="1")
    return vals


def configure(profile,port):
    if HOME is not None:
        raise RuntimeError("实验学员已锁定，请另起进程")
    vals=expected(profile,port)
    for k,v in os.environ.copy().items():
        if k.startswith("CHESS_COACH_") and k in vals and v!=vals[k]:
            raise PermissionError("检测到冲突的外部路径或端口 "+k)
        if k.startswith(("CHESS_COACH_","CODEBUDDY_", "ANTHROPIC_", "OPENAI_", "DEEPSEEK_", "OTEL_",
                         "FENSHOT_","CHESS_ENGINE","HF_","YTDLP_")) or k in {"IMAGEIO_FFMPEG_EXE","NODE_OPTIONS","NODE_PATH","PYTHONPATH"}:
            os.environ.pop(k,None)
    # Read-only local ASR weights. Never write to the shared HuggingFace cache.
    for model in ("small","tiny"):
        folders=sorted((Path.home()/".cache"/"huggingface"/"hub"/("models--Systran--faster-whisper-"+model)/"snapshots").glob("*"))
        if folders and (folders[0]/"model.bin").is_file():
            os.environ["CHESS_COACH_WHISPER_MODEL"]=str(folders[0])
            break
    os.environ.update(vals)
    return verify()


def verify():
    global HOME, DB, PROFILE
    if not os.environ.get("COACH_TEST_PROFILE") or not os.environ.get("CHESS_COACH_PORT"):
        raise PermissionError("实验配置缺失，请通过 run.py 启动")
    name = os.environ["COACH_TEST_PROFILE"]
    vals=expected(name,int(os.environ["CHESS_COACH_PORT"]))
    for key,value in vals.items():
        if os.environ.get(key)!=value:
            raise PermissionError(f"实验变量无效 {key}")
    if any(os.environ.get(k) for k in ("CHESS_COACH_DESKTOP","CHESS_COACH_PARSER_ROOT","CHESS_COACH_VIDEO_COOKIE_FILE",
                  "CHESS_COACH_VIDEO_MODEL","FENSHOT_MODEL","CHESS_COACH_KB_ARCHIVE","CHESS_ENGINE")):
        raise PermissionError("不允许外部资源覆盖")
    root, db = DATA/name,Path(vals["CHESS_COACH_DB_PATH"])
    meta = json.loads(private(root,root/"profile.json").read_text("utf8"))
    if meta["profile"]!=name or db.stat().st_ino!=meta["file"] or db.samefile(DATA/"baseline.sqlite"):
        raise PermissionError("工作库身份不符")
    if HOME is not None and (HOME,DB)!=(root,db):
        raise PermissionError("拒绝更换运行中的实验环境")
    for d in ("data","tmp","cache","logs","models","knowledge","exports","sdk","browser"):
        if not private(root, root/d).is_dir():
            raise PermissionError("实验目录缺失")
    # Check directory junctions and hard links before any worker starts.
    for parent, dirs, files in os.walk(root):
        for n in dirs + files:
            private(root,Path(parent)/n)
    with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)) as c:
        marker=c.execute("SELECT marker FROM lab_isolation WHERE profile=?",(name,)).fetchone()
        if not marker or marker[0]!=meta["marker"]:
            raise PermissionError("工作库标记不符")
    HOME,DB,PROFILE=root,db,name
    tempfile.tempdir=str(root/"tmp")
    sys.dont_write_bytecode=True
    return root


def check_connection(path):
    if DB is None or Path(path)!=DB or os.environ.get("CHESS_COACH_DB_PATH")!=str(DB):
        raise PermissionError("拒绝非实验数据库")
    private(HOME,DB)
    for suffix in ("-wal","-shm","-journal"):
        private(HOME,Path(str(DB)+suffix))


def protect_writes():
    """Additional guard for our trusted Python process. No model file or shell API."""
    def audit(event, args):
        if event=="open":
            if isinstance(args[0],int) or not (args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND)):
                return
            if os.fsdecode(args[0]).lower() in {os.devnull.lower(),"nul"}:
                return
            targets=(args[0],)
        elif event in {"os.mkdir","os.remove","os.rmdir","os.chmod","os.utime","os.truncate"}:
            targets=(args[0],)
        elif event=="os.rename":
            targets=args[:2]
        elif event in {"os.symlink","os.link"}:
            raise PermissionError("实验不创建链接")
        elif event=="sqlite3.connect":
            if args[0]==":memory:": return
            targets=(args[0],)
        else:
            return
        for target in targets:
            if not isinstance(target,int):
                private(HOME,Path(os.fsdecode(target)).absolute())
    sys.addaudithook(audit)

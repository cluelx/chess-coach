"""An episode attempt owns a fresh, private scratch directory until its process tree exits."""
import json, os, re, time, uuid, tempfile
from contextlib import contextmanager
from . import db, paths
from .qa_guard import private

def init():
    db.execute("""CREATE TABLE IF NOT EXISTS unified_scratch(token TEXT PRIMARY KEY,lid TEXT,ep TEXT,
               inode TEXT,status TEXT,manifest TEXT,updated REAL)""")
    for row in db.query("SELECT token FROM unified_scratch WHERE lid=? AND status!='clean'",(db.local_learner_id(),)):
        clean(row[0])

def folder(token):
    if not re.fullmatch("[a-f0-9]{32}",token):raise PermissionError("无效任务")
    root=paths.data_root()
    return private(root,root/"conversion-tmp"/token)

def create(ep):
    token=uuid.uuid4().hex
    root=folder(token)
    root.mkdir(parents=True,exist_ok=False)
    db.execute("INSERT INTO unified_scratch VALUES(?,?,?,?,?,?,?)",
        (token,db.local_learner_id(),ep,str(root.stat().st_ino),"active","[]",time.time()))
    return token

def owned(token,ep=None):
    r=db.one("SELECT * FROM unified_scratch WHERE lid=? AND token=?",(db.local_learner_id(),token))
    if not r or (ep and (ep!=r["ep"] or r["status"]!="active")):raise PermissionError("任务不属于当前学员")
    root=folder(token)
    if root.exists() and str(root.stat().st_ino)!=r["inode"]:raise PermissionError("目录已替换")
    return root

def enter(token,ep):
    root=owned(token,ep)
    (root/"tmp").mkdir()
    temp=str(root/"tmp")
    os.environ.update(CHESS_COACH_DATA_DIR=str(root),TEMP=temp,TMP=temp,TMPDIR=temp)
    tempfile.tempdir=temp
    return root

@contextmanager
def lock(token):
    """OS-backed attempt lock: no cleanup while a live worker owns the folder."""
    root=folder(token)
    if not root.is_dir():
        raise FileNotFoundError("没有临时任务目录")
    file=private(root,root/".owner.lock")
    with file.open("a+b") as handle:
        handle.seek(0,os.SEEK_END)
        if handle.tell()==0:
            handle.write(b"1")
            handle.flush()
        handle.seek(0)
        if os.name=="nt":
            import msvcrt
            msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:yield file
        finally:
            if os.name=="nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
            else:
                fcntl.flock(handle,fcntl.LOCK_UN)


def clean(token):
    lid=db.local_learner_id()
    try:
        root=owned(token)
        if root.exists():
            with lock(token) as lockfile:
                files=[];dirs=[]
                for d,ds,fs in os.walk(root,topdown=True):
                    for name in ds+fs:
                        p=private(root,root/os.path.relpath(os.path.join(d,name),root))
                        if p==lockfile:continue
                        if p.relative_to(root).parts[0] not in {"tmp","video-probes","video-intake","video-parses","tutorial-pages","logs","engine"}:
                            raise PermissionError("发现未归属文件")
                        (dirs if p.is_dir() else files).append(p)
                inventory=[(p.relative_to(root).as_posix(),p.stat().st_size,str(p.stat().st_ino)) for p in files]
                db.execute("UPDATE unified_scratch SET manifest=? WHERE token=? AND lid=? AND manifest='[]'",(json.dumps(inventory),token,lid))
                for p,(_,_,ino) in zip(files,inventory):
                    if str(private(root,p).stat().st_ino)!=ino:raise PermissionError("文件已替换")
                    p.unlink()
                for d in reversed(dirs):private(root,d).rmdir()
            private(root,lockfile).unlink()
            root.rmdir()
        status="clean"
    except OSError:
        status="blocked"
    db.execute("UPDATE unified_scratch SET status=?,updated=? WHERE token=? AND lid=?",(status,time.time(),token,lid))
    return status

"""Run our own fixed workers. A Windows Job owns all descendants including the CLI and FFmpeg."""
import asyncio
from contextlib import asynccontextmanager
import os
import subprocess
import sys
from . import unified_env

def _bind(pid):
    if os.name!="nt":
        return None
    import win32api, win32con, win32job
    import uuid
    job=win32job.CreateJobObject(None,"ChessCoach-"+uuid.uuid4().hex)
    info=win32job.QueryInformationJobObject(job,win32job.JobObjectExtendedLimitInformation)
    info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job,win32job.JobObjectExtendedLimitInformation,info)
    proc=win32api.OpenProcess(win32con.PROCESS_SET_QUOTA|win32con.PROCESS_TERMINATE,False,pid)
    try:win32job.AssignProcessToJobObject(job,proc)
    finally:proc.Close()
    return job


@asynccontextmanager
async def worker(name,*args,pipe=False):
    if name not in {"agent","media"}:
        raise ValueError("未知实验进程")
    unified_env.setup()
    flags={"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {"start_new_session":True}
    # Standard input gate prevents the worker from spawning any grandchildren before binding.
    env={k:v for k,v in os.environ.items() if k.upper() in {
        "SYSTEMROOT","WINDIR","PATH","COMSPEC","PATHEXT","HOMEDRIVE","HOMEPATH","USERPROFILE",
        "APPDATA","LOCALAPPDATA","PROGRAMDATA","PROGRAMFILES","PROGRAMFILES(X86)","COMMONPROGRAMFILES",
        "TEMP","TMP","TMPDIR","XDG_CACHE_HOME","MPLCONFIGDIR","NUMBA_CACHE_DIR","PYTHONDONTWRITEBYTECODE",
        "PYTHONUTF8","PYTHONPYCACHEPREFIX","COACH_TEST_PROFILE","DISABLE_AUTOUPDATER","NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE","CODEBUDDY_CODE_DEBUG_LOGS_DIR","CODEBUDDY_DISABLE_AUTO_MEMORY"
    } or k.startswith(("CHESS_COACH_","HF_"))}
    env.update(PYTHONIOENCODING="utf-8",OMP_NUM_THREADS="2",OPENBLAS_NUM_THREADS="1")
    executable=sys.executable
    if os.name=="nt" and sys.prefix!=sys.base_prefix:
        # A Windows venv launcher may spawn python.exe before the Job is attached.
        # Run the interpreter directly and add only the installed dependencies.
        executable=sys._base_executable
        env["PYTHONPATH"]=os.path.join(sys.prefix,"Lib","site-packages")
        env["PYTHONNOUSERSITE"]="1"
    path=unified_env.local("logs",name+"-worker.log")
    with path.open("ab") as log:
        proc=await asyncio.create_subprocess_exec(executable,"-B","-X","utf8","-m","src.unified_process",name,*args,
             stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE if pipe else log,stderr=log,
             cwd=unified_env.APP,env=env,**flags)
        job=None
        try:
            job=_bind(proc.pid)
            proc.stdin.write(b"start\n")
            await proc.stdin.drain()
            proc.stdin.close()
            yield proc
        finally:
            if not proc.stdin.is_closing():proc.stdin.close()
            if job is not None:job.Close()
            elif os.name!="nt":
                import signal
                try:os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:pass
            if proc.returncode is None:
                try:await asyncio.wait_for(proc.wait(),4)
                except asyncio.TimeoutError:
                    proc.kill()
                    await proc.wait()


def main():
    if sys.stdin.buffer.readline()!=b"start\n":raise SystemExit(2)
    unified_env.protect_writes()
    name,*args=sys.argv[1:]
    if name=="agent":
        from .unified_agent import run
        asyncio.run(run(*args))
    elif name=="media":
        from .unified_media import child
        child(*args)
if __name__=="__main__":main()

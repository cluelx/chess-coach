"""Start the main app on a marked test copy, never a developer DB."""
import sys,os,argparse,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src import qa_guard as qa

def main():
    p=argparse.ArgumentParser()
    p.add_argument("profile")
    p.add_argument("port",type=int)
    args=p.parse_args()
    root=qa.configure(args.profile,args.port)
    with qa.local("server.lock").open("a+b") as lock:
        lock.seek(0)
        if os.name=="nt":
            import msvcrt
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        qa.protect_writes()
        import uvicorn
        server=uvicorn.Server(uvicorn.Config("src.app:app",host="127.0.0.1",port=args.port,proxy_headers=False,access_log=False))
        stop=qa.local("tmp",f"stop-{os.getpid()}")
        def observe():
            while not server.should_exit:
                if stop.exists():
                    server.should_exit=True
                    return
                time.sleep(.4)
        threading.Thread(target=observe,daemon=True).start()
        server.run()

if __name__=="__main__":main()

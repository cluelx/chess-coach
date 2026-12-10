"""Explicit live DeepSeek acceptance runner; user approval is required before execution."""
import json,os,socket,sqlite3,subprocess,sys,time,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def main():
    target=ROOT/'.tmp/live-coach';target.mkdir(parents=True,exist_ok=True)
    seed=json.loads((ROOT/'.tmp/training-browser/seed.json').read_text(encoding='utf8'))
    if '--training-only' in sys.argv or '--recommendations-only' in sys.argv:seed['database']=str(max(target.glob('live-*.db'),key=lambda p:p.stat().st_mtime))
    database=target/('live-'+str(time.time_ns())+'.db')
    # Copy only the synthetic acceptance database, never the user's history.
    with sqlite3.connect(Path(seed['database']).as_uri()+'?mode=ro',uri=True) as source,sqlite3.connect(database) as dest:source.backup(dest)
    env={**os.environ,'CHESS_COACH_DB_PATH':str(database),'CHESS_COACH_LOG_DIR':str(target/'logs'),'COACH_TEST_URL':'http://127.0.0.1:8768','PYTHONIOENCODING':'utf-8'}
    with socket.socket() as probe:
        if probe.connect_ex(('127.0.0.1',8768))==0:raise RuntimeError('8768 已占用，不会停止已有服务')
    with (target/'server.log').open('w',encoding='utf8') as log:
        process=subprocess.Popen([sys.executable,'-B','-m','uvicorn','src.app:app','--host','127.0.0.1','--port','8768'],cwd=ROOT,env=env,stdout=log,stderr=log)
        try:
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for attempt in range(80):
                try:opener.open(env['COACH_TEST_URL']+'/api/health',timeout=.2).close();break
                except Exception:time.sleep(.1)
            flags=[f for f in ('--training-only','--recommendations-only') if f in sys.argv]
            result=subprocess.run(['node','scripts/check_live_coach.cjs']+flags,cwd=ROOT,env=env,timeout=400)
            raise SystemExit(result.returncode)
        finally:process.terminate();process.wait(timeout=10)


if __name__=='__main__':main()

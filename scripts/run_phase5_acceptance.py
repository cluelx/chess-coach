"""Launch and clean up an isolated synthetic service and its browser tests."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
ROOT=Path(__file__).resolve().parents[1]
out=ROOT/'.tmp'/'phase5-browser';out.mkdir(parents=True,exist_ok=True)
database=out/('acceptance-'+str(time.time_ns())+'.db')
env={**os.environ,'CHESS_COACH_DB_PATH':str(database),'CHESS_COACH_LOG_DIR':str(out/'logs'),'PYTHONIOENCODING':'utf-8','COACH_TEST_URL':'http://127.0.0.1:8773','COACH_PHASE5_PORT':'8773'}
with socket.socket() as sock:
    if sock.connect_ex(('127.0.0.1',8773))==0:raise RuntimeError('8773 is occupied; will not stop another service')
with (out/'server.log').open('w',encoding='utf8') as log:
    process=subprocess.Popen([sys.executable,'scripts/phase5_test_server.py'],cwd=ROOT,env=env,stdout=log,stderr=log,
                             creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for _ in range(100):
            if process.poll() is not None:raise RuntimeError('Synthetic server exited; see server.log')
            try:opener.open(env['COACH_TEST_URL']+'/api/health',timeout=.5).close();break
            except OSError:time.sleep(.1)
        result=subprocess.run(['node','scripts/check_phase5_browser.cjs'],cwd=ROOT,env=env,timeout=150)
        raise SystemExit(result.returncode)
    finally:process.terminate();process.wait(timeout=15)

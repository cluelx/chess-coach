"""Isolated end-to-end runner. Copies four local Lichess rows; never downloads/calls an LLM."""
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main():
    target=ROOT/'.tmp/training-browser'
    target.mkdir(parents=True,exist_ok=True)
    database=target/'test.db'
    # A fresh run gets a new database, preserving previous artifacts rather than deleting them.
    if database.exists():database=target/('test-'+str(time.time_ns())+'.db')
    os.environ['CHESS_COACH_DB_PATH']=str(database)
    os.environ['CHESS_COACH_LOG_DIR']=str(target/'logs')
    from src import db,personal
    db.init_db();personal.migrate()
    source=sqlite3.connect((ROOT/'data/chess_coach.db').as_uri()+'?mode=ro',uri=True)
    source.row_factory=sqlite3.Row
    rows=source.execute("SELECT p.* FROM puzzle p JOIN puzzle_theme t ON t.puzzle_id=p.id WHERE t.theme='mateIn1' AND p.rating BETWEEN 600 AND 1100 ORDER BY p.popularity DESC,p.id LIMIT 4").fetchall()
    if len(rows)!=4:raise RuntimeError('需要本地题库至少四道600–1100分的一步杀；没有自动下载')
    with db.db() as c:
        for row in rows:
            c.execute('INSERT INTO puzzle VALUES(?,?,?,?,?,?,?,?,?)',tuple(row))
            for theme in row['themes'].split():c.execute('INSERT INTO puzzle_theme VALUES(?,?)',(row['id'],theme))
    source.close()
    (target/'seed.json').write_text(json.dumps({'keys':['lichess:'+r['id'] for r in rows],'database':str(database)},ensure_ascii=False),encoding='utf8')
    with socket.socket() as probe:
        if probe.connect_ex(('127.0.0.1',8767))==0:raise RuntimeError('8767 已占用，请用空闲测试端口；不会停止现有服务')
    with (target/'server.log').open('w',encoding='utf8') as log:
        process=subprocess.Popen([sys.executable,'-B','-m','uvicorn','src.app:app','--host','127.0.0.1','--port','8767'],cwd=ROOT,stdout=log,stderr=log,env=os.environ.copy())
        try:
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for attempt in range(80):
                try:opener.open('http://127.0.0.1:8767/api/health',timeout=.2).close();break
                except Exception:time.sleep(.1)
            result=subprocess.run(['node','scripts/check_training_browser.cjs'],cwd=ROOT,timeout=150)
            if result.returncode:raise RuntimeError('训练浏览器验收失败，查看 .tmp/training-browser')
            if '--regression' in sys.argv:
                subprocess.run(['node','scripts/check_coach_browser.cjs'],cwd=ROOT,timeout=150,check=True)
        finally:
            process.terminate();process.wait(timeout=10)


if __name__=='__main__':main()

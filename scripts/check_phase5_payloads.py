"""Measure actual local SDK tool handlers on one isolated database snapshot; no model."""
import asyncio
import hashlib
import json
from pathlib import Path
import sqlite3
import statistics
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.stdout.reconfigure(encoding='utf-8')
from src import db,coach_agent,learning_system as store
from src.learning_adapters import initialize
OUT=ROOT/'.tmp/phase5-final';OUT.mkdir(parents=True,exist_ok=True)


async def main():
    target=OUT/'payload-snapshot.db'
    if target.exists():target=OUT/('payload-'+str(time.time_ns())+'.db')
    with sqlite3.connect(Path(db.DB_PATH).resolve().as_uri()+'?mode=ro',uri=True) as source,sqlite3.connect(target) as dest:source.backup(dest)
    db.DB_PATH=str(target);initialize();results=[]
    for name,args in [('get_user_profile',{}),('get_user_category_stats',{}),('get_user_evidence',{'limit':10}),
                      ('get_user_opening_summary',{'limit':10}),('search_user_positions',{}),('get_training_plan',{}),('recommend_puzzles',{'limit':8})]:
        timings=[];size=0;body_size=0
        for _ in range(3):
            server,_=coach_agent.register_tools({},lambda *a,**kw:None,lambda cmd:None,db.local_learner_id())
            started=time.perf_counter();response=await server['server'].tools[name].handler(args);timings.append((time.perf_counter()-started)*1000)
            if response.get('isError'):raise RuntimeError(name+': '+str(response))
            size=len(json.dumps(response,ensure_ascii=False).encode());body=response['content'][0]['text'];body_size=len(body.encode())
            parsed=json.loads(body)
            if parsed.get('status') in ('query_rejected','detail_available'):raise RuntimeError('Unexpected measurement response '+parsed['status'])
        results.append({'name':name,'layer':'real_local_sdk_tool_handler','utf8_bytes':size,'body_utf8_bytes':body_size,'warm_median_ms':statistics.median(timings)})
    report={'results':results,'scope':'Actual registered handlers on a snapshot, fresh budget per sample; no model, no prompt token or cost estimate.',
        'source_hashes':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in ('src/coach_agent.py','src/learning_system.py','src/coach_budget.py')},
        'original_articles':db.one("SELECT COUNT(*) n FROM kb_document WHERE source LIKE 'local:knowledge/%'")['n']}
    (OUT/'tool-handlers.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':asyncio.run(main())

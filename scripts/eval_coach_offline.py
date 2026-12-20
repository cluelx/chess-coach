"""Offline, read-only. Run from the repository root, no app/SDK initialization."""
import argparse
import hashlib
import json
import math
import re
import sqlite3
import statistics
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.coach_context import select_resources, tool_set, project, size
from src.learning_adapters import Terms, fts_rows


def scores(ranks):
    return dict(hit5=statistics.mean(0<r<=5 for r in ranks),
                single_target_recall10=statistics.mean(bool(r) for r in ranks),
                mrr10=statistics.mean(1/r if r else 0 for r in ranks),
                ndcg10=statistics.mean(1/math.log2(1+r) if r else 0 for r in ranks))


def retrieval(c,n):
    pool=c.execute("SELECT id,title FROM kb_document WHERE kind='qa' AND length(body)>0 AND length(title)>=25")
    sample=sorted(pool,key=lambda x:hashlib.sha256(('coach13|'+x[0]).encode()).digest())[:n]
    if not sample:return {}
    terms=Terms()
    result={}
    for length in (3,12):
        ranks={'id':[],'weighted':[]}
        for _,title in sample:
            query=' '.join(re.findall(r'\w+',title)[:length])
            exp=terms.expand_query(query)
            sql,args=fts_rows('kb_fts',query,exp)
            for name in ranks:
                order='r.relevance,f.id' if name=='weighted' else 'f.id'
                hits=[x[0] for x in c.execute('SELECT f.title FROM ('+sql+
                      ') r JOIN kb_fts f ON f.rowid=r.rid ORDER BY '+order+' LIMIT 10',args)]
                ranks[name].append(hits.index(title)+1 if title in hits else 0)
        result[length]={k:scores(v) for k,v in ranks.items()}
    return result


def replay(c):
    runs=[]
    for rid,elapsed,raw,output in c.execute("""SELECT id,updated_at-created_at,input,result
            FROM coach_job WHERE kind='coach_agent' ORDER BY created_at"""):
        r=json.loads(output or '{}')
        if not r.get('budget'):continue
        body=json.loads(raw)
        allowed=tool_set(body['message'],body.get('context') or {})
        tools=set()
        before=after=0
        for event, in c.execute("SELECT event FROM coach_run_event WHERE run_id=? ORDER BY seq",(rid,)):
            e=json.loads(event).get('event',{})
            if e.get('type')=='tool_started':tools.add(e['tool'])
            if e.get('type')=='tool_completed':
                before+=size(e['output'])
                after+=size(project(e['output']))
        resources=r.get('resources',[])
        selected=select_resources([x for x in resources if x.get('source')!='user_input'],r.get('text',''))
        runs.append(dict(run=rid[:8],seconds=round(elapsed,2),calls=r['budget']['tool_calls'],
                         stop=r['budget']['stop_reason'],usage=r.get('usage'),cards=len(resources),
                         replay_selected=len(selected),original_bytes=before,projected_bytes=after,
                         route_misses=sorted(tools-allowed) if allowed is not None else []))
    return runs


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--db',type=Path,default=Path('data/chess_coach.db'))
    parser.add_argument('--sample',type=int,default=100)
    args=parser.parse_args()
    path=args.db.resolve(strict=True)
    if Path(str(path)+'-wal').exists():parser.error('Use a static snapshot without pending WAL')
    c=sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True)
    c.execute('PRAGMA query_only=ON')
    print(json.dumps(dict(replay=replay(c),title_proxy=retrieval(c,args.sample)),indent=2))
    c.close()

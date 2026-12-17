"""Local learning notebook. Additive, learner-scoped storage; no global profile state."""
import json
import re
import time
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from . import db

router=APIRouter(prefix='/api/academy')
SCHEMA="""
CREATE TABLE IF NOT EXISTS academy_note(learner TEXT NOT NULL,kind TEXT NOT NULL,ref TEXT NOT NULL,
 body TEXT NOT NULL,updated REAL NOT NULL,PRIMARY KEY(learner,kind,ref));
CREATE INDEX IF NOT EXISTS academy_note_updated ON academy_note(learner,kind,updated DESC);
CREATE TABLE IF NOT EXISTS academy_event(learner TEXT NOT NULL,event_id TEXT NOT NULL,kind TEXT NOT NULL,
 ref TEXT NOT NULL,body TEXT NOT NULL,happened REAL NOT NULL,PRIMARY KEY(learner,event_id));
"""
def init(c):
    c.executescript(SCHEMA)
def enc(value):
    text=json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    if len(text.encode())>62500:raise HTTPException(413,'单条学习记录太长')
    return text
def get(c,lid,kind,ref,default=None):
    row=c.execute('SELECT body FROM academy_note WHERE learner=? AND kind=? AND ref=?',(lid,kind,ref)).fetchone()
    return json.loads(row[0]) if row else default
def save(c,lid,kind,ref,value):
    c.execute('INSERT INTO academy_note VALUES(?,?,?,?,?) ON CONFLICT(learner,kind,ref) DO UPDATE SET body=excluded.body,updated=excluded.updated',(lid,kind,ref,enc(value),time.time()))
def entries(c,lid,kind,limit=60):
    return [{'ref':r[0],'value':json.loads(r[1]),'updated':r[2]} for r in c.execute('SELECT ref,body,updated FROM academy_note WHERE learner=? AND kind=? ORDER BY updated DESC LIMIT ?',(lid,kind,limit))]
def event(c,lid,event_id,kind,ref,body):
    c.execute('INSERT OR IGNORE INTO academy_event VALUES(?,?,?,?,?,?)',(lid,event_id,kind,ref,enc(body),time.time()))
class Note(BaseModel):
    value:dict
SAFE_KINDS={'view','help','position','diagnosis','reading','repertoire','practice'}
def ref_ok(kind,ref):
    if kind not in SAFE_KINDS or not re.fullmatch(r'[a-zA-Z0-9._:-]{1,100}',ref):raise HTTPException(400,'未知记录类型或标识')
@router.put('/notes/{kind}/{ref}')
def update_note(kind:str,ref:str,body:Note):
    ref_ok(kind,ref);lid=db.local_learner_id()
    with db.db() as c:
        init(c);save(c,lid,kind,ref,body.value)
        if kind in ('position','diagnosis','practice','reading'):
            from .training import today
            event(c,lid,'learn:'+today()+':'+kind+':'+ref,kind,ref,{})
    return {'saved':True}
@router.get('/notes/{kind}/{ref}')
def read_note(kind:str,ref:str):
    if not (kind=='play' and ref in ('current','last-finished')):ref_ok(kind,ref)
    lid=db.local_learner_id()
    with db.db() as c:
        init(c);return {'value':get(c,lid,kind,ref)}
@router.get('/notes/{kind}')
def list_notes(kind:str):
    ref_ok(kind,'list');lid=db.local_learner_id()
    with db.db() as c:
        init(c);return {'items':entries(c,lid,kind)}


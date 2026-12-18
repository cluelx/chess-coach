"""Local curriculum progress is scoped to the current learner, independent of browser port."""
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel,Field
from . import db
from .academy import init
from .academy_assignments import section_info,set_progress
import re,time
router=APIRouter(prefix='/api/academy-courses')
class Position(BaseModel):
    scene:int=Field(ge=0,le=500); step:int=Field(ge=0,le=1000); done:bool=False; solved:bool=False
def ensure(c):
    c.execute('CREATE TABLE IF NOT EXISTS academy_course_progress(learner TEXT NOT NULL,lesson TEXT NOT NULL,scene INTEGER NOT NULL,step INTEGER NOT NULL,done INTEGER NOT NULL,solved INTEGER NOT NULL,updated INTEGER NOT NULL,PRIMARY KEY(learner,lesson))')
@router.get('/progress')
def progress():
    lid=db.local_learner_id()
    with db.db() as c:
        ensure(c);return {r['lesson']:{'scene':r['scene'],'step':r['step'],'done':bool(r['done']),'solved':bool(r['solved']),'updated':r['updated']} for r in c.execute('SELECT * FROM academy_course_progress WHERE learner=?',(lid,))}
@router.put('/progress/{lesson}')
def put(lesson:str,body:Position):
    if not re.fullmatch('[a-z0-9][a-z0-9-]{0,47}',lesson):raise HTTPException(422,'课程编号无效')
    lid=db.local_learner_id()
    with db.db() as c:
        init(c);ensure(c);c.execute('BEGIN IMMEDIATE')
        if not section_info(c,lid,'field-guide:'+lesson):raise HTTPException(404,'课程不存在')
        c.execute('INSERT INTO academy_course_progress VALUES(?,?,?,?,?,?,?) ON CONFLICT(learner,lesson) DO UPDATE SET scene=excluded.scene,step=excluded.step,done=MAX(done,excluded.done),solved=MAX(solved,excluded.solved),updated=excluded.updated',(lid,lesson,body.scene,body.step,int(body.done),int(body.solved),int(time.time()*1000)))
        shared=set_progress(c,lid,'field-guide:'+lesson,body.step,body.done)
    return {'ok':True,**shared}

"""Training API; all plan and review-state edits require explicit confirmation."""
from fastapi import APIRouter,HTTPException,Query
import json
from pydantic import BaseModel,Field
from . import db,training

router=APIRouter(prefix='/api/training')


def run(fn,*args,**kwargs):
    try:return fn(db.local_learner_id(),*args,**kwargs)
    except ValueError as exc:raise HTTPException(400,str(exc)) from exc


@router.get('/daily')
def daily():
    # A stable rotation independent of practice results and plan revisions.
    from datetime import date
    today = date.fromisoformat(training.today())
    count = db.one('SELECT COUNT(*) n FROM puzzle')['n']
    if not count:
        raise HTTPException(404, '本地题库暂无练习')
    row = db.one('SELECT id FROM puzzle ORDER BY id LIMIT 1 OFFSET ?', (today.toordinal() % count,))
    return {'day': today.isoformat(), 'puzzle': run(training.exercise, 'lichess:' + row['id'])}


@router.get('/recommendations')
def recommendations(themes:str='',rating_min:int|None=None,rating_max:int|None=None,mode:str='mixed',limit:int=8,review_id:int|None=None):
    return run(training.recommendations,themes=[t for t in themes.split(',') if t] or None,
               rating_min=rating_min,rating_max=rating_max,mode=mode,limit=limit,review_id=review_id)


class StartIn(BaseModel):
    puzzle_key:str=Field(min_length=1,max_length=150)
    task_id:str|None=None
    learning_v2:bool=False


@router.post('/sessions')
def start(body:StartIn):return run(training.start_session,body.puzzle_key,body.task_id,body.learning_v2)


class ActionIn(BaseModel):
    request_id:str=Field(min_length=1,max_length=100)
    uci:str|None=Field(default=None,max_length=5)


@router.post('/sessions/{session_id}/move')
def move(session_id:str,body:ActionIn):
    result=run(training.session_action,session_id,body.request_id,'move',body.uci)
    return {**result,'stats':db.stats(db.local_learner_id()),'progress':db.kp_progress(db.local_learner_id())}


@router.get('/sessions/{session_id}/history')
def session_history(session_id:str):
    if not db.one('SELECT id FROM training_session WHERE id=? AND learner_id=?',(session_id,db.local_learner_id())):raise HTTPException(404,'练习会话不存在')
    return {'items':[{**dict(r),'response':json.loads(r['response'])} for r in db.query('SELECT * FROM training_answer WHERE session_id=? ORDER BY created_at',(session_id,))]}


@router.get('/exercise')
def named_exercise(key:str=Query(min_length=1,max_length=150)):return run(training.exercise,key)


@router.get('/meta')
def meta():return {'themes':sorted({r['theme'] for r in db.query('SELECT DISTINCT theme FROM puzzle_theme')}|{'mateIn1','mate'})}


@router.post('/sessions/{session_id}/hint')
def hint(session_id:str,body:ActionIn):return run(training.session_action,session_id,body.request_id,'hint')


@router.post('/sessions/{session_id}/reveal')
def reveal(session_id:str,body:ActionIn):return run(training.session_action,session_id,body.request_id,'reveal')


@router.post('/sessions/{session_id}/abandon')
def abandon(session_id:str,body:ActionIn):return run(training.session_action,session_id,body.request_id,'abandon')


@router.get('/history')
def history(limit:int=50):return {'items':run(training.history,limit)}


@router.get('/reviews')
def reviews():return {'items':run(training.reviews)}


class ReviewStateIn(BaseModel):
    puzzle_key:str=Field(min_length=1,max_length=150)
    state:str=Field(pattern='^(archived|learning)$')
    confirmed:bool=False


def confirm(value):
    if not value:raise HTTPException(409,'需要用户确认后才能修改')


@router.post('/reviews/state')
def review_state(body:ReviewStateIn):
    confirm(body.confirmed)
    return run(training.set_review_state,body.puzzle_key,body.state)


@router.get('/plan')
def plan():return {**run(training.plan),'suggestion':run(training.proposal)}


class GoalIn(BaseModel):
    goal:str|None=Field(default=None,max_length=500)
    daily_count:int|None=Field(default=None,ge=1,le=30)
    days:int|None=Field(default=None,ge=1,le=28)
    themes:list[str]|None=Field(default=None,max_length=10)
    rating_min:int|None=Field(default=None,ge=0,le=4000)
    rating_max:int|None=Field(default=None,ge=0,le=4000)


@router.post('/plan/preview')
def preview(body:GoalIn):return run(training.proposal,**body.model_dump(exclude_none=True))


class PlanIn(BaseModel):
    config:dict
    base_revision:int=Field(ge=0)
    confirmed:bool=False


@router.post('/plan')
def apply(body:PlanIn):
    confirm(body.confirmed)
    return run(training.apply_plan,body.config,body.base_revision)


@router.get('/diagnostics')
def diagnostics():
    lid=db.local_learner_id()
    versions=[{**dict(r),'config':json.loads(r['config'])} for r in db.query('SELECT * FROM training_plan WHERE learner_id=? ORDER BY created_at DESC',(lid,))]
    proposals=[{**dict(r),'payload':json.loads(r['payload'])} for r in db.query('SELECT * FROM training_proposal WHERE learner_id=? ORDER BY created_at DESC LIMIT 20',(lid,))]
    return {'summary':run(training.summary),'plan_versions':versions,'proposals':proposals,'review_schedule':run(training.reviews)}

"""One-click scheduling and idempotent course/plan progress.

Course version and chapter IDs are pinned in the task material, not the page's
current version. Task progress remains durable across plan revisions and skip/retry.
"""
from datetime import date,timedelta
import hashlib
import json
import re
import time
import uuid
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Literal
from . import db, training, paths, learning_system as ls
from .academy import init, get, save, event
from . import academy_plans as plans

router=APIRouter(prefix='/api/academy')
ID=re.compile(r'^[a-zA-Z0-9-]{1,64}$')


class Assignment(BaseModel):
    kind:Literal['resource','work','first-game','field-guide']
    ref:str=Field(min_length=1,max_length=64)
    version:int=Field(default=0,ge=0,le=10000)
    chapters:list[str]=Field(default_factory=list,max_length=60)
    arrangement:Literal['default','whole','chapters']='default'


class Section(BaseModel):
    key:str=Field(max_length=190)
    step:int=Field(default=0,ge=0,le=800)
    complete:bool=False


def missing(text='课程、章节或资料不存在'):
    raise HTTPException(404,text)


def key_now():
    return training.today()


def first_sections():
    data=json.loads(paths.resource_path('web','first-game','course.zh-CN.json').read_text(encoding='utf8'))
    return data.get('chapters') or data.get('sections') or []


def field_data():
    p=paths.resource_path('web','field-guide','courses.json')
    if not p.is_file():return []
    data=json.loads(p.read_text(encoding='utf8'))
    return data if isinstance(data,list) else data.get('courses') or data.get('lessons') or []


def section_base(key,title,route,minutes=8):
    return {'key':key,'kind':'course','title':title,'route':route,'minutes':minutes,'completion':[key]}


def course_fields(c,lid,kind,ref,version=0):
    if not ID.fullmatch(ref):missing()
    if kind=='first-game':
        content=first_sections()
        return '国际象棋入门',[
            section_base(f'first-game:{i}', x.get('title') or f'第 {i+1} 节',f'#/first-game?section={i}',5)
            for i,x in enumerate(content)]
    if kind=='field-guide':
        row=next((x for x in field_data() if x.get('id')==ref),None)
        if not row:missing()
        return row['title'],[section_base(f'field-guide:{ref}',row['title'],'#/academy-courses/'+ref,
                min(90,max(5,int(row.get('minutes') or 12))))]
    if kind=='work':
        idx=get(c,lid,'work-index',ref)
        if not idx or idx.get('kind')!='lesson':missing()
        ver=version or idx['version']
        doc=get(c,lid,'work-version',ref+':'+str(ver))
        if not doc:missing('指定版本不存在')
        base=f'work:{ref}:{ver}';route=f'#/study-works?id={ref}&version={ver}'
        return doc['title'],[section_base(base+':'+x['id'],x['title'],route+'&part='+x['id'],
            min(20,max(4,(len(x['text'])+129)//130+4*(bool(x['san']))))) for x in doc['parts']]
    if kind=='resource':
        row=c.execute("SELECT payload FROM learning_resource WHERE learner_id=? AND id=?",(lid,ref)).fetchone()
        if not row:missing()
        material=json.loads(row[0])
        title=material.get('title') or '学习资料'
        route='#/study-material?id='+ref
        if material.get('kind')=='course' and material.get('materials'):
            chapters=sorted({int(x['lesson']) for x in material['materials'] if x.get('lesson')})
            return title,[section_base(f'saved-course:{ref}:{x}',f'{title} · 第{x}课',
                    f'#/favorites/{ref}?chapter={x}',8) for x in chapters]
        if material.get('kind')=='tutorial' and material.get('local_url'):
            route=material['local_url']
        return title,[{**section_base('resource:'+ref,title,route,12),'kind':material['kind'],'completion':[]}]


def section_info(c,lid,key):
    fields=key.split(':')
    try:
        if len(fields)==2 and fields[0]=='first-game':kind,ref,ver='first-game','intro',0
        elif len(fields)==2 and fields[0]=='field-guide':kind,ref,ver='field-guide',fields[1],0
        elif len(fields)==4 and fields[0]=='work' and fields[2].isdigit():kind,ref,ver='work',fields[1],int(fields[2])
        elif len(fields)==3 and fields[0]=='saved-course':kind,ref,ver='resource',fields[1],0
        else:return None
        _, rows=course_fields(c,lid,kind,ref,ver)
        return next((r for r in rows if r['key']==key),None)
    except HTTPException as exc:
        if exc.status_code==404:return None
        raise


def public_version(v):
    return '#/study-plan?version='+v


def plan_active(c,lid):
    idx=plans.current(c,lid)
    return idx,get(c,lid,'curriculum-version',idx['active'],{}) if idx['active'] else {}


def assign_result(v,tasks,receipt=None,created=False):
    return {'plan_id':v['id'],'plan_title':v['title'],'route':public_version(v['id']),'receipt':receipt,'created':created,
        'tasks':[{'id':t['id'],'key':t['key'],'day':t['day'],'minutes':t['minutes'],
          'date':(date.fromisoformat(v['start'])+timedelta(days=t['day']-1)).isoformat()} for t in tasks]}


def save_revision(c,lid,idx,v,tasks,title=None):
    ref=uuid.uuid4().hex
    edition={**v,'id':ref,'title':title or v.get('title') or '我的学习安排','tasks':tasks,
        'revision':idx['revision']+1,'created':time.time(),'source':'quick_add','start':v.get('start') or key_now()}
    save(c,lid,'curriculum-version',ref,edition)
    save(c,lid,'curriculum','index',{**idx,'active':ref,'revision':edition['revision']})
    return edition


def sync(c,lid,t):
    needed=t['material'].get('completion',[])
    if not needed:return False
    states=[get(c,lid,'section-progress',key,{}) for key in needed]
    if not every_done(states):
        return False
    old=get(c,lid,'task-status',t['id'],{})
    if old.get('value')=='completed':return False
    when=max(s['completed_at'] for s in states)
    state={'value':'completed','when':when,'receipt':'shared_course','actual_course_progress':True}
    save(c,lid,'task-status',t['id'],state)
    event(c,lid,'task:'+t['id']+':completed','task',t['id'],state)
    return True


def every_done(states):
    return bool(states) and all(s.get('completed_at') is not None for s in states)


@router.get('/assignment-state')
def assignment_state():
    lid=db.local_learner_id()
    with db.db() as c:
        init(c)
        idx,_=plan_active(c,lid)
        return {'active':idx['active'],'route':public_version(idx['active']) if idx['active'] else '#/study-plan'}


@router.post('/assign')
def assign(body:Assignment):
    lid=db.local_learner_id()
    per_day=ls.preferences(lid)['answers'].get('minutes_per_day') or 20
    per_day=max(5,min(180,int(per_day))) if isinstance(per_day,(int,float)) else 20
    with db.db() as c:
        init(c);c.execute('BEGIN IMMEDIATE')
        title,parts=course_fields(c,lid,body.kind,body.ref,body.version)
        if not parts:missing()
        asked=set(body.chapters)
        if asked:
            selected=[p for p in parts if p['key'] in asked]
            if len(selected)!=len(asked):missing('课程章节已变更，未修改计划')
        else:selected=parts
        idx,v=plan_active(c,lid)
        existing=list(v.get('tasks') or [])
        covered={k for t in existing for k in t['material'].get('completion',[])}
        already=[t for t in existing if t['key'] in {p['key'] for p in selected} or
            not set(t['material'].get('completion',[])).isdisjoint(p['key'] for p in selected)]
        selected=[p for p in selected if p['key'] not in covered and not any(t['key']==p['key'] for t in existing)]
        if not selected:return assign_result(v,already)
        total=sum(p['minutes'] for p in selected)
        whole=len(selected)>1 and (body.arrangement=='whole' or
                 body.arrangement=='default' and len(selected)<=3 and total<=per_day)
        if whole:
            combined='cohort:'+hashlib.sha256(json.dumps([p['key'] for p in selected]).encode()).hexdigest()[:32]
            selected=[{**selected[0],'key':combined,'title':title,'minutes':total,
                'completion':[p['key'] for p in selected]}]
        if len(existing)+len(selected)>160:raise HTTPException(409,'当前计划已满 160 项，请先归档或调整，不会覆盖原内容。')
        start=date.fromisoformat(v.get('start') or key_now())
        minimum=min(90,max(1,(date.fromisoformat(key_now())-start).days+1))
        assigned=[]
        for m in selected:
            usage={day:sum(t['minutes'] for t in existing+assigned if t['day']==day and
                          get(c,lid,'task-status',t['id'],{}).get('value','pending')=='pending') for day in range(minimum,91)}
            fit=next((day for day,mins in usage.items() if not mins or mins+m['minutes']<=per_day),None)
            if fit is None:raise HTTPException(409,'本轮没有可放入的学习日期，请调整当前计划。')
            task={'id':uuid.uuid4().hex,'key':m['key'],'material':m,'day':fit,'minutes':m['minutes'],
                  'goal':'学习：'+m['title'],'stage':'补充学习 · 第 '+str((fit-1)//7+1)+' 周'}
            assigned.append(task)
        edition=save_revision(c,lid,idx,v,existing+assigned,title if not v else None)
        receipt=uuid.uuid4().hex
        save(c,lid,'assignment',receipt,{'ids':[t['id'] for t in assigned],'plan_id':edition['id'],'original_active':idx['active']})
        for t in assigned:sync(c,lid,t)
        event(c,lid,'assign:'+receipt,'task',edition['id'],{'count':len(assigned)})
        return assign_result(edition,assigned,receipt,created=not v)


@router.post('/assign/{receipt}/undo')
def undo(receipt:str):
    lid=db.local_learner_id()
    with db.db() as c:
        init(c);c.execute('BEGIN IMMEDIATE')
        row=get(c,lid,'assignment',receipt)
        if not row:missing('该加入记录不存在')
        idx,v=plan_active(c,lid)
        if row.get('undone'):return {'route':public_version(v['id']) if v else '#/study-plan','reused':True}
        ids=set(row['ids'])
        if any(get(c,lid,'task-status',tid) for tid in ids):
            raise HTTPException(409,'已有学习进度，未撤销。历史记录不会被删除。')
        keep=[t for t in v.get('tasks',[]) if t['id'] not in ids]
        if len(keep)==len(v.get('tasks',[])):
            return {'route':public_version(v['id']) if v else '#/study-plan','reused':True}
        if keep:
            edition=save_revision(c,lid,idx,v,keep);route=public_version(edition['id'])
        else:
            save(c,lid,'curriculum','index',{**idx,'active':None,'revision':idx['revision']+1});route='#/study-plan'
        save(c,lid,'assignment',receipt,{**row,'undone':True})
        event(c,lid,'undo:'+receipt,'task',receipt,{})
        return {'route':route}


@router.get('/section-progress')
def progress(key:str):
    lid=db.local_learner_id()
    with db.db() as c:
        init(c)
        if not section_info(c,lid,key):missing()
        _,edition=plan_active(c,lid)
        tasks=[t for t in edition.get('tasks',[]) if key in t['material'].get('completion',[]) or
            key.startswith('first-game:') and t['key']=='course:'+key.split(':')[1]]
        return {'progress':get(c,lid,'section-progress',key,{}),
            'plan':assign_result(edition,tasks) if tasks else None}


def set_progress(c,lid,key,step=0,complete=False):
    old=get(c,lid,'section-progress',key,{})
    now=time.time()
    value={'step':step,'last_opened':now,'completed_at':old.get('completed_at') or (now if complete else None)}
    save(c,lid,'section-progress',key,value)
    if complete and not old.get('completed_at'):
        event(c,lid,'course:'+key,'position',key,{'completed_at':value['completed_at']})
    _,edition=plan_active(c,lid)
    linked=0
    for t in edition.get('tasks',[]):
        if key.startswith('first-game:') and t['key']=='course:'+key.split(':')[1]:
            t={**t,'material':{**t['material'],'completion':[key]}}
        if key in t['material'].get('completion',[]):linked+=int(sync(c,lid,t))
    return {**value,'updated_plan_tasks':linked,'route':public_version(edition['id']) if edition.get('id') else '#/study-plan'}


@router.put('/section-progress')
def update(body:Section):
    lid=db.local_learner_id()
    with db.db() as c:
        init(c);c.execute('BEGIN IMMEDIATE')
        if not section_info(c,lid,body.key):missing()
        return set_progress(c,lid,body.key,body.step,body.complete)

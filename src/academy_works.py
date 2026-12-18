"""Editable coach workspaces. Proposals never implicitly replace adopted teaching materials."""
from __future__ import annotations
import uuid,time
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel,Field
import chess
from . import db
from .academy import init,get,save,entries,event
router=APIRouter(prefix='/api/academy')
class Part(BaseModel):
    id:str=Field(default='',max_length=36)
    title:str=Field(min_length=1,max_length=160)
    text:str=Field(min_length=1,max_length=6000)
    fen:str=Field(default='',max_length=120)
    san:str=Field(default='',max_length=900)
    objective:str=Field(default='',max_length=400)
    activity:str=Field(default='',max_length=600)
    check:str=Field(default='',max_length=900)
    example:str=Field(default='',max_length=1400)
    pitfall:str=Field(default='',max_length=700)
    prerequisite:str=Field(default='',max_length=400)
class Proposal(BaseModel):
    work_id:str=Field(default='',max_length=32)
    base:int=Field(default=0,ge=0)
    kind:str=Field(pattern='^(lesson|research|report)$')
    title:str=Field(min_length=1,max_length=160)
    parts:list[Part]=Field(min_length=1,max_length=40)
def check_lesson(x):
    """Quality floor for newly generated lessons; existing versions remain readable unmodified."""
    goals=set();explanations=set()
    for idx,part in enumerate(x.parts,1):
        missing=[k for k,minimum in (('objective',4),('text',24),('activity',5),('check',5)) if len(getattr(part,k).strip())<minimum]
        if not part.san.strip() and len(part.example.strip())<12:missing.append('san 或具体 example')
        if missing:raise ValueError('第 '+str(idx)+' 节缺少 '+', '.join(missing)+'；棋谱或链接只能当例证，不能当整节课。')
        goal=''.join(part.objective.split());body=''.join(part.text.split())
        if goal in goals or body in explanations:raise ValueError('第 '+str(idx)+' 节重复已有目标或讲解；请合并示例并保留不同学习活动。')
        goals.add(goal);explanations.add(body)
class Adopt(BaseModel):
    confirmed:bool=False
def getwork(c,lid,w):
    x=get(c,lid,'work-index',w)
    if not x:raise HTTPException(404,'成果不存在')
    return x
def propose(lid,x):
    with db.db() as c:
        init(c);c.execute('BEGIN IMMEDIATE');wid=x.work_id or uuid.uuid4().hex
        index=getwork(c,lid,wid) if x.work_id else {'version':0,'active':0,'kind':x.kind,'history':[]}
        if x.base!=index['version'] or index['kind']!=x.kind:raise HTTPException(409,'版本已更新或类别不一致，请重新打开')
        prev=get(c,lid,'work-version',wid+':'+str(x.base),{});prior={p['id']:p for p in prev.get('parts',[])};parts=[];ids=set()
        for item in x.parts:
            pid=item.id or uuid.uuid4().hex
            if pid in ids or (item.id and pid not in prior):raise HTTPException(409,'章节身份重复或已失效')
            ids.add(pid);p=item.model_dump();p['id']=pid
            if p['fen'] or p['san']:
                try:
                    b=chess.Board(p['fen'] or chess.STARTING_FEN)
                    if not b.is_valid():raise ValueError()
                    for token in p['san'].split():
                        m=b.parse_san(token)
                        if not m:raise ValueError()
                        b.push(m)
                except ValueError:raise HTTPException(422,'章节局面或变化不合法') from None
            parts.append(p)
        v=index['version']+1
        doc={'id':wid,'title':x.title,'kind':x.kind,'version':v,'parts':parts,'created':time.time(),'changed':[p['id'] for p in parts if p!=prior.get(p['id'])],'removed':sorted(set(prior)-ids)}
        save(c,lid,'work-version',wid+':'+str(v),doc);index.update(title=x.title,version=v,history=index['history']+[v]);save(c,lid,'work-index',wid,index);return doc
@router.get('/works')
def works():
    with db.db() as c:init(c);return {'items':entries(c,db.local_learner_id(),'work-index',100)}
@router.get('/works/{wid}')
def work(wid:str,version:int=0):
    lid=db.local_learner_id()
    with db.db() as c:
        init(c);x=getwork(c,lid,wid);v=get(c,lid,'work-version',wid+':'+str(version or x['version']))
        if not v:raise HTTPException(404,'成果版本不存在')
        return {'index':x,'doc':v}
@router.post('/works')
def create(x:Proposal):return propose(db.local_learner_id(),x)
@router.post('/works/{wid}/{ver}/favorite')
def favorite(wid:str,ver:int):
    from . import learning_system as store
    lid=db.local_learner_id()
    response=work(wid,ver)
    doc=response['doc']
    if doc['kind']!='lesson':raise HTTPException(409,'这份成果不是课程')
    r=store.resource(lid,'course',doc['title'],source_id=wid+':'+str(ver),content='已收藏原课程的固定版本。',
      work_id=wid,work_version=ver,work_route='#/study-works?id='+wid+'&version='+str(ver),persist=False)
    try:return store.get_resource(lid,r['id'])
    except ValueError:return store.save_resource(lid,r)


@router.post('/works/{wid}/{ver}/adopt')
def adopt(wid:str,ver:int,body:Adopt):
    lid=db.local_learner_id()
    with db.db() as c:
        init(c);c.execute('BEGIN IMMEDIATE');idx=getwork(c,lid,wid)
        if not body.confirmed or ver!=idx['version']:raise HTTPException(409,'只可明确采用最新版本')
        idx['active']=ver;save(c,lid,'work-index',wid,idx);event(c,lid,'work:'+wid+':'+str(ver),'work',wid,{});return idx

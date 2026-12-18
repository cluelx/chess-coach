"""Revisioned, local, opt-in study plans. The model can propose; only UI can adopt."""
import copy, hashlib, json, time, uuid, re
from datetime import date,timedelta
from urllib.parse import urlsplit, quote
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel,Field
from . import db,training,learning_system as ls
from .academy import get,save,init,entries,event
router=APIRouter(prefix='/api/academy')
def tok():return uuid.uuid4().hex
def catalog(lid):
    rows=[]
    def add(key,kind,title,route,**extra):rows.append(dict(key=key,kind=kind,title=title,route=route,**extra))
    for i,title in [(0,'第一盘棋'),(8,'将军与应将'),(9,'将死'),(11,'王车易位'),(13,'兵升变'),(14,'短对局逐步回放')]:
        add('course:'+str(i),'course',title,'#/first-game?section='+str(i),completion=['first-game:'+str(i)])
    for key,title in [('italian','意大利开局'),('london','伦敦体系'),('queens','后兵开局')]:add('opening:'+key,'opening',title,'#/repertoire?line='+key)
    add('play:start','play','从初始局面执白与入门电脑实战','#/play?side=white&difficulty=gentle')
    add('review:after','review','复盘刚保存的电脑对局','#/review',requires='saved-game')
    add('test:understanding','assessment','口述对方的威胁并完成棋力小测','#/diagnostics')
    puzzles=list(db.query('SELECT id,rating,themes FROM puzzle ORDER BY id LIMIT 12'))
    # Preserve all original material keys for historical plans. A stable easy
    # shelf prevents selecting 1300–1700 rated puzzles for a first-week learner
    # merely because alphanumeric IDs sort first in a database with 34k items.
    for theme in ('mateIn1','hangingPiece','fork'):
        puzzles.extend(db.query('SELECT id,rating,themes FROM puzzle WHERE rating BETWEEN 500 AND 800 AND themes LIKE ? ORDER BY rating,id LIMIT 3',('%'+theme+'%',)))
    used=set()
    for r in puzzles:
        if r['id'] in used:continue
        used.add(r['id'])
        tags=set((r['themes'] or '').split())
        theme=next((v for k,v in [('mateIn1','一步将死'),('hangingPiece','无保护棋子'),('fork','双重攻击')] if k in tags),'战术练习')
        add('puzzle:'+r['id'],'puzzle',theme+' · 固定战术题 '+r['id'],'#/task-puzzle?key='+quote('lichess:'+r['id']),puzzle_key='lichess:'+r['id'],rating=r['rating'],training_theme=theme)
    for r in db.query('SELECT id,puzzle FROM training_personal WHERE learner_id=? AND active=1 ORDER BY updated_at DESC LIMIT 8',(lid,)):
        add('error:'+r['id'],'personal','个人复盘失误 · '+r['id'][:8],'#/task-puzzle?key='+quote('personal:'+r['id']),puzzle_key='personal:'+r['id'])
    for r in db.query('SELECT id,kind,title,url FROM learning_resource WHERE learner_id=? ORDER BY created_at DESC LIMIT 90',(lid,)):
        kind=r['kind'];url=r['url'] or ''
        if url:
            u=urlsplit(url)
            if u.scheme not in ('http','https') or not u.hostname or u.username or u.password:continue
            add('resource:'+r['id'],kind,r['title'],url,network='打开时需联网，当前未验证可访问性')
        elif kind in ('tutorial','course','game','article','knowledge','engine','puzzle'):
            add('resource:'+r['id'],kind,r['title'],'#/study-material?id='+r['id'])
    add('guide:rules','web','国际棋联正式规则：行棋及胜负（英文）','https://handbook.fide.com/chapter/E012023',network='官方网页；打开时实际确认网络状态')
    for code,title in [('BV1qTp6zJEHC','新手教程：意大利开局'),('BV1Se411D7QD','新手之友：伦敦系统'),('BV1cK4y1w7S8','伦敦体系 EP4：镜像变化')]:
        add('video:'+code,'video',title,'https://www.bilibili.com/video/'+code,network='原站链接，时长及可访问性以原站为准；不自动转换')
    add('pgn:mini','game','四步杀示范对局：按着法回放','#/first-game?section=14')
    add('kb:notation','knowledge','本地知识：读懂将军、将死和棋谱符号','#/first-game?section=8')
    for row in db.query('SELECT id,title FROM kb_document ORDER BY title,id LIMIT 12'):
        add('kbdoc:'+row['id'],'knowledge',row['title'],'#/study-material?id=kbdoc:'+quote(row['id']))
    return rows
def beginner_materials(rows,preferences,request='',keep=()):
    # Puzzle training ratings are only a proxy for exercise difficulty, never an Elo prediction.
    # Requested advanced practice stays available and previously adopted tasks remain resolvable.
    if preferences.get('level')!='从零开始' or re.search(r'(?:要|想|尝试|提高|挑战).{0,6}(?:高难|困难|进阶|1[0-9]{3}\s*分)',request):return rows
    keep=set(keep)
    return [r for r in rows if r['kind']!='puzzle' or r['key'] in keep or
            (isinstance(r.get('rating'),int) and r['rating']<=800)]

def current(c,lid):return get(c,lid,'curriculum','index',{'revision':0,'active':None,'draft':None})
def overview(lid):
    with db.db() as c:
        init(c);idx=current(c,lid);return {**idx,'today':training.today(),'draft':get(c,lid,'curriculum-version',idx['draft']) if idx['draft'] else None,'active':get(c,lid,'curriculum-version',idx['active']) if idx['active'] else None,'statuses':{x['ref']:x['value'] for x in entries(c,lid,'task-status',500)},'versions':[{'id':x['ref'],'title':x['value']['title'],'revision':x['value']['revision']} for x in entries(c,lid,'curriculum-version',60)]}
class PlanSlot(BaseModel):
    day:int=Field(ge=1,le=90)
    material:int=Field(ge=0,le=159)
    minutes:int=Field(ge=1,le=480)
    goal:str=Field(min_length=5,max_length=220)

class PlanBundle(BaseModel):
    title:str=Field(min_length=3,max_length=160)
    tasks:list[PlanSlot]=Field(min_length=1,max_length=160)

def stated_duration(request):
    def read(raw):
        if not raw:return None
        if raw.isdigit():return int(raw)
        d=dict(zip('零一二三四五六七八九',range(10)));d['两']=2
        if '十' in raw:
            a,_,b=raw.partition('十')
            return (d.get(a,1) if a else 1)*10+d.get(b,0)
        return d.get(raw)
    numbers=r'([0-9一二两三四五六七八九十]+)'
    days=re.search(numbers+r'\s*(?:天|日|星期|周)',request)
    minutes=re.search(numbers+r'\s*分钟',request)
    duration=read(days[1]) if days else None
    if duration and ('星期' in days[0] or '周' in days[0]):duration*=7
    return duration,read(minutes[1]) if minutes else None

async def compose_plan(lid,request,config,opts):
    from . import coach_aux as aux
    # No provider may invent DB keys. Only known material indices can become
    # tasks. No state, including the revision, is changed before validation.
    original=overview(lid);pool=[x for x in catalog(lid) if not x['key'].startswith('resource:')][:140]
    accepted=ls.preferences(lid).get('answers') or {}
    pool=beginner_materials(pool,accepted,request)
    days,minutes=stated_duration(request)
    safe=[{'n':i,'kind':x['kind'],'title':x['title'][:110],'rating':x.get('rating')} for i,x in enumerate(pool)]
    packet={'request':request,'profile':{k:accepted[k] for k in ('level','goal','minutes_per_day') if accepted.get(k)},
            'explicit_days':days,'explicit_minutes_per_day':minutes,'materials':safe}
    prompt=('你是国际象棋私人教练。只从给定材料中选择。输出 JSON：{"title":"主题标题","tasks":[{"day":1,"material":0,"minutes":10,"goal":"清楚写出棋手要做什么及怎样自测"}]}。'
            'material 是给定 n 整数。用户要求几天就覆盖每一天，每天分钟数是当日所有任务的总和，不要自动采用，不用检索。'
            '对零基础，从棋子如何走、看到将军如何应对开始，优先一步的观察或将死题；难度数值是题目分级，不是棋手水平。不要要求新手在倒计时内独立完成高难题。混合安排适合该用户的课程、练题、复盘或实战等材料；明确要求的类型要包含。按用户目标安排难度递进，目标不要笼统重复。')
    writer=config.model_copy(update={'assistant_model':config.coach_model,'assistant_enabled':True})
    for attempt in range(2):
        result,meta=await aux.call(writer,prompt,packet,PlanBundle,opts)
        if not result:return None,meta
        try:
            if any(t.material>=len(pool) for t in result.tasks):raise ValueError('只能引用给定 n，不能自己编材料编号')
            if days and days<=90 and {t.day for t in result.tasks}!=set(range(1,days+1)):raise ValueError('按用户要求覆盖 1 到 '+str(days)+' 天')
            if minutes and any(sum(t.minutes for t in result.tasks if t.day==i)!=minutes for i in {t.day for t in result.tasks}):raise ValueError('每日总时长应为 '+str(minutes)+' 分钟')
            kinds={pool[t.material]['kind'] for t in result.tasks}
            required={'course':r'看课|课程','puzzle':r'练题|做题|谜题','play':r'下一盘棋|电脑实战|与电脑对弈'}
            for k,pattern in required.items():
                if re.search(pattern,request) and k not in kinds:raise ValueError('缺少用户明确要求的任务类型 '+k)
            rows=[dict(day=t.day,minutes=t.minutes,goal=t.goal,key=pool[t.material]['key']) for t in result.tasks]
            return make_draft(lid,result.title,rows,original['revision']),{**meta,'correction_count':attempt}
        except ValueError as exc:
            if attempt or '计划已更新' in str(exc):return None,{**meta,'status':'rejected_plan','reason':str(exc)[:110]}
            packet.update(fix_error=str(exc),previous=result.model_dump())
    return None,{'status':'rejected_plan'}

def editable_day(request):
    """A named day is an edit boundary only when explicitly exclusive. Avoid guessing ranges."""
    request=request or ''
    if not re.search(r'只(?:需|要|想)?(?:把|将|调整|修改|改动|改|动|缩短|压缩)|仅(?:把|将|调整|修改|改动|改|动|缩短|压缩)|(?:其[他余]|剩下).{0,8}(?:维持|不动|别动|保持|不变)|(?:别|不要|不用)(?:重做|改动|动)(?:其[他余]|剩下)',request):return None
    # More than one independently named day, list, duration range or interval is not a single-day edit.
    if re.search(r'第?[0-9一二两三四五六七八九十]+(?:天|日)?\s*[到至~～、和与及-]\s*第?[0-9一二两三四五六七八九十]+(?:天|日)',request):return None
    dates={stated_duration(n+'天')[0] for n in re.findall(r'第\s*([0-9一二两三四五六七八九十]+)\s*[天日]',request)}
    return dates.pop() if len(dates)==1 else None

def scoped_day_rows(before,proposed,day):
    """Use verbatim stored rows outside the authorized day, not model re-transcription."""
    if not any(t['day']==day for t in before):raise ValueError('现有计划没有要调整的那一天，请核对')
    additions=[t for t in proposed if t.get('day')==day]
    if not additions:raise ValueError('请给出目标日期的具体任务；其余日期由系统原样保留')
    untouched={t['id'] for t in before if t['day']!=day}
    if any(t.get('id') in untouched for t in additions):raise ValueError('不能移动其他日期的原任务')
    out=[];inserted=False
    for t in before:
        if t['day']!=day:out.append(t)
        elif not inserted:out.extend(additions);inserted=True
    if len(out)>160:raise ValueError('计划超过 160 项')
    return out,untouched

def make_draft(lid,title,rows,base_revision,source='coach',edit_day=None):
    if not isinstance(title,str) or not title.strip() or len(title)>180 or not 1<=len(rows)<=160:raise ValueError('计划需要标题及 1–160 个具体任务')
    pool={x['key']:x for x in catalog(lid)}
    with db.db() as c:
        init(c);c.execute('BEGIN IMMEDIATE');idx=current(c,lid)
        if idx['revision']!=base_revision:raise ValueError('计划已更新，请重开后修改')
        prior=get(c,lid,'curriculum-version',idx['draft'] or idx['active'] or '',{})
        old={t['id']:t for t in prior.get('tasks',[])};tasks=[];seen=set();untouched=set()
        if edit_day is not None:
            rows,untouched=scoped_day_rows(prior.get('tasks',[]),rows,edit_day)
        for item in rows:
            if item.get('id') in untouched:
                saved=old[item['id']];tasks.append(copy.deepcopy(saved));seen.add(saved['id']);continue
            ref=item['key'];material=pool.get(ref)
            token=item.get('id')
            if token and token not in old:raise ValueError('未知原任务标识')
            if not material and token and old[token]['key']==ref:material=old[token]['material']
            if not material:raise ValueError('资料未在可用清单中：'+str(ref)[:65])
            tid=token if token and old[token]['key']==ref else tok()
            if tid in seen:raise ValueError('任务身份重复')
            seen.add(tid)
            day,mins=item['day'],item['minutes'];goal=item['goal']
            if type(day)!=int or not 1<=day<=90 or type(mins)!=int or not 1<=mins<=480 or not isinstance(goal,str) or not 1<=len(goal.strip())<=350:raise ValueError('请填写合理的天数、分钟和任务目标')
            stage=item.get('stage') or (old.get(tid) or {}).get('stage') or '第 '+str((day-1)//7+1)+' 周'
            if not isinstance(stage,str) or len(stage)>100:raise ValueError('阶段目标最多 100 字')
            tasks.append(dict(id=tid,key=ref,material=material,day=day,minutes=mins,goal=goal.strip(),stage=stage))
        ref=tok();v=dict(id=ref,title=title.strip(),revision=idx['revision']+1,source=source,tasks=tasks,created=time.time(),start=prior.get('start') or training.today())
        save(c,lid,'curriculum-version',ref,v);idx.update(draft=ref,revision=v['revision']);save(c,lid,'curriculum','index',idx);return v
class Draft(BaseModel):
    title:str=Field(min_length=1,max_length=180)
    tasks:list[dict]=Field(min_length=1,max_length=160)
    base_revision:int=Field(ge=0)
class Confirm(BaseModel):
    confirmed:bool=False
    merge:bool=False
class Outcome(BaseModel):
    value:str
    receipt:str=''
def need(value):
    if not value:raise HTTPException(409,'此操作需要明确确认')
@router.get('/catalog')
def materials():return {'items':catalog(db.local_learner_id())}
@router.get('/plans')
def plans():return overview(db.local_learner_id())
@router.get('/plans/{ref}')
def version(ref:str):
    with db.db() as c:
        init(c);v=get(c,db.local_learner_id(),'curriculum-version',ref)
        if not v:raise HTTPException(404,'版本不存在')
        return v
@router.post('/plans')
def draft(x:Draft):
    try:return make_draft(db.local_learner_id(),x.title,x.tasks,x.base_revision,'edited')
    except (ValueError,KeyError,TypeError) as e:raise HTTPException(409,str(e)) from e
@router.post('/plans/{ref}/adopt')
def adopt(ref:str,body:Confirm):
    need(body.confirmed);lid=db.local_learner_id()
    with db.db() as c:
        init(c);c.execute('BEGIN IMMEDIATE');idx=current(c,lid)
        accepted=get(c,lid,'curriculum-receipt',ref,{})
        if idx['active']==ref or accepted.get('active')==idx['active'] and accepted:
            return {'active':idx['active'],'reused':True}
        if idx['draft']!=ref:raise HTTPException(409,'只可采用当前完整草稿')
        draft=get(c,lid,'curriculum-version',ref,{});old=get(c,lid,'curriculum-version',idx['active'] or '',{})
        active=ref
        if body.merge and old.get('tasks'):
            prior=old['tasks'];ids={t['id'] for t in prior}
            if not any(t['id'] in ids for t in draft['tasks']):
                def signature(t):return (t['key'],t['goal'].strip(),t['minutes'],t['day'])
                known={signature(t) for t in prior}
                extra=[t for t in draft['tasks'] if signature(t) not in known]
                high=max(t['day'] for t in prior)
                if extra and max(t['day'] for t in extra)+high>90:
                    raise HTTPException(409,'追加后超过 90 天，请在草稿中调整日期或明确选择替换。')
                if extra:
                    active=tok();idx['revision']+=1
                    merged={**draft,'id':active,'revision':idx['revision'],'start':old['start'],'tasks':[*prior,*[{**t,'day':t['day']+high} for t in extra]],'source':'append','parent':old['id'],'proposal':ref}
                    save(c,lid,'curriculum-version',active,merged)
                else:active=old['id']
        idx.update(active=active,draft=None);save(c,lid,'curriculum','index',idx)
        save(c,lid,'curriculum-receipt',ref,{'active':active});event(c,lid,'adopt:'+ref,'adopt',ref,{})
        from .academy_assignments import sync
        for task in get(c,lid,'curriculum-version',active,{}).get('tasks',[]):sync(c,lid,task)
        return {'active':active}
def locate(lid,tid,ref):
    with db.db() as c:
        init(c);v=get(c,lid,'curriculum-version',ref,{})
        t=next((x for x in v.get('tasks',[]) if x['id']==tid),None)
        if not t:raise HTTPException(404,'原任务或版本不存在')
        return t
@router.get('/plans/{ref}/tasks/{tid}')
def resolve(ref:str,tid:str):
    lid=db.local_learner_id();t=locate(lid,tid,ref);m=t['material'];versioned=next((r for r in catalog(lid) if r['key']==t['key']),None)
    if m.get('completion'):versioned=m # exact version, including historical chapters and grouped lessons
    if not versioned and t['key'].startswith('resource:'):
        try:row=ls.get_resource(lid,t['key'][9:]);versioned=m if row else None
        except ValueError:pass
    if not versioned:return {'ready':False,'reason':'原资料暂不可用，可替换或重查；学习记录保留。'}
    if m.get('requires')=='saved-game':
        with db.db() as c:
            version=get(c,lid,'curriculum-version',ref,{})
            prior=list(sorted(version.get('tasks',[]),key=lambda x:x['day']))
            k=next((i for i,row in enumerate(prior) if row['id']==tid),0)
            depends=next((row for row in reversed(prior[:k]) if row['material']['kind']=='play'),None)
            if depends:
                state=get(c,lid,'task-status',depends['id'],{})
                game={'id':state['receipt']} if state.get('value')=='completed' and state.get('receipt') else None
            else:game=get(c,lid,'play','last-finished')
            if not game:return {'ready':False,'reason':'先完成并保存本计划对应的电脑对局，再回到这里复盘。'}
            return {'ready':True,'route':'#/play?game='+game['id']}
    return {'ready':True,**versioned}
@router.post('/plans/{ref}/tasks/{tid}')
def outcome(ref:str,tid:str,body:Outcome):
    lid=db.local_learner_id();t=locate(lid,tid,ref)
    if body.value not in ('completed','skipped','pending'):raise HTTPException(400,'无效状态')
    with db.db() as c:
        init(c);c.execute('BEGIN IMMEDIATE')
        if current(c,lid)['active']!=ref:raise HTTPException(409,'历史计划只读')
        old=get(c,lid,'task-status',tid,{'value':'pending'})
        if old['value']==body.value:return old
        if old['value']=='completed':raise HTTPException(409,'已完成记录保留，可单独重练')
        if body.value=='completed' and t['key'].startswith('course:'):
            from .academy_assignments import section_info,set_progress
            key='first-game:'+t['key'].split(':')[1]
            if section_info(c,lid,key):
                position=get(c,lid,'section-progress',key,{})
                set_progress(c,lid,key,position.get('step',0),True)
                return get(c,lid,'task-status',tid)
        if body.value=='completed' and t['material'].get('completion'):
            raise HTTPException(409,'请打开固定版本的课程并在章节中标记学完。')
        if body.value=='completed' and t['material']['kind'] in ('puzzle','personal'):
            row=c.execute("SELECT puzzle_key,status,correct,errors,hints FROM training_session WHERE learner_id=? AND id=?",(lid,body.receipt)).fetchone()
            if not row or row['puzzle_key']!=t['material']['puzzle_key'] or row['status']!='completed':raise HTTPException(409,'须实际做完此题，只看解答不计完成')
        if body.value=='completed' and t['material']['kind']=='assessment' and not get(c,lid,'diagnosis','strength'):
            raise HTTPException(409,'请先做完可选棋力小测，再确认阶段验收；也可以跳过。')
        if body.value=='completed' and t['material']['kind']=='play':
            game=get(c,lid,'game',body.receipt)
            if not game or not game.get('saved') or not game.get('moves'):raise HTTPException(409,'先完成并保存有效对局')
        if body.value=='completed' and t['material']['kind'] in ('play','puzzle','personal'):
            used=get(c,lid,'task-receipt',body.receipt)
            if used and used.get('tid')!=tid:raise HTTPException(409,'这次练习或棋局已计入另一项任务，请重新完成本次任务')
            save(c,lid,'task-receipt',body.receipt,{'tid':tid})
        state={'value':body.value,'when':time.time(),'receipt':body.receipt};save(c,lid,'task-status',tid,state)
        event(c,lid,'task:'+tid+':'+body.value,'task',tid,state);return state


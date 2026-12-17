"""Evidence-based local training. Deterministic recommendations; confirmed plans."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import chess
from . import db, knowledge, puzzles

DAY=86400
SCHEMA="""
CREATE TABLE IF NOT EXISTS training_schema(version INTEGER PRIMARY KEY, applied_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS training_personal(
 id TEXT PRIMARY KEY,learner_id TEXT NOT NULL,position_id TEXT NOT NULL,puzzle TEXT NOT NULL,
 active INTEGER NOT NULL,updated_at REAL NOT NULL,UNIQUE(learner_id,position_id));
CREATE TABLE IF NOT EXISTS training_session(
 id TEXT PRIMARY KEY,learner_id TEXT NOT NULL,puzzle_key TEXT NOT NULL,puzzle TEXT NOT NULL,
 status TEXT NOT NULL,cursor INTEGER NOT NULL,errors INTEGER NOT NULL,hints INTEGER NOT NULL,
 started_at REAL NOT NULL,finished_at REAL,ms INTEGER,correct INTEGER,error_types TEXT NOT NULL,
 attempt_id INTEGER,task_id TEXT,result TEXT);
CREATE INDEX IF NOT EXISTS idx_training_history ON training_session(learner_id,started_at DESC);
CREATE TABLE IF NOT EXISTS training_answer(
 session_id TEXT NOT NULL,request_id TEXT NOT NULL,kind TEXT NOT NULL,uci TEXT,
 correct INTEGER,created_at REAL NOT NULL,response TEXT NOT NULL,PRIMARY KEY(session_id,request_id));
CREATE TABLE IF NOT EXISTS training_review(
 learner_id TEXT NOT NULL,puzzle_key TEXT NOT NULL,due_at REAL NOT NULL,interval_days REAL NOT NULL,
 streak INTEGER NOT NULL,lapses INTEGER NOT NULL,state TEXT NOT NULL,last_session TEXT NOT NULL,
 PRIMARY KEY(learner_id,puzzle_key));
CREATE TABLE IF NOT EXISTS training_plan(
 id TEXT PRIMARY KEY,learner_id TEXT NOT NULL,revision INTEGER NOT NULL,status TEXT NOT NULL,
 goal TEXT NOT NULL,config TEXT NOT NULL,created_at REAL NOT NULL,updated_at REAL NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS idx_training_active_plan ON training_plan(learner_id) WHERE status='active';
CREATE TABLE IF NOT EXISTS training_task(
 id TEXT PRIMARY KEY,plan_id TEXT NOT NULL,day TEXT NOT NULL,theme TEXT,target INTEGER NOT NULL,
 completed INTEGER NOT NULL,status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS training_credit(
 plan_id TEXT NOT NULL,puzzle_key TEXT NOT NULL,task_id TEXT NOT NULL,session_id TEXT NOT NULL,
 PRIMARY KEY(plan_id,puzzle_key));
CREATE TABLE IF NOT EXISTS training_proposal(
 id TEXT PRIMARY KEY,learner_id TEXT NOT NULL,base_revision INTEGER NOT NULL,payload TEXT NOT NULL,
 reason TEXT NOT NULL,status TEXT NOT NULL,created_at REAL NOT NULL);
"""


def encode(value):return json.dumps(value,ensure_ascii=False,sort_keys=True)


def today(now=None):return datetime.fromtimestamp(time.time() if now is None else now,timezone(timedelta(hours=8))).date().isoformat()


def migrate():
    with db.db() as c:
        exists=c.execute("SELECT 1 FROM sqlite_master WHERE name='training_schema'").fetchone()
    path=Path(db.DB_PATH)
    if not exists and path.exists():
        backup=path.with_name(path.name+'.before-training-v1.bak')
        if not backup.exists():
            with sqlite3.connect(db.DB_PATH) as source,sqlite3.connect(str(backup)) as target:source.backup(target)
    with db.db() as c:
        c.executescript(SCHEMA)
        c.execute("INSERT OR IGNORE INTO training_schema VALUES(1,?)",(time.time(),))
        c.execute("UPDATE training_session SET status='abandoned',finished_at=?,error_types=json_insert(error_types,'$[#]','interrupted') WHERE status='active'",(time.time(),))
    if not exists:
        for a in db.query("SELECT * FROM attempt ORDER BY created_at,id"):
            record_legacy(a['learner_id'],a['id'],a['puzzle_id'],bool(a['correct']),a['ms'],a['created_at'])


def _validate_puzzle(puzzle):
    board=chess.Board(puzzle['fen'])
    if not board.is_valid():raise ValueError('练习局面非法')
    if puzzle.get('pre'):board.push_uci(puzzle['pre'])
    solution=puzzle.get('solution',[])
    if not solution or len(solution)>100 or board.is_game_over():raise ValueError('练习缺少有效解答')
    for uci in solution:
        move=board.parse_uci(uci)
        if not move:raise ValueError('练习不允许空着')
        board.push(move)
    if len(solution)==1 and 'mateIn1' in puzzle['themes'] and board.is_checkmate():puzzle['accept_any_mate_in_one']=True
    return puzzle


def exercise(learner_id,key):
    if not isinstance(key,str) or len(key)>150:raise ValueError('练习标识非法')
    if key.startswith('lichess:'):
        puzzle=puzzles.by_id(key[8:])
        if not puzzle:raise ValueError('本地题库没有这道题')
        puzzle.update(training_key=key,origin={'kind':'lichess','id':puzzle['id']},verified=True)
    elif key.startswith('personal:'):
        row=db.one("SELECT p.puzzle FROM training_personal p JOIN personal_position q ON q.id=p.position_id WHERE p.id=? AND p.learner_id=? AND p.active=1",(key[9:],learner_id))
        if not row:raise ValueError('个人复习题已失效或不属于当前档案')
        puzzle=json.loads(row['puzzle'])
    else:raise ValueError('未知练习来源')
    return _validate_puzzle(puzzle)


def _public(puzzle,reason=None):
    return {**puzzle,'recommendation':reason or {}}


def refresh_personal(learner_id):
    """Only verified missed mate-in-one positions become automatic personal tasks."""
    rows=db.query("SELECT p.*,g.review_id,g.analysis FROM personal_position p JOIN personal_game g ON g.id=p.game_id WHERE g.learner_id=?",(learner_id,))
    items=[]
    for row in rows:
        e=json.loads(row['evidence'])
        findings=[f for f in e.get('findings',[]) if f.get('motif')=='missed_mate']
        if not findings or not e.get('is_player') or not json.loads(row['analysis'] or '{}').get('engine',{}).get('used'):continue
        first=(e.get('best') or {}).get('uci')
        try:
            board=chess.Board(row['fen']);board.push_uci(first)
            if not board.is_checkmate():continue
        except (ValueError,TypeError):continue
        identifier=hashlib.sha256((learner_id+row['id']).encode()).hexdigest()[:24]
        puzzle={'id':'personal-'+identifier,'training_key':'personal:'+identifier,'fen':row['fen'],'pre':None,
                'solution':[first],'themes':['mateIn1','mate'],'rating':None,'verified':True,'accept_any_mate_in_one':True,
                'origin':{'kind':'personal','position_id':row['id'],'review_id':row['review_id'],'ply':row['ply']+1,
                          'evidence':findings,'validation':'legal_mate_in_one'}}
        items.append((identifier,row['id'],puzzle))
    with db.db() as c:
        c.execute("UPDATE training_personal SET active=0 WHERE learner_id=?",(learner_id,))
        for identifier,position_id,puzzle in items:
            c.execute("INSERT INTO training_personal VALUES(?,?,?,?,1,?) ON CONFLICT(learner_id,position_id) DO UPDATE SET puzzle=excluded.puzzle,active=1,updated_at=excluded.updated_at",
                      (identifier,learner_id,position_id,encode(puzzle),time.time()))
    return len(items)


def _themes(learner_id,review_id=None):
    from . import personal
    profile=personal.profile(learner_id);themes={};refs=[]
    if review_id is not None:
        saved=db.saved_review(learner_id,review_id)
        if not saved:raise ValueError('复盘不存在')
        for f in saved['res'].get('findings',[]):
            for theme in puzzles.themes_for_kps([f['kp_id']]):themes[theme]=themes.get(theme,0)+4
            refs.append({'review_id':review_id,'ply':f['ply'],'motif':f['motif'],'themes':puzzles.themes_for_kps([f['kp_id']]),'scope':'this_game_not_long_term_weakness'})
    counted=set()
    for metric in profile['metrics']:
        if metric['status']!='candidate':continue
        if metric['name'] in ('opening','middlegame','endgame'):themes[metric['name']]=themes.get(metric['name'],0)+1
        for e in metric['evidence']:
            for finding in e['findings']:
                key=(e['position_id'],finding.get('motif'),finding.get('kp_id'))
                if key in counted:continue
                counted.add(key)
                for theme in puzzles.themes_for_kps([finding['kp_id']]):themes[theme]=themes.get(theme,0)+2
            ref_themes={metric['name']} if metric['name'] in ('opening','middlegame','endgame') else set()
            ref_themes.update(t for f in e['findings'] for t in puzzles.themes_for_kps([f['kp_id']]))
            refs.append({'position_id':e['position_id'],'metric':metric['name'],'confidence':metric['confidence'],'themes':sorted(ref_themes)})
    recent=db.query("SELECT puzzle,correct FROM training_session WHERE learner_id=? AND status IN ('completed','failed') ORDER BY finished_at DESC LIMIT 30",(learner_id,))
    for r in recent:
        if not r['correct']:
            for theme in json.loads(r['puzzle']).get('themes',[]):themes[theme]=themes.get(theme,0)+1
    return themes,refs


def summary(learner_id):
    rows=db.query("SELECT id,puzzle_key,puzzle,status,correct,ms,errors,hints,error_types,started_at,finished_at FROM training_session WHERE learner_id=? ORDER BY started_at DESC",(learner_id,))
    finished=[r for r in rows if r['status'] in ('completed','failed','legacy')]
    verified=[r for r in finished if r['status']!='legacy']
    recent=verified[:20];by_theme={};types={}
    for r in finished:
        for key in json.loads(r['error_types']):types[key]=types.get(key,0)+1
        for theme in json.loads(r['puzzle']).get('themes',[]):
            stats=by_theme.setdefault(theme,{'attempts':0,'correct':0,'ms':0})
            stats['attempts']+=1;stats['correct']+=bool(r['correct']);stats['ms']+=r['ms'] or 0
    return {'attempts':len(finished),'unique_puzzles':len({r['puzzle_key'] for r in finished}),
            'unassisted_correct':sum(bool(r['correct']) for r in verified),'verified_attempts':len(verified),'legacy_attempts':len(finished)-len(verified),
            'recent_samples':len(recent),'recent_unique_puzzles':len({r['puzzle_key'] for r in recent}),'recent_accuracy':sum(bool(r['correct']) for r in recent)/len(recent) if recent else None,
            'error_types':types,'by_theme':by_theme,'updated_at':max((r['finished_at'] or 0 for r in rows),default=0),
            'limitations':['首次无错且未用提示才计为独立完成。','题目难度不是用户棋力；练习表现与实战证据分开统计。']}


def recommendations(learner_id,*,themes=None,rating_min=None,rating_max=None,mode='mixed',limit=8,review_id=None):
    if mode not in ('mixed','due','wrong','personal'):raise ValueError('推荐模式非法')
    if type(limit)is not int or not 1<=limit<=30:raise ValueError('题目数量须为1–30')
    known={r['theme'] for r in db.query('SELECT DISTINCT theme FROM puzzle_theme')}|{'mate','mateIn1'}
    if themes and (len(themes)>10 or not set(themes)<=known):raise ValueError('主题不在本地题库中')
    priorities,refs=_themes(learner_id,review_id)
    level=(db.one('SELECT level FROM learner WHERE id=?',(learner_id,)) or {'level':1})['level']
    low,high=puzzles.band_for_level(level);stats=summary(learner_id)
    adjustment=0
    if stats['recent_unique_puzzles']>=5:
        adjustment=100 if stats['recent_accuracy']>=.8 else -100 if stats['recent_accuracy']<=.4 else 0
    low=max(400,low+adjustment);high=min(3000,high+adjustment)
    low=low if rating_min is None else rating_min;high=high if rating_max is None else rating_max
    if not 0<=low<=high<=4000:raise ValueError('难度范围非法')
    filters=set(themes or []);now=time.time();items=[];seen=set()
    reviews={r['puzzle_key']:dict(r) for r in db.query('SELECT * FROM training_review WHERE learner_id=?',(learner_id,))}
    def add(key,puzzle,source):
        if key in seen:return
        if filters and not filters.intersection(puzzle['themes']):return
        if puzzle.get('rating') is not None and not low<=puzzle['rating']<=high:return
        if puzzle.get('rating') is None and (rating_min is not None or rating_max is not None):return
        schedule=reviews.get(key)
        if schedule and schedule['state']=='archived':return
        if mode=='mixed' and schedule and schedule['due_at']>now:return
        due=bool(schedule and schedule['due_at']<=now and schedule['state']!='archived')
        wrong=bool(schedule and schedule['lapses']>0 and schedule['state']!='mastered')
        if mode=='due' and not due:return
        if mode=='wrong' and not wrong:return
        if mode=='personal' and source!='personal':return
        if review_id is not None and source=='personal' and puzzle['origin']['review_id']!=review_id:return
        topic_score=sum(priorities.get(t,0) for t in puzzle['themes'])
        score=20*due+8*wrong+min(12,topic_score)+(5 if source=='personal' else 0)
        reason={'score':score,'due':due,'wrong':wrong,'topic_evidence_weight':topic_score,'source':source,
                'evidence_refs':[r for r in refs if set(r.get('themes',[])).intersection(puzzle['themes'])][:10],
                'difficulty_policy':'explicit' if rating_min is not None or rating_max is not None else 'level_plus_observed_practice',
                'specific_tactical_evidence':bool(topic_score),'explanation':'到期复习' if due else '个人已验证漏杀' if source=='personal' else '匹配主题证据' if topic_score else '用户指定主题（不声称与本盘失误同类）' if filters else '基础混合练习（无足够主题证据）'}
        seen.add(key);items.append(_public(puzzle,reason))
    for key,schedule in reviews.items():
        if mode=='mixed' and schedule['due_at']>now:continue
        try:add(key,exercise(learner_id,key),'personal' if key.startswith('personal:') else 'lichess')
        except ValueError:pass
    if mode in ('mixed','personal'):
        for row in db.query('SELECT id,puzzle FROM training_personal WHERE learner_id=? AND active=1 ORDER BY id',(learner_id,)):
            try:add('personal:'+row['id'],exercise(learner_id,'personal:'+row['id']),'personal')
            except ValueError:pass
    if mode=='mixed':
        # Narrow SQL by themes/rating before scoring; never scan the entire puzzle payload.
        requested=sorted(filters) or sorted(priorities,key=lambda x:(-priorities[x],x))[:8]
        params=[low,high];clause=''
        if requested:
            clause=' AND EXISTS(SELECT 1 FROM puzzle_theme t WHERE t.puzzle_id=p.id AND t.theme IN ('+','.join('?' for _ in requested)+'))';params.extend(requested)
        rows=db.query('SELECT p.* FROM puzzle p WHERE p.rating BETWEEN ? AND ?'+clause+' ORDER BY ABS(p.rating-?),p.popularity DESC,p.id LIMIT 240',(*params,(low+high)//2))
        for row in rows:
            key='lichess:'+row['id']
            schedule=reviews.get(key)
            if schedule and schedule['due_at']>now:continue
            p=puzzles.to_client(row);p.update(training_key=key,origin={'kind':'lichess','id':p['id']},verified=True)
            add(key,p,'lichess')
    items.sort(key=lambda p:(-p['recommendation']['score'],p['training_key']))
    return {'items':items[:limit],'themes':dict(sorted(priorities.items(),key=lambda x:-x[1])),
            'rating_band':[low,high],'practice_adjustment':adjustment,'profile_evidence':refs[:30],
            'mode':mode,'empty_reason':None if items else '没有同时符合主题、难度、来源和复习条件的本地题目；未自动放宽筛选。'}


def _schedule(c,lid,key,correct,session_id,now):
    row=c.execute('SELECT * FROM training_review WHERE learner_id=? AND puzzle_key=?',(lid,key)).fetchone()
    streak=(row['streak'] if row else 0)+1 if correct else 0
    lapses=(row['lapses'] if row else 0)+(0 if correct else 1)
    interval=min(60,2**min(streak-1,6)) if correct else 10/1440
    state='mastered' if correct and streak>=3 else 'review' if correct else 'learning'
    c.execute('INSERT INTO training_review VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(learner_id,puzzle_key) DO UPDATE SET due_at=excluded.due_at,interval_days=excluded.interval_days,streak=excluded.streak,lapses=excluded.lapses,state=excluded.state,last_session=excluded.last_session',
              (lid,key,now+interval*DAY,interval,streak,lapses,state,session_id))


def record_legacy(lid,attempt_id,puzzle_id,correct,ms,created_at=None):
    now=created_at or time.time();key='lichess:'+puzzle_id
    puzzle=puzzles.by_id(puzzle_id) or {'id':puzzle_id,'themes':[],'rating':None}
    puzzle.update(training_key=key,origin={'kind':'legacy_client_report'},verified=False)
    sid='legacy-'+str(attempt_id)
    with db.db() as c:
        if c.execute('SELECT 1 FROM training_session WHERE id=?',(sid,)).fetchone():return
        c.execute('INSERT INTO training_session VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (sid,lid,key,encode(puzzle),'legacy',0,0 if correct else 1,0,now,now,ms,int(correct),encode([] if correct else ['legacy_unknown_error']),attempt_id,None,None))
        _schedule(c,lid,key,correct,sid,now)


def plan(learner_id):
    row=db.one("SELECT * FROM training_plan WHERE learner_id=? AND status='active'",(learner_id,))
    if not row:return {'plan':None,'tasks':[],'revision':0,'progress':{'completed':0,'target':0},'summary':summary(learner_id)}
    tasks=[dict(r) for r in db.query('SELECT * FROM training_task WHERE plan_id=? ORDER BY day,id',(row['id'],))]
    for task in tasks:
        attempts=db.query('SELECT id,puzzle_key,puzzle,status,errors,hints,correct,started_at FROM training_session WHERE task_id=? AND learner_id=? ORDER BY started_at DESC',(task['id'],learner_id))
        task['attempts']=[{**dict(a),'puzzle':json.loads(a['puzzle'])} for a in attempts]
    return {'plan':{**dict(row),'config':json.loads(row['config'])},'tasks':tasks,'revision':row['revision'],
            'progress':{'completed':sum(t['completed'] for t in tasks),'target':sum(t['target'] for t in tasks),
                        'carried_completed':db.one('SELECT COUNT(*) n FROM training_credit c JOIN training_session s ON s.id=c.session_id WHERE c.plan_id=? AND s.started_at<?',(row['id'],row['created_at']))['n']},'summary':summary(learner_id)}


def proposal(learner_id,*,goal=None,daily_count=None,days=None,themes=None,rating_min=None,rating_max=None):
    current=plan(learner_id);old=current['plan']['config'] if current['plan'] else {}
    rec=recommendations(learner_id,themes=themes,rating_min=rating_min,rating_max=rating_max,limit=3)
    selected=themes if themes is not None else list(rec['themes'])[:3] or old.get('themes',[])
    available={r['theme'] for r in db.query('SELECT DISTINCT theme FROM puzzle_theme')}|{'mateIn1','mate'}
    selected=[t for t in selected if t in available]
    config={'goal':goal if goal is not None else old.get('goal','针对薄弱主题，完成少量独立解题并复查实战证据'),
            'daily_count':daily_count if daily_count is not None else old.get('daily_count',5),
            'days':days if days is not None else old.get('days',7),'themes':selected,
            'rating_min':rec['rating_band'][0],'rating_max':rec['rating_band'][1]}
    validate_config(config)
    return {'config':config,'base_revision':current['revision'],'requires_confirmation':True,
            'reason':{'theme_evidence':rec['profile_evidence'],'practice_adjustment':rec['practice_adjustment'],
                      'summary':rec['empty_reason'] or '按已验证的复盘主题、到期错题和近期独立完成率建议；不是棋力评级。'},
            'preserves_completed_history':True}


def validate_config(config):
    if set(config)!={'goal','daily_count','days','themes','rating_min','rating_max'}:raise ValueError('计划字段不合法')
    if not isinstance(config['goal'],str) or not 1<=len(config['goal'].strip())<=500:raise ValueError('训练目标须为1–500字符')
    if type(config['daily_count'])is not int or not 1<=config['daily_count']<=30:raise ValueError('每日目标须为1–30题')
    if type(config['days'])is not int or not 1<=config['days']<=28:raise ValueError('计划须为1–28天')
    if not isinstance(config['themes'],list) or len(config['themes'])>10 or any(not isinstance(t,str) for t in config['themes']):raise ValueError('训练主题不合法')
    if any(type(config[k])is not int for k in ('rating_min','rating_max')) or not 0<=config['rating_min']<=config['rating_max']<=4000:raise ValueError('难度范围不合法')
    known={r['theme'] for r in db.query('SELECT DISTINCT theme FROM puzzle_theme')}|{'mateIn1','mate'}
    if not set(config['themes'])<=known:raise ValueError('计划主题不在本地题库中')


def apply_plan(learner_id,config,base_revision):
    validate_config(config);now=time.time();plan_id=uuid.uuid4().hex
    with db.db() as c:
        c.execute('BEGIN IMMEDIATE')
        old=c.execute("SELECT * FROM training_plan WHERE learner_id=? AND status='active'",(learner_id,)).fetchone()
        revision=old['revision'] if old else 0
        if revision!=base_revision:raise ValueError('计划已变化，请刷新后重新确认')
        c.execute("UPDATE training_plan SET status='superseded',updated_at=? WHERE learner_id=? AND status='active'",(now,learner_id))
        c.execute('INSERT INTO training_plan VALUES(?,?,?,?,?,?,?,?)',(plan_id,learner_id,revision+1,'active',config['goal'].strip(),encode(config),now,now))
        start=datetime.fromisoformat(today()).date()
        for day in range(config['days']):
            theme=config['themes'][day%len(config['themes'])] if config['themes'] else None
            c.execute('INSERT INTO training_task VALUES(?,?,?,?,?,?,?)',(uuid.uuid4().hex,plan_id,(start+timedelta(days=day)).isoformat(),theme,config['daily_count'],0,'pending'))
        # An adjustment must not erase today's compatible, already-earned progress.
        # Credits reference the original sessions; no attempts or profile samples are duplicated.
        if old:
            credits=c.execute('SELECT s.*,t.day FROM training_credit r JOIN training_session s ON s.id=r.session_id JOIN training_task t ON t.id=r.task_id WHERE r.plan_id=? ORDER BY s.finished_at,s.id',(old['id'],)).fetchall()
            for credit in credits:
                puzzle=json.loads(credit['puzzle'])
                if puzzle.get('rating') is not None and not config['rating_min']<=puzzle['rating']<=config['rating_max']:continue
                candidates=c.execute("SELECT * FROM training_task WHERE plan_id=? AND day=? AND status='pending' ORDER BY id",(plan_id,today(credit['finished_at']))).fetchall()
                for task in candidates:
                    if task['theme'] and task['theme'] not in puzzle['themes']:continue
                    c.execute('INSERT OR IGNORE INTO training_credit VALUES(?,?,?,?)',(plan_id,credit['puzzle_key'],task['id'],credit['id']))
                    complete=task['completed']+1
                    c.execute('UPDATE training_task SET completed=?,status=? WHERE id=?',(complete,'completed' if complete>=task['target'] else 'pending',task['id']))
                    break
        pending=c.execute("SELECT id,payload FROM training_proposal WHERE learner_id=? AND status='pending'",(learner_id,)).fetchall()
        for item in pending:
            same=json.loads(item['payload']).get('config')==config
            c.execute('UPDATE training_proposal SET status=? WHERE id=?',('applied' if same else 'superseded',item['id']))
        c.execute('INSERT INTO training_proposal VALUES(?,?,?,?,?,?,?)',
                  (uuid.uuid4().hex,learner_id,base_revision,encode({'config':config,'plan_id':plan_id,'source':'user_confirmed','revision':revision+1}),
                   'user_confirmed_plan','applied',now))
    return plan(learner_id)


def reconcile(learner_id,reason='practice_finished'):
    refresh_personal(learner_id)
    suggested=proposal(learner_id)
    now=time.time()
    identifier=hashlib.sha256(encode([learner_id,suggested['base_revision'],suggested['config'],suggested['reason']]).encode()).hexdigest()[:24]
    with db.db() as c:
        c.execute("UPDATE training_proposal SET status='superseded' WHERE learner_id=? AND status='pending' AND id<>?",(learner_id,identifier))
        c.execute('INSERT OR IGNORE INTO training_proposal VALUES(?,?,?,?,?,?,?)',(identifier,learner_id,suggested['base_revision'],encode(suggested),reason,'pending',now))
    return suggested


def start_session(learner_id,puzzle_key,task_id=None,learning_v2=False):
    puzzle=exercise(learner_id,puzzle_key)
    if learning_v2:puzzle={**puzzle,'learning_v2':True}
    if task_id:
        task=db.one("SELECT t.*,p.config FROM training_task t JOIN training_plan p ON p.id=t.plan_id WHERE t.id=? AND p.learner_id=? AND p.status='active'",(task_id,learner_id))
        if not task or task['status']=='completed' or task['day']>today():raise ValueError('训练任务不存在、未到期或已完成')
        config=json.loads(task['config'])
        if task['theme'] and task['theme'] not in puzzle['themes']:raise ValueError('题目不符合任务主题')
        if puzzle.get('rating') is not None and not config['rating_min']<=puzzle['rating']<=config['rating_max']:raise ValueError('题目不符合任务难度')
    sid=uuid.uuid4().hex
    with db.db() as c:c.execute('INSERT INTO training_session VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (sid,learner_id,puzzle_key,encode(puzzle),'active',0,0,0,time.time(),None,None,None,'[]',None,task_id,None))
    return {'id':sid,'puzzle':puzzle,'status':'active','cursor':0}


def _credit(c,row,puzzle,now):
    p=c.execute("SELECT * FROM training_plan WHERE learner_id=? AND status='active'",(row['learner_id'],)).fetchone()
    if not p or p['created_at']>row['started_at']:return None
    config=json.loads(p['config'])
    if puzzle.get('rating') is not None and not config['rating_min']<=puzzle['rating']<=config['rating_max']:return None
    tasks=c.execute("SELECT * FROM training_task WHERE plan_id=? AND status='pending' AND day<=? ORDER BY day,id",(p['id'],today(now))).fetchall()
    for task in tasks:
        if row['task_id'] and task['id']!=row['task_id']:continue
        if task['theme'] and task['theme'] not in puzzle['themes']:continue
        added=c.execute('INSERT OR IGNORE INTO training_credit VALUES(?,?,?,?)',(p['id'],row['puzzle_key'],task['id'],row['id'])).rowcount
        if not added:return None
        completed=task['completed']+1
        c.execute('UPDATE training_task SET completed=?,status=? WHERE id=?',(completed,'completed' if completed>=task['target'] else 'pending',task['id']))
        c.execute('UPDATE training_plan SET updated_at=? WHERE id=?',(now,p['id']))
        return task['id']
    return None


def _finish(c,row,puzzle,status):
    now=time.time();clean=status=='completed' and row['errors']==0 and row['hints']==0
    types=json.loads(row['error_types']);ms=max(0,min(86_400_000,round((now-row['started_at'])*1000)))
    attempt_id=None;credit=None
    if status!='abandoned':
        kp_ids=sorted({k for t in puzzle['themes'] for k in knowledge.THEME_TO_KPS.get(t,[])})
        attempt_id=db.insert_attempt(c,row['learner_id'],puzzle['id'],clean,ms,kp_ids)
        _schedule(c,row['learner_id'],row['puzzle_key'],clean,row['id'],now)
        if clean or (status=='completed' and puzzle.get('learning_v2') and row['task_id']):
            credit=_credit(c,row,puzzle,now)
            # Multi-resource tasks reuse the verified training result, without new attempts.
            if c.execute("SELECT 1 FROM sqlite_master WHERE name='learning_resource'").fetchone():
                for resource in c.execute("SELECT id,payload FROM learning_resource WHERE learner_id=? AND kind='puzzle'",(row['learner_id'],)).fetchall():
                    if json.loads(resource['payload']).get('training_key')==row['puzzle_key']:
                        c.execute("UPDATE learning_task SET status='completed',updated_at=? WHERE learner_id=? AND resource_id=? AND status='pending'",(now,row['learner_id'],resource['id']))
    else:types.append('abandoned')
    result={'status':status,'solved':status=='completed','correct':clean,'errors':row['errors'],'hints':row['hints'],
            'error_types':sorted(set(types)),'ms':ms,'attempt_id':attempt_id,'credited_task_id':credit,'cursor':row['cursor']}
    c.execute('UPDATE training_session SET status=?,finished_at=?,ms=?,correct=?,attempt_id=?,error_types=?,result=? WHERE id=?',
              (status,now,ms,int(clean) if status!='abandoned' else None,attempt_id,encode(result['error_types']),encode(result),row['id']))
    return result


def session_action(learner_id,session_id,request_id,kind,uci=None):
    if kind not in ('move','hint','abandon','reveal') or not isinstance(request_id,str) or not 1<=len(request_id)<=100:raise ValueError('练习操作非法')
    finished=False
    with db.db() as c:
        c.execute('BEGIN IMMEDIATE')
        source=c.execute('SELECT * FROM training_session WHERE id=? AND learner_id=?',(session_id,learner_id)).fetchone()
        if not source:raise ValueError('练习会话不存在')
        previous=c.execute('SELECT response,kind,uci FROM training_answer WHERE session_id=? AND request_id=?',(session_id,request_id)).fetchone()
        if previous:
            if previous['kind']!=kind or previous['uci']!=uci:raise ValueError('重复请求标识对应不同操作')
            return json.loads(previous['response'])
        row=dict(source);puzzle=json.loads(row['puzzle'])
        if row['status']!='active':return json.loads(row['result'] or '{}')
        types=json.loads(row['error_types']);response={'status':'active','cursor':row['cursor']};correct=None
        if kind=='abandon':
            if row['errors'] or row['hints']:
                row['error_types']=encode(sorted(set(types+['abandoned'])))
                response=_finish(c,row,puzzle,'failed')
            else:response=_finish(c,row,puzzle,'abandoned')
            finished=True
        elif kind=='reveal':
            row['error_types']=encode(sorted(set(types+['viewed_solution'])))
            response=_finish(c,row,puzzle,'viewed');finished=True
        elif kind=='hint':
            row['hints']+=1;types.append('hint_used');response['hint_uci']=puzzle['solution'][row['cursor']]
        else:
            if not isinstance(uci,str) or not re.fullmatch('[a-h][1-8][a-h][1-8][qrbn]?',uci):raise ValueError('着法格式非法')
            board=chess.Board(puzzle['fen'])
            if puzzle.get('pre'):board.push_uci(puzzle['pre'])
            for move in puzzle['solution'][:row['cursor']]:board.push_uci(move)
            legal=False;mate=False
            try:
                move=board.parse_uci(uci);legal=bool(move);board.push(move);mate=board.is_checkmate()
            except ValueError:pass
            correct=legal and (uci==puzzle['solution'][row['cursor']] or (puzzle.get('accept_any_mate_in_one') and mate))
            if correct:
                row['cursor']+=1
                if row['cursor']<len(puzzle['solution']):
                    response['opponent_uci']=puzzle['solution'][row['cursor']];row['cursor']+=1
            else:
                row['errors']+=1;types.append('illegal_move' if not legal else 'missed_mate' if 'mateIn1' in puzzle['themes'] else 'wrong_move')
            response.update(move_correct=bool(correct),cursor=row['cursor'])
        row['error_types']=encode(sorted(set(types)))
        if kind not in ('abandon','reveal'):
            c.execute('UPDATE training_session SET cursor=?,errors=?,hints=?,error_types=? WHERE id=?',(row['cursor'],row['errors'],row['hints'],row['error_types'],session_id))
            if row['cursor']>=len(puzzle['solution']) or (row['errors']>=3 and not puzzle.get('learning_v2')):
                response.update(_finish(c,row,puzzle,'completed' if row['cursor']>=len(puzzle['solution']) else 'failed'));finished=True
        response.update(errors=row['errors'],hints=row['hints'])
        c.execute('INSERT INTO training_answer VALUES(?,?,?,?,?,?,?)',(session_id,request_id,kind,uci,int(correct) if correct is not None else None,time.time(),encode(response)))
    if finished:
        from . import personal
        personal.event(learner_id,'training_result',session_id,response)
        try:reconcile(learner_id)
        except (ValueError,sqlite3.Error):
            logging.getLogger(__name__).exception('Training result committed; recommendation refresh failed')
            response['recommendation_refresh']='failed_result_preserved'
    return response


def history(learner_id,limit=50):
    rows=db.query('SELECT * FROM training_session WHERE learner_id=? ORDER BY started_at DESC LIMIT ?',(learner_id,min(100,max(1,limit))))
    return [{**dict(r),'puzzle':json.loads(r['puzzle']),'error_types':json.loads(r['error_types']),'result':json.loads(r['result']) if r['result'] else None} for r in rows]


def reviews(learner_id):
    items=[]
    evidence={r['puzzle_key']:r for r in db.query('SELECT puzzle_key,MAX(started_at) AS last_practice,SUM(errors) AS error_count FROM training_session WHERE learner_id=? GROUP BY puzzle_key',(learner_id,))}
    for row in db.query('SELECT * FROM training_review WHERE learner_id=? ORDER BY due_at,puzzle_key',(learner_id,)):
        try:puzzle=exercise(learner_id,row['puzzle_key']);available=True
        except ValueError:puzzle=None;available=False
        items.append({**dict(row),**evidence.get(row['puzzle_key'],{}),'puzzle':puzzle,'available':available,'due':row['due_at']<=time.time() and row['state']!='archived'})
    return items


def set_review_state(learner_id,key,state):
    if state not in ('archived','learning'):raise ValueError('错题状态非法')
    with db.db() as c:
        n=c.execute('UPDATE training_review SET state=? WHERE learner_id=? AND puzzle_key=?',(state,learner_id,key)).rowcount
        if not n:raise ValueError('错题不存在')
    return {'updated':True}

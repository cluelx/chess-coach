"""Phase-five persistence and deterministic queries. External adapters stay optional."""
from __future__ import annotations
import hashlib
import json
import re
import sqlite3
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit
from . import db
from .coach_extensions import extensions

SCHEMA = """
CREATE TABLE IF NOT EXISTS learning_schema(version INTEGER PRIMARY KEY,applied_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS learning_job_subscription(job_id TEXT NOT NULL,conversation_id TEXT NOT NULL,PRIMARY KEY(job_id,conversation_id));
CREATE TABLE IF NOT EXISTS learning_activity(id TEXT PRIMARY KEY,learner_id TEXT NOT NULL,resource_id TEXT NOT NULL,event TEXT NOT NULL,created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS learning_deleted_tutorial(source_id TEXT PRIMARY KEY,deleted_at REAL NOT NULL,archive_path TEXT);
CREATE TABLE IF NOT EXISTS coach_conversation_meta(id TEXT PRIMARY KEY,title TEXT,summary TEXT NOT NULL DEFAULT '',updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS coach_run_event(run_id TEXT NOT NULL,seq INTEGER NOT NULL,event TEXT NOT NULL,PRIMARY KEY(run_id,seq));
CREATE TABLE IF NOT EXISTS coach_tool_result(id TEXT PRIMARY KEY,learner_id TEXT NOT NULL,payload TEXT NOT NULL,created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS learning_preferences(learner_id TEXT PRIMARY KEY,payload TEXT NOT NULL,revision INTEGER NOT NULL,status TEXT NOT NULL,updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS learning_preference_revision(learner_id TEXT NOT NULL,revision INTEGER NOT NULL,payload TEXT NOT NULL,created_at REAL NOT NULL,PRIMARY KEY(learner_id,revision));
CREATE TABLE IF NOT EXISTS learning_resource(id TEXT PRIMARY KEY,learner_id TEXT NOT NULL,kind TEXT NOT NULL,title TEXT NOT NULL,url TEXT,payload TEXT NOT NULL,created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS learning_task(id TEXT PRIMARY KEY,learner_id TEXT NOT NULL,resource_id TEXT NOT NULL,goal TEXT NOT NULL,reason TEXT NOT NULL,minutes INTEGER NOT NULL,status TEXT NOT NULL,feedback TEXT NOT NULL DEFAULT '',created_at REAL NOT NULL,updated_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS learning_task_owner ON learning_task(learner_id,status);
CREATE TABLE IF NOT EXISTS game_opening(game_id TEXT PRIMARY KEY,payload TEXT NOT NULL,version TEXT NOT NULL,updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS kb_document(id TEXT PRIMARY KEY,title TEXT NOT NULL,body TEXT NOT NULL,kind TEXT NOT NULL,source TEXT NOT NULL,metadata TEXT NOT NULL,version TEXT NOT NULL,updated_at REAL NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS kb_fts USING fts5(id UNINDEXED,title,body,tokenize='unicode61');
CREATE TABLE IF NOT EXISTS kb_import(id TEXT PRIMARY KEY,source TEXT NOT NULL,status TEXT NOT NULL,counts TEXT NOT NULL,error TEXT,updated_at REAL NOT NULL);
"""


def encode(value):return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def migrate():
    with db.db() as c:
        exists=c.execute("SELECT 1 FROM sqlite_master WHERE name='learning_schema'").fetchone()
    path=Path(db.DB_PATH)
    if not exists and path.is_file():
        backup=path.with_name(path.name+'.before-learning-v5.bak')
        if not backup.exists():
            with sqlite3.connect(str(path)) as source,sqlite3.connect(str(backup)) as target:source.backup(target)
    with db.db() as c:
        c.executescript(SCHEMA)
        c.execute('INSERT OR IGNORE INTO learning_schema VALUES(1,?)',(time.time(),))
    from . import knowledge_store
    knowledge_store.migrate()
    knowledge_store.purge_project_content()


def page(items,total,limit,offset,**extra):
    return {'status':'ok' if total else 'no_match','items':items,'total':total,'returned':len(items),
            'limit':limit,'offset':offset,'has_more':offset+len(items)<total,**extra}


def owned_conversation(lid,cid):
    if not db.one('SELECT id FROM coach_conversation WHERE id=? AND learner_id=?',(cid,lid)):
        raise ValueError('会话不存在')


def conversations(lid,limit=30,offset=0):
    rows=db.query("""SELECT c.id,c.created_at,COALESCE(NULLIF(x.title,''),(SELECT substr(content,1,80) FROM coach_message m WHERE m.conversation_id=c.id ORDER BY created_at,id LIMIT 1),'新对话') title
        FROM coach_conversation c LEFT JOIN coach_conversation_meta x ON x.id=c.id WHERE c.learner_id=? ORDER BY COALESCE(x.updated_at,c.created_at) DESC,c.id LIMIT ? OFFSET ?""",(lid,limit,offset))
    return page([dict(r) for r in rows],db.one('SELECT COUNT(*) n FROM coach_conversation WHERE learner_id=?',(lid,))['n'],limit,offset)


def append_event(run_id,event):
    with db.db() as c:
        c.execute('BEGIN IMMEDIATE')
        seq=c.execute('SELECT COALESCE(MAX(seq),0)+1 n FROM coach_run_event WHERE run_id=?',(run_id,)).fetchone()['n']
        c.execute('INSERT INTO coach_run_event VALUES(?,?,?)',(run_id,seq,encode(event)))
    return seq


def context_history(cid,max_chars=18000):
    """Keep full history on disk; bounded extract retains exact message/source IDs."""
    rows=db.query('SELECT id,role,content,context,created_at FROM coach_message WHERE conversation_id=? ORDER BY created_at DESC,id DESC LIMIT 12',(cid,))
    recent=[];used=0
    for r in rows:
        text=r['content'];remaining=max_chars-used
        if remaining<=0:break
        kept=text[:min(4000,remaining)];used+=len(kept)
        ctx=json.loads(r['context'] or '{}')
        recent.append({'message_id':r['id'],'role':r['role'],'content':kept,'shortened':len(kept)<len(text),
                       'source':{k:ctx.get(k) for k in ('review_id','ply','node_id','source_hash','route') if ctx.get(k) is not None}})
    latest=[x['id'] for x in rows[:len(recent)]]
    params=[cid,*latest]
    where=' AND id NOT IN ('+','.join('?' for _ in latest)+')' if latest else ''
    older=db.query('SELECT id,role,context,substr(content,1,160) excerpt FROM coach_message WHERE conversation_id=?'+where+' ORDER BY created_at DESC,id DESC LIMIT 20',params)
    extracts=[]
    for row in reversed(older):
        ctx=json.loads(row['context'] or '{}');extracts.append({'id':row['id'],'role':row['role'],'excerpt':row['excerpt'],
            'source':{k:ctx.get(k) for k in ('review_id','ply','node_id','source_hash','route') if ctx.get(k) is not None}})
    return {'recent':list(reversed(recent)),'earlier_extracts':extracts,
            'compression':'bounded_verbatim_extracts_full_history_available_by_message_id'}


def preferences(lid):
    row=db.one('SELECT * FROM learning_preferences WHERE learner_id=?',(lid,))
    return {'answers':json.loads(row['payload']) if row else {},'revision':row['revision'] if row else 0,
            'status':row['status'] if row else 'new','facts_origin':'user_reported_not_measured'}


def save_preferences(lid,answers,revision,status):
    with db.db() as c:
        c.execute('BEGIN IMMEDIATE')
        old=c.execute('SELECT revision FROM learning_preferences WHERE learner_id=?',(lid,)).fetchone()
        if (old['revision'] if old else 0)!=revision:raise ValueError('问卷已更新，请刷新')
        now=time.time();payload=encode(answers)
        c.execute('INSERT INTO learning_preferences VALUES(?,?,?,?,?) ON CONFLICT(learner_id) DO UPDATE SET payload=excluded.payload,revision=excluded.revision,status=excluded.status,updated_at=excluded.updated_at',(lid,payload,revision+1,status,now))
        c.execute('INSERT INTO learning_preference_revision VALUES(?,?,?,?)',(lid,revision+1,payload,now))
    return preferences(lid)


def resource(lid,kind,title,url=None,**payload):
    if url:
        parsed=urlsplit(url)
        if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError('资源链接必须是有效的 HTTP(S) 来源')
    identity=[lid,kind,url,payload.get('source_id')]
    if payload.get('segment_id') is not None or payload.get('start_s') is not None:
        identity.extend([payload.get('segment_id'),payload.get('start_s')])
    identifier=hashlib.sha256(encode(identity).encode()).hexdigest()[:32]
    data={'id':identifier,'kind':kind,'title':str(title)[:300],'url':url,**payload}
    with db.db() as c:
        c.execute('INSERT INTO learning_resource VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,payload=excluded.payload',
                  (identifier,lid,kind,data['title'],url,encode(data),time.time()))
    return data


def get_resource(lid,rid):
    row=db.one('SELECT payload FROM learning_resource WHERE id=? AND learner_id=?',(rid,lid))
    if not row:raise ValueError('资源不存在或已失效')
    return json.loads(row['payload'])


def tasks(lid):
    rows=db.query('SELECT * FROM learning_task WHERE learner_id=? ORDER BY created_at DESC LIMIT 100',(lid,))
    items=[]
    for row in rows:
        item=dict(row)
        try:item['resource']=get_resource(lid,row['resource_id']);item['available']=True
        except ValueError:item.update(resource=None,available=False)
        items.append(item)
    return {'items':items,'completion_policy':'外站资源由用户确认完成，打开链接不计为完成。'}


def add_task(lid,rid,goal,reason,minutes):
    get_resource(lid,rid)
    identifier=uuid.uuid4().hex;now=time.time()
    with db.db() as c:
        c.execute('BEGIN IMMEDIATE')
        existing=c.execute("SELECT id FROM learning_task WHERE learner_id=? AND resource_id=? AND status='pending'",(lid,rid)).fetchone()
        if existing:return {'id':existing['id'],'reused':True}
        c.execute('INSERT INTO learning_task VALUES(?,?,?,?,?,?,?,?,?,?)',(identifier,lid,rid,goal,reason,minutes,'pending','',now,now))
    return {'id':identifier,'reused':False}


def opening_summary(lid,*,color=None,opening=None,eco=None,since=None,until=None,time_control=None,limit=30,offset=0,group_by='system',opponent_rating_min=None,opponent_rating_max=None):
    # Existing per-position opening labels remain explicitly legacy until matcher integration.
    rows=db.query("""SELECT g.id,g.player,g.headers,g.updated_at,o.payload opening_payload,
        (SELECT p.opening FROM personal_position p WHERE p.game_id=g.id ORDER BY p.ply LIMIT 1) legacy_opening
        FROM personal_game g LEFT JOIN game_opening o ON o.game_id=g.id WHERE g.learner_id=?""",(lid,))
    groups={};selected={}
    for row in rows:
        h=json.loads(row['headers']);match=json.loads(row['opening_payload']) if row['opening_payload'] else {}
        name=(match.get('name') or match.get('opening_name') or '未知开局') if row['opening_payload'] else row['legacy_opening'] or '未知开局'
        family=match.get('opening_system');name_zh=match.get('opening_name_zh');family_zh=match.get('opening_system_zh')
        code=match.get('eco');date=h.get('UTCDate') or h.get('Date','');date=date.replace('.','-')
        if color and row['player']!=color:continue
        if opening:
            queries=[opening]
            if extensions.terms:queries+=extensions.terms.expand_query(opening)['search_terms']['en']
            if not any(q.casefold() in ' '.join(x for x in (name,family,name_zh,family_zh) if x).casefold() for q in queries):continue
        if eco and code!=eco:continue
        if since and (not date or '?' in date or date<since):continue
        if until and (not date or '?' in date or date>until):continue
        if time_control and h.get('TimeControl')!=time_control:continue
        try:rating=int(h.get('BlackElo' if row['player']=='white' else 'WhiteElo',''))
        except (ValueError,TypeError):rating=None
        if opponent_rating_min is not None and (rating is None or rating<opponent_rating_min):continue
        if opponent_rating_max is not None and (rating is None or rating>opponent_rating_max):continue
        label=(family or name) if group_by=='system' else code or '未知ECO' if group_by=='eco' else name
        key=(label,None if group_by=='system' else code,row['player'])
        g=groups.setdefault(key,{'opening':label,'opening_zh':(family_zh or name_zh) if group_by=='system' else name_zh,'eco':code if group_by!='system' else None,'group_by':group_by,'color':row['player'],'games':0,'wins':0,'draws':0,'losses':0,'unknown_results':0,
            'analysed_games':set(),'error_games':set(),'analysis_versions':{},'loss_samples':0,'loss_sum':0,'error_moves':0,'evidence':[],
            'last_played':None,'recognition':'eco_terminal_position' if match else 'legacy_teaching_prefix','recognition_status':match.get('status'),'game_ids':[],
            'rating_sum':0,'rating_samples':0,'broad_opening_games':0,'matched_depth_min':None,'matched_depth_max':None})
        selected[row['id']]=g;g['games']+=1;g['game_ids'].append(row['id'])
        if rating is not None:g['rating_sum']+=rating;g['rating_samples']+=1
        if match.get('specificity')=='broad_opening_only':g['broad_opening_games']+=1
        depth=match.get('matched_ply')
        if depth is not None:
            g['matched_depth_min']=min(depth,g['matched_depth_min']) if g['matched_depth_min'] is not None else depth
            g['matched_depth_max']=max(depth,g['matched_depth_max']) if g['matched_depth_max'] is not None else depth
        if date and '?' not in date:g['last_played']=max(date,g['last_played'] or date)
        result=h.get('Result','*');win='1-0' if row['player']=='white' else '0-1'
        g['draws' if result=='1/2-1/2' else 'wins' if result==win else 'losses' if result in ('1-0','0-1') else 'unknown_results']+=1
    for row in db.query("SELECT p.id,p.game_id,p.ply,p.evidence,g.analysis_version FROM personal_position p JOIN personal_game g ON g.id=p.game_id WHERE g.learner_id=? AND p.phase='opening'",(lid,)):
        g=selected.get(row['game_id'])
        if g is None:continue
        e=json.loads(row['evidence'])
        if e.get('is_player') is not True or not isinstance(e.get('loss_cp'),(int,float)):continue
        g['analysed_games'].add(row['game_id']);g['loss_samples']+=1;g['loss_sum']+=e['loss_cp']
        version=row['analysis_version'] or 'legacy_unknown'
        g['analysis_versions'][version]=g['analysis_versions'].get(version,0)+1
        if e.get('classification') in ('mistake','blunder') or e['loss_cp']>=120:
            g['error_moves']+=1
            g['error_games'].add(row['game_id'])
            g['evidence'].append({'position_id':row['id'],'game_id':row['game_id'],'ply':row['ply']+1,'loss_cp':e['loss_cp'],'analysis_version':row['analysis_version']})
    total_games=sum(x['games'] for x in groups.values());out=[]
    for g in groups.values():
        n=g['wins']+g['draws']+g['losses'];samples=g['loss_samples'];analysed=len(g.pop('analysed_games'));loss=g.pop('loss_sum')
        affected=len(g.pop('error_games'))
        g['opponent_rating_mean']=g.pop('rating_sum')/g['rating_samples'] if g['rating_samples'] else None
        g.pop('rating_sum',None)
        g.update(analysed_games=analysed,result_samples=n,score_rate=(g['wins']+.5*g['draws'])/n if n else None,
                 win_rate=g['wins']/n if n else None,frequency=g['games']/total_games if total_games else 0,
                 draw_rate=g['draws']/n if n else None,loss_rate=g['losses']/n if n else None,
                 mean_loss_cp=loss/samples if samples else None,analysis_coverage=analysed/g['games'],
                 affected_games=affected,mixed_analysis_versions=len(g['analysis_versions'])>1,
                 weakness_status='candidate' if affected>=3 else 'insufficient_evidence',
                 evidence_total=len(g['evidence']),game_ids_total=len(g['game_ids']))
        g['evidence']=sorted(g['evidence'],key=lambda x:-x['loss_cp'])[:2];g['game_ids']=g['game_ids'][:3];out.append(g)
    out.sort(key=lambda x:(-x['games'],x['opening'],x['color']))
    return page(out[offset:offset+limit],len(out),limit,offset,total_games=total_games,
                metric_scope='现有阶段划分：非残局且 fullmove_number<=12；只统计用户着，非开局库结束位置。不同分析版本尚未校准，平均损失仅作观察。',
                limitations=['开局样例库不是完整理论库；歧义、短棋谱和非标准初始局面不强行归类。','比赛结果和开局阶段表现分开解释；样本不足不能排序断言最弱。'])


def evidence(lid,*,phase=None,game_id=None,limit=10,offset=0,position_id=None):
    if position_id:
        row=db.one('SELECT p.* FROM personal_position p JOIN personal_game g ON g.id=p.game_id WHERE p.id=? AND g.learner_id=?',(position_id,lid))
        if not row:return page([],0,limit,offset)
        return {'status':'ok',**{k:row[k] for k in ('id','game_id','ply','fen','phase','opening')},'evidence':json.loads(row['evidence'])}
    where='g.learner_id=?';args=[lid]
    if phase:where+=' AND p.phase=?';args.append(phase)
    if game_id:where+=' AND g.id=?';args.append(game_id)
    where+=" AND json_extract(p.evidence,'$.is_player')=1 AND json_extract(p.evidence,'$.loss_cp') IS NOT NULL"
    total=db.one('SELECT COUNT(*) n FROM personal_position p JOIN personal_game g ON g.id=p.game_id WHERE '+where,args)['n']
    rows=db.query('SELECT p.id,p.game_id,p.ply,p.fen,p.phase,p.opening,p.evidence FROM personal_position p JOIN personal_game g ON g.id=p.game_id WHERE '+where+' ORDER BY CAST(json_extract(p.evidence,\'$.loss_cp\') AS REAL) DESC,p.id LIMIT ? OFFSET ?',(*args,limit,offset))
    items=[]
    for r in rows:
        e=json.loads(r['evidence']);findings=e.get('findings',[])
        compact=[{k:f[k] for k in ('motif','kp_id','ply','severity','classification','confidence') if k in f} for f in findings[:5]]
        items.append({k:r[k] for k in ('id','game_id','ply','fen','phase','opening')}|{'loss_cp':e.get('loss_cp'),'classification':e.get('classification'),
            'findings':compact,'findings_total':len(findings),'detail_position_id':r['id']})
    return page(items,total,limit,offset)


def category_stats(lid):
    rows=db.query("""SELECT p.phase,COUNT(*) samples,COUNT(DISTINCT p.game_id) games,
        AVG(CAST(json_extract(p.evidence,'$.loss_cp') AS REAL)) mean_loss_cp,
        SUM(CASE WHEN CAST(json_extract(p.evidence,'$.loss_cp') AS REAL)>=120 THEN 1 ELSE 0 END) error_moves
        FROM personal_position p JOIN personal_game g ON g.id=p.game_id WHERE g.learner_id=?
        AND json_extract(p.evidence,'$.is_player')=1 AND json_extract(p.evidence,'$.loss_cp') IS NOT NULL GROUP BY p.phase""",(lid,))
    return {'items':[dict(r) for r in rows],'scope':'all_saved_analyses_player_only','limitations':['跨分析版本统计为描述性观察；不是能力评级。']}


def update_game_opening(conn,game_id,pgn):
    """Called only after an explicitly installed adapter; no alternate matcher here."""
    if extensions.openings is None:return {'status':'not_integrated'}
    result=extensions.openings.identify(pgn)
    if not isinstance(result,dict) or not result.get('status'):raise ValueError('开局适配器返回协议不合法')
    version=str(result.get('version') or result.get('recognition_version') or 'adapter-unspecified')
    conn.execute('INSERT INTO game_opening VALUES(?,?,?,?) ON CONFLICT(game_id) DO UPDATE SET payload=excluded.payload,version=excluded.version,updated_at=excluded.updated_at',
                 (game_id,encode(result),version,time.time()))
    conn.execute('UPDATE personal_position SET opening=? WHERE game_id=?',(result.get('name') or '未知开局',game_id))
    return result


def backfill_openings(lid,after='',limit=100):
    if extensions.openings is None:return {'status':'not_integrated','updated':0,'message':'等待外部开局识别模块；未运行引擎。'}
    rows=db.query('SELECT id,pgn FROM personal_game WHERE learner_id=? AND id>? ORDER BY id LIMIT ?',(lid,after,limit))
    errors=[];updated=0
    for row in rows:
        try:
            with db.db() as c:update_game_opening(c,row['id'],row['pgn'])
            updated+=1
        except (ValueError,TypeError,KeyError) as exc:errors.append({'game_id':row['id'],'error':str(exc)[:300]})
    return {'status':'ok','updated':updated,'errors':errors,'next_cursor':rows[-1]['id'] if rows else after,'has_more':len(rows)==limit,'engine_analysis_started':False}


def kb_search(query,limit=5,offset=0,expansion=None):
    # FTS syntax is generated from lexical tokens, never accept raw MATCH expressions.
    from .learning_adapters import fts_rows
    rows_sql,args=fts_rows('kb_fts',query,expansion)
    total=db.one('SELECT COUNT(*) n FROM kb_fts WHERE rowid IN ('+rows_sql+')',args)['n']
    rows=db.query("""SELECT d.id,d.title,d.kind,d.source,d.metadata,snippet(kb_fts,2,'','', ' … ',40) excerpt
        FROM kb_fts JOIN kb_document d ON d.id=kb_fts.id WHERE kb_fts.rowid IN ("""+rows_sql+") ORDER BY d.id LIMIT ? OFFSET ?",(*args,limit,offset))
    return page([{**dict(r),'metadata':json.loads(r['metadata'])} for r in rows],total,limit,offset)

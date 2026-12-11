"""Incremental normalized knowledge import. Collection auditing belongs to task one."""
import hashlib
import io
import json
import time
from contextlib import nullcontext
import chess
import chess.pgn
from fastapi import HTTPException
from . import db,learning_system as store

KINDS={'article','book','qa','praxis','annotated_game'}


def migrate():
    with db.db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS kb_position(document_id TEXT NOT NULL,position_key TEXT NOT NULL,ply INTEGER NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(document_id,position_key,ply));
        CREATE INDEX IF NOT EXISTS kb_position_key ON kb_position(position_key);
        CREATE TABLE IF NOT EXISTS kb_structured(document_id TEXT PRIMARY KEY,payload TEXT NOT NULL);
        ''')


def import_record(record,conn=None):
    kind=record['kind']
    if kind not in KINDS:raise ValueError('未知知识类型；开局和题库应使用专用模块')
    source=record['source'];meta=dict(record.get('metadata') or {})
    if source.startswith('local:knowledge/') or meta.get('quality')=='project_authored':
        return {'id':None,'status':'excluded_project_content'}
    if not source or not record.get('title'):raise ValueError('缺少来源或标题')
    # Permission is explicit input from source review, never inferred from a filename.
    allowed=meta.get('usage')=='index_and_display' and meta.get('license') and meta.get('attribution')
    body=record.get('body','') if allowed else ''
    if not isinstance(body,str) or len(body)>200000:raise ValueError('单条正文不合法或过长，请按章节分块')
    meta['status']='ready' if allowed else 'metadata_only_needs_review'
    identifier=hashlib.sha256(store.encode([source,record.get('source_id'),kind]).encode()).hexdigest()[:32]
    version=hashlib.sha256(store.encode([record,meta]).encode()).hexdigest()
    old=conn.execute('SELECT version FROM kb_document WHERE id=?',(identifier,)).fetchone() if conn is not None else db.one('SELECT version FROM kb_document WHERE id=?',(identifier,))
    if old and old['version']==version:return {'id':identifier,'status':'unchanged'}
    structured=record.get('structured') or {};positions=[]
    if allowed:
        if structured.get('fen'):
            b=chess.Board(structured['fen'])
            if not b.is_valid():raise ValueError('非法知识局面')
            positions.append((' '.join(b.fen().split()[:4]),0,{'fen':b.fen()}))
        if structured.get('pgn'):
            from .analysis_board import SessionIn,create_session
            try:session=create_session(SessionIn(type='pgn',pgn=structured['pgn']))
            except HTTPException as exc:raise ValueError(str(exc.detail)) from exc
            for node in session['nodes'].values():
                if node.get('fen'):positions.append((' '.join(node['fen'].split()[:4]),node.get('ply',0),{'node_id':node['id'],'fen':node['fen']}))
    with (nullcontext(conn) if conn is not None else db.db()) as c:
        old=c.execute('SELECT version FROM kb_document WHERE id=?',(identifier,)).fetchone()
        if old and old['version']==version:return {'id':identifier,'status':'unchanged'}
        c.execute('INSERT INTO kb_document VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,body=excluded.body,metadata=excluded.metadata,version=excluded.version,updated_at=excluded.updated_at',
            (identifier,record['title'],body,kind,source,store.encode(meta),version,time.time()))
        c.execute('DELETE FROM kb_fts WHERE id=?',(identifier,))
        if allowed:c.execute('INSERT INTO kb_fts VALUES(?,?,?)',(identifier,record['title'],body))
        c.execute('DELETE FROM kb_position WHERE document_id=?',(identifier,))
        for key,ply,payload in positions:c.execute('INSERT OR IGNORE INTO kb_position VALUES(?,?,?,?)',(identifier,key,ply,store.encode(payload)))
        c.execute('INSERT INTO kb_structured VALUES(?,?) ON CONFLICT(document_id) DO UPDATE SET payload=excluded.payload',(identifier,store.encode(structured if allowed else {})))
    return {'id':identifier,'status':('updated' if old else 'imported') if allowed else 'metadata_only'}


def search_structured(*,fen=None,kind=None,motif=None,limit=5,offset=0):
    args=[];where="json_extract(d.metadata,'$.status')='ready'"
    if kind:where+=' AND d.kind=?';args.append(kind)
    if motif:where+=" AND json_extract(s.payload,'$.rules.motif')=?";args.append(motif)
    if fen:
        board=chess.Board(fen)
        if not board.is_valid():raise ValueError('检索局面非法')
        where+=' AND EXISTS(SELECT 1 FROM kb_position p WHERE p.document_id=d.id AND p.position_key=?)'
        args.append(' '.join(board.fen().split()[:4]))
    total=db.one('SELECT COUNT(*) n FROM kb_document d JOIN kb_structured s ON s.document_id=d.id WHERE '+where,args)['n']
    rows=db.query('SELECT d.id,d.title,d.kind,d.source,d.metadata,substr(d.body,1,1000) excerpt FROM kb_document d JOIN kb_structured s ON s.document_id=d.id WHERE '+where+' ORDER BY d.id LIMIT ? OFFSET ?',(*args,limit,offset))
    return store.page([{**dict(r),'metadata':json.loads(r['metadata'])} for r in rows],total,limit,offset,position_match='exact_legal_position_key' if fen else None)


def seed_local():
    return {'status':'disabled_by_user','message':'项目原创课程保留，但不作为知识库资料导入。'}


def purge_project_content():
    rows=db.query("SELECT id FROM kb_document WHERE source LIKE 'local:knowledge/%' OR json_extract(metadata,'$.quality')='project_authored'")
    if not rows:return {'removed':0}
    from pathlib import Path
    import sqlite3
    path=Path(db.DB_PATH);backup=path.with_name(path.name+'.before-exclude-project-knowledge.bak')
    if path.is_file() and not backup.exists():
        with sqlite3.connect(str(path)) as source,sqlite3.connect(str(backup)) as target:source.backup(target)
    ids={row['id'] for row in rows}
    with db.db() as c:
        for row in c.execute("SELECT id,payload FROM learning_resource WHERE kind='article'").fetchall():
            if json.loads(row['payload']).get('source_id') in ids:
                c.execute("UPDATE learning_task SET status='archived',updated_at=? WHERE resource_id=?",(time.time(),row['id']))
                c.execute('DELETE FROM learning_resource WHERE id=?',(row['id'],))
        for identifier in ids:
            for table,column in (('kb_fts','id'),('kb_position','document_id'),('kb_structured','document_id'),('kb_document','id')):
                c.execute(f'DELETE FROM {table} WHERE {column}=?',(identifier,))
    return {'removed':len(ids),'backup':str(backup),'courses_retained':True}


def import_jsonl(path):
    identifier=hashlib.sha256(str(path).encode()).hexdigest()[:32];counts={};errors=[]
    with db.db() as c:c.execute('INSERT OR REPLACE INTO kb_import VALUES(?,?,?,?,?,?)',(identifier,str(path),'running','{}',None,time.time()))
    with open(path,encoding='utf-8') as f:
        for line_no,line in enumerate(f,1):
            if not line.strip():continue
            try:result=import_record(json.loads(line));status=result['status']
            except (ValueError,KeyError,TypeError) as exc:
                status='failed'
                if len(errors)<100:errors.append({'line':line_no,'error':str(exc)[:300]})
            counts[status]=counts.get(status,0)+1
            if line_no%100==0:
                with db.db() as c:c.execute('UPDATE kb_import SET counts=?,updated_at=? WHERE id=?',(store.encode(counts),time.time(),identifier))
    with db.db() as c:c.execute('UPDATE kb_import SET status=?,counts=?,error=?,updated_at=? WHERE id=?',('completed_with_errors' if errors else 'completed',store.encode(counts),store.encode(errors) if errors else None,time.time(),identifier))
    return {'counts':counts,'errors':errors,'retry':'可重复执行；稳定来源ID与内容版本保证幂等，失败记录可修正后重试。'}

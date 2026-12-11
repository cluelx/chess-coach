"""Collection-to-store adapter, not an asset audit or an opening/term/tutorial indexer.

Only canonical Praxis graph records are indexed as evidence. Other sources await
their per-source attribution review; their existence is retained as metadata.
"""
import io
import json
import time
import zipfile
import sqlite3
import chess
import chess.pgn
from . import db,knowledge_store as kb,learning_system as store

PRAXIS='raw/praxis/praxis-chess-evidence-graphs/'
SOURCE='https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs'


def import_wiki_metadata(path):
    counts={}
    with zipfile.ZipFile(path) as archive,db.db() as conn:
        for entry in archive.infolist():
            if not entry.filename.startswith('raw/wiki/') or not entry.filename.endswith('.json'):continue
            with archive.open(entry) as raw:row=json.load(io.TextIOWrapper(raw,encoding='utf-8'))
            domain=entry.filename.split('/')[2];revision=(row.get('revisions') or [{}])[0]
            source='https://'+domain+'/?curid='+str(row['pageid'])
            result=kb.import_record({'kind':'article','source':source,'source_id':str(row['pageid']),'title':row['title'],
                'metadata':{'usage':'metadata_only','license':None,'attribution':None,'quality':'needs_source_review',
                    'revision_id':revision.get('revid'),'revision_time':revision.get('timestamp'),'raw_reference':entry.filename,
                    'review_reason':'页面级许可和完整署名信息未核实，正文不进入检索。'}},conn=conn)
            counts[result['status']]=counts.get(result['status'],0)+1
        conn.execute('INSERT OR REPLACE INTO kb_import VALUES(?,?,?,?,?,?)',('collection-wiki-metadata-v1',str(path),'completed',store.encode(counts),None,time.time()))
    return counts


def praxis_record(row,entry,line):
    graph=row['graph'];rules=row.get('rules') or {};header=graph['header'];fen=header['fen']
    game=chess.pgn.Game();board=chess.Board(fen)
    if not board.is_valid():raise ValueError('Praxis 局面不合法')
    game.setup(board);warnings=[]
    for key in ('played_line','best_line'):
        node=game
        try:
            for san in graph.get(key,{}).get('line_san',[]):
                move=node.board().parse_san(san)
                node=node.variation(move) if node.has_variation(move) else node.add_variation(move)
        except ValueError:warnings.append(key+': incomplete_legal_line')
    label=' / '.join(str(rules.get(k,'unknown')) for k in ('consequence','mechanism','motif'))
    structured={'fen':fen,'graph':graph,'rules':rules}
    if game.variations:structured['pgn']=str(game)
    return {'kind':'praxis','source':SOURCE,'source_id':row['id'],'title':'Praxis: '+label,
        'body':'Engine-generated evidence. '+label+'\nPlayed: '+str(graph.get('played',{}).get('san',''))+'; best: '+str(graph.get('best',{}).get('san','')),
        'metadata':{'license':'CC-BY-4.0 (dataset declaration)','attribution':'Tanmay Anand / Praxis Chess; retain dataset README and original record',
            'usage':'index_and_display','quality':'machine_generated_evidence_not_human_annotation','language':'en','raw_reference':entry+':'+str(line),
            'dataset_id':row['id'],'split':entry.rsplit('/',1)[-1].split('.')[0],'warnings':warnings,'engine':header.get('engine'),'graph_version':graph.get('version')},
        'structured':structured}


def import_collection(path,max_records=None):
    try:return _import_collection(path,max_records)
    except (OSError,zipfile.BadZipFile,sqlite3.Error) as exc:
        with db.db() as c:c.execute("UPDATE kb_import SET status='failed',error=?,updated_at=? WHERE id='collection-praxis-v1'",(str(exc)[:1000],time.time()))
        raise


def _import_collection(path,max_records=None):
    """Stream canonical records; immutable original ZIP stays untouched."""
    identifier='collection-praxis-v1';counts={};errors=[];processed=0
    with db.db() as c:c.execute('INSERT OR REPLACE INTO kb_import VALUES(?,?,?,?,?,?)',(identifier,str(path),'running','{}',None,time.time()))
    def persist(status):
        with db.db() as c:c.execute('UPDATE kb_import SET status=?,counts=?,error=?,updated_at=? WHERE id=?',(status,store.encode(counts),store.encode(errors),time.time(),identifier))
    def batch_import(batch):
        with db.db() as conn:
            for line,entry,line_no in batch:
                try:status=kb.import_record(praxis_record(json.loads(line),entry,line_no),conn=conn)['status']
                except (ValueError,KeyError,TypeError) as exc:
                    status='failed'
                    if len(errors)<100:errors.append({'entry':entry,'line':line_no,'error':str(exc)[:300]})
                counts[status]=counts.get(status,0)+1
        persist('running')
    batch=[]
    with zipfile.ZipFile(path) as archive:
        for entry in (PRAXIS+'data/graphs/train.jsonl',PRAXIS+'data/graphs/validation.jsonl',PRAXIS+'data/test/test.jsonl'):
            if entry not in archive.namelist():
                errors.append({'entry':entry,'error':'missing'});continue
            with archive.open(entry) as raw,io.TextIOWrapper(raw,encoding='utf8') as stream:
                for line_no,line in enumerate(stream,1):
                    if max_records is not None and processed>=max_records:
                        if batch:batch_import(batch);batch=[]
                        persist('partial_limit');return {'counts':counts,'errors':errors,'limited':True}
                    processed+=1
                    batch.append((line,entry,line_no))
                    if len(batch)>=100:batch_import(batch);batch=[]
        if batch:batch_import(batch)
        # These records are not declared safe to display just because they were collected.
        # R0-R3, puzzle DB and ECO are deliberately not duplicated here.
        for entry in archive.infolist():
            name=entry.filename
            if name.startswith(('raw/books/','raw/commentary/')) and name.endswith('.zip'):
                status=kb.import_record({'kind':'book' if name.startswith('raw/books/') else 'annotated_game',
                    'source':'collection:'+name,'source_id':name,'title':name.rsplit('/',1)[-1],
                    'metadata':{'usage':'metadata_only','quality':'needs_source_review','raw_reference':name}})['status']
                counts[status]=counts.get(status,0)+1
    persist('completed_with_errors' if counts.get('failed') or errors else 'completed')
    return {'counts':counts,'errors':errors,'limited':False,'not_imported':['ECO and puzzles use dedicated modules','wiki and Q&A await attribution review','R0-R3 are renderings, not extra evidence samples']}

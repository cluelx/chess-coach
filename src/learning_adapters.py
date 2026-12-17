"""Reviewed integrations promoted from the five isolated phase-five deliveries."""
from __future__ import annotations
import json
import os
from pathlib import Path
import re
import sqlite3
import logging
import zipfile
import threading
from functools import lru_cache
import io
import chess
import chess.pgn
from . import db, paths
from .coach_extensions import extensions
from .learning_modules import opening_matcher,query_expand,tutorial_index

ROOT=paths.app_root()


class Terms:
    def __init__(self):
        self.document=query_expand.load_terms()
        self.by_id={t['id']:t for t in self.document['terms']}
        self.opening_words={w.casefold() for t in self.document['terms'] if t['category']=='opening' for w in re.findall(r'[A-Za-z]{4,}',t['en'])}-{'defense','opening','variation','game','system','attack','gambit','classical','modern'}

    def expand_query(self,text):
        result=query_expand.expand_query(text,max_terms=12)
        result['keywords']=list(dict.fromkeys(result['search_terms']['zh']+result['search_terms']['en']))
        result['groups']=[]
        for match in result['matches']:
            term=self.by_id[match['term_id']]
            result['groups'].append(list(dict.fromkeys([term['zh'],term['en'],*term['aliases']['zh'],*term['aliases']['en']])))
        # A named component such as "Najdorf" must not disappear just because
        # the base family already matched and the full variation alias did not.
        for fragment in result['unrecognized']:
            for word in re.findall(r'[A-Za-z]{4,}',fragment['text']):
                if word.casefold() in self.opening_words:
                    result['groups'].append([word]);result['keywords'].append(word)
        return result

    def opening_labels(self,name):
        exact=next((t for t in self.document['terms'] if t['category']=='opening' and
                    name.casefold() in {str(t['en']).casefold(),str(t.get('links',{}).get('dataset_name','')).casefold()}),None)
        family=exact
        while family and family.get('relations',{}).get('broader'):
            family=self.by_id.get(family['relations']['broader'])
        if family is None:
            families=[t for t in self.document['terms'] if t.get('kind')=='opening_family' and
                      any(name.casefold()==n.casefold() or name.casefold().startswith(n.casefold()+':') for n in [t['en'],*t['aliases']['en']])]
            family=max(families,key=lambda t:len(t['en'])) if families else None
        return {'opening_name_zh':exact['zh'] if exact else None,
                'opening_system':family['en'] if family else None,'opening_system_zh':family['zh'] if family else None,
                'opening_system_id':family['id'] if family else None,
                'opening_system_basis':'curated_term_relationship' if family else 'unknown_no_mapping'}


def fts_expression(query,expansion=None):
    def quote(s):return '"'+s.replace('"','""')+'"'
    tokens=re.findall(r'\w+',query,flags=re.UNICODE)[:12]
    raw=' AND '.join(quote(x) for x in tokens)
    groups=(expansion or {}).get('groups',[])
    expanded=' AND '.join('('+' OR '.join(quote(x) for x in group[:12] if x)+')' for group in groups if group)
    return '('+raw+') OR ('+expanded+')' if raw and expanded else raw or expanded


def fts_rows(table,query,expansion=None):
    if table not in ('kb_fts','search_fts'):raise ValueError('Unknown search index')
    expression=fts_expression(query,expansion);parts=[];args=[]
    if expression:
        score="bm25(kb_fts,0,5,1)" if table=="kb_fts" else "bm25(search_fts)"
        parts.append(f"SELECT rowid AS rid,{score} AS relevance FROM {table} WHERE {table} MATCH ?")
        args.append(expression)
    # unicode61 does not segment Chinese. Literal substring fallback keeps whole
    # concept groups (AND between concepts, OR within aliases), without a model.
    if re.search(r'[\u3400-\u9fff]',query):
        groups=(expansion or {}).get('groups') or [[query.strip()]]
        field="title||char(10)||body" if table=='kb_fts' else 'text'
        clauses=[]
        for group in groups[:12]:
            choices=[]
            for term in group[:12]:
                if not term:continue
                choices.append(f"({field}) LIKE ? ESCAPE '\\'")
                args.append('%'+term.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%')
            if choices:clauses.append('('+' OR '.join(choices)+')')
        if clauses:parts.append(f'SELECT rowid AS rid,1 AS relevance FROM {table} WHERE '+' AND '.join(clauses))
    raw=' UNION ALL '.join(parts) or 'SELECT NULL AS rid,NULL AS relevance WHERE 0'
    return ("WITH hits AS MATERIALIZED ("+raw+") SELECT rid,min(relevance) AS relevance FROM hits GROUP BY rid"),args


class Openings:
    def __init__(self,archive,terms):
        self.index=opening_matcher.OpeningIndex.from_zip(archive)
        self.terms=terms
        # A variation is evidenced only once its recorded terminal position is reached.
        # Keeping all future line prefixes can incorrectly label unplayed variations.
        self.index.by_position={key:[pair for pair in pairs if pair[1]==len(pair[0]['_moves_uci'])]
                                for key,pairs in self.index.by_position.items()}

    def identify(self,pgn):
        result=self.index.recognize_pgn(pgn)
        if result['status']=='unknown_opening':
            game=chess.pgn.read_game(io.StringIO(pgn));board=game.board();short=[]
            for ply,move in enumerate(game.mainline_moves(),1):
                board.push(move)
                if ply>=opening_matcher.MIN_MATCH_PLIES:break
                pairs=self.index.by_position.get(opening_matcher.position_key(board),[])
                if pairs:short=[(r,ply,board.fen()) for r,_ in pairs]
            if short and len({(r['eco'],r['name']) for r,_,_ in short})==1:
                r,ply,fen=short[0]
                result.update(status='matched',opening_name=r['name'],eco=r['eco'],matched_ply=ply,matched_position=fen,
                    match_method='recorded_broad_terminal_position',specificity='broad_opening_only',
                    candidates=[{'eco':r['eco'],'opening_name':r['name'],'source_file':r['source_file'],'line':r['line'],'raw_record':r['raw_record']}])
        name=result['opening_name'] if result['status']=='matched' else None
        return {**result,'name':name,'version':result['recognition_version']+'-terminal-v3:'+result['data_version'][:16],
                **(self.terms.opening_labels(name) if name else {})}

    def search(self,query,limit=10,offset=0):
        expanded=self.terms.expand_query(query)
        groups=expanded['groups'] or [[query]]
        def normalize(s):return re.sub(r'[^a-z0-9\u3400-\u9fff]+',' ',s.casefold()).strip()
        def matches(record):
            name=normalize(record['name']);code=record['eco'].casefold()
            if query.strip().casefold()==code:return True
            return all(any(normalize(w) and normalize(w) in name for w in group) for group in groups)
        items=[{'eco':r['eco'],'name':r['name'],'pgn':r['pgn'],'source_file':r['source_file'],'source_line':r['line'],
                'source':'https://github.com/lichess-org/chess-openings','license':'CC0-1.0 (source README)','attribution':'Lichess chess-openings','data_version':self.index.data_version,
                **self.terms.opening_labels(r['name'])}
               for r in self.index.records if matches(r)]
        # A family alias can occur inside an unrelated family's variation.
        roots={normalize(r['name']) for r in items if ':' not in r['name']}
        aliases={normalize(query)}
        for group in groups:aliases.update(normalize(w) for w in group)
        families=roots & aliases
        if families and any(':' in r['name'] and normalize(r['name'].split(':')[0]) in families for r in items):
            items=[r for r in items if normalize(r['name'].split(':')[0]) in families]
        known={normalize(t.get('links',{}).get('dataset_name') or t['en']) for t in self.terms.document['terms'] if t['category']=='opening'}
        items.sort(key=lambda r:(0 if normalize(r['name'])==normalize(query) else 1 if normalize(r['name']) in known else 2,len(r['pgn']),r['eco'],r['name']))
        from .learning_system import page
        return page(items[offset:offset+limit],len(items),limit,offset,ordering='exact name, curated reference, shorter line; not a teaching-quality ranking')


class Tutorials:
    def __init__(self,root,index_path,terms):
        self.root,self.path,self.terms=Path(root),Path(index_path),terms
        self.lock=threading.RLock();self.last_report=None

    def rebuild(self):
        with self.lock:
            self.last_report=tutorial_index.build_index(self.root,self.path,data_dir=paths.data_root() if paths.is_desktop() else None)
            for r in db.query('SELECT source_id FROM learning_deleted_tutorial'):self.remove(r['source_id'])
            return self.last_report

    def ensure(self):
        if not self.path.exists():self.rebuild()

    def remove(self,source_id):
        if not self.path.exists():return
        with self.lock:
            c=tutorial_index._connect(self.path)
            try:
                with c:
                    c.execute('DELETE FROM search_fts WHERE tutorial_id=?',(source_id,))
                    c.execute('DELETE FROM tutorials WHERE tutorial_id=?',(source_id,))
            finally:c.close()

    def find_by_url(self,url):
        from .video_intake import canonical_url
        self.ensure();deleted={r['source_id'] for r in db.query('SELECT source_id FROM learning_deleted_tutorial')}
        # Match rebuild(): a supplied non-desktop index root need not be the repo.
        data_dir=paths.data_root() if paths.is_desktop() else self.root/'data'
        for item in tutorial_index.list_tutorials(self.path):
            tid=item['tutorial_id'];folder=data_dir/'tutorial-pages'/tid
            if tid in deleted or not item.get('local_url') or not (folder/'meta.json').is_file() or not (folder/'tutorial-data.json').is_file():continue
            try:
                if canonical_url(item.get('source_url') or '')==url:return item
            except ValueError:continue
        return None

    def search(self,query,*,limit=10,offset=0,fen=None,start_s=None,end_s=None):
        self.ensure()
        from .learning_system import page
        deleted={r['source_id'] for r in db.query('SELECT source_id FROM learning_deleted_tutorial')}
        if fen:
            result=tutorial_index.search_fen(self.path,fen,limit=2**31-1)
            items=[x for x in result['matches'] if x['tutorial_id'] not in deleted and x['match_kind']!='same_piece_placement_different_turn_or_rights']
            from contextlib import closing
            from collections import defaultdict
            anchors=defaultdict(list)
            with closing(sqlite3.connect(str(self.path))) as conn:
                for tid,tree,node,stamp in conn.execute('SELECT DISTINCT tutorial_id,tree_id,node_id,time_s FROM segment_nodes WHERE time_s IS NOT NULL ORDER BY time_s'):
                    anchors[tid,str(tree),str(node)].append(float(stamp))
            items=[dict(x,time_s=stamp) for x in items for stamp in
                   anchors.get((x['tutorial_id'],str(x['tree_id']),str(x['node_id'])),[x.get('time_s')])]
            if start_s is not None or end_s is not None:
                items=[x for x in items if x.get('time_s') is not None and
                       (start_s is None or x['time_s']>=start_s) and (end_s is None or x['time_s']<=end_s)]
            total=len(items)
            return page(items[offset:offset+limit],total,limit,offset,match_semantics=result['match_semantics'])
        rows_sql,args=fts_rows('search_fts',query,self.terms.expand_query(query))
        from contextlib import closing
        with closing(sqlite3.connect(str(self.path))) as c:
            c.row_factory=sqlite3.Row
            where='1=1'
            if start_s is not None:where+=' AND (f.end_s IS NULL OR CAST(f.end_s AS REAL)>=?)';args.append(start_s)
            if end_s is not None:where+=' AND (f.start_s IS NULL OR CAST(f.start_s AS REAL)<=?)';args.append(end_s)
            if deleted:where+=' AND f.tutorial_id NOT IN ('+','.join('?' for _ in deleted)+')';args.extend(sorted(deleted))
            joined=' FROM ('+rows_sql+') ranked JOIN search_fts f ON f.rowid=ranked.rid JOIN tutorials t ON t.tutorial_id=f.tutorial_id WHERE '+where
            total=c.execute('SELECT COUNT(*)'+joined,args).fetchone()[0]
            rows=c.execute('SELECT f.tutorial_id,f.segment_id,f.start_s,f.end_s,f.text,f.source_path,t.title,t.source_url,t.local_url,t.quality_status,t.warnings_json,t.pending_json,t.author'+joined+' ORDER BY ranked.relevance,f.tutorial_id,CAST(f.start_s AS REAL),f.rowid LIMIT ? OFFSET ?',(*args,limit,offset)).fetchall()
            items=[]
            for r in rows:
                item=dict(r);item['text']=item['text'][:1200]
                item['warnings']=json.loads(item.pop('warnings_json'));item['pending']=json.loads(item.pop('pending_json'))
                links=c.execute('SELECT tree_id,node_id,time_s,status,relationship,confidence,inferred FROM segment_nodes WHERE tutorial_id=? AND segment_id=? ORDER BY time_s LIMIT 5',(item['tutorial_id'],item['segment_id'])).fetchall()
                item['positions']=[dict(x) for x in links];items.append(item)
            return page(items,total,limit,offset)


@lru_cache(maxsize=2)
def cached_openings(archive,archive_stamp,terms_stamp):
    return Openings(archive,Terms())


def initialize(root=None):
    root=Path(root or (paths.data_root().parent if paths.is_desktop() else paths.app_root()))
    if extensions.terms is None:extensions.terms=Terms()
    if extensions.openings is None:
        archive=paths.kb_archive()
        if archive is not None:
            try:
                extensions.openings=cached_openings(str(archive.resolve()),archive.stat().st_mtime_ns,query_expand.TERMS_PATH.stat().st_mtime_ns)
            except (zipfile.BadZipFile, OSError, ValueError, KeyError, RuntimeError):
                if not paths.is_desktop():
                    raise
                logging.getLogger("chess_coach").warning("可选知识包不可用，已跳过开局索引")
    target=paths.tutorial_index_path()
    if extensions.tutorials is None or extensions.tutorials.path!=target:
        extensions.tutorials=Tutorials(root,target,extensions.terms)
    return extensions.capabilities()

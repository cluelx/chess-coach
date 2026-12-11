"""Import audited Stack Exchange posts with explicit per-post licenses and attribution."""
import html
from html.parser import HTMLParser
import io
import json
import time
import zipfile
from . import db,knowledge_store as kb,learning_system as store


class PlainText(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[]
    def handle_data(self,data):self.parts.append(data)
    def handle_starttag(self,tag,attrs):
        if tag in ('p','br','li','pre','blockquote','h1','h2','h3'):self.parts.append('\n')
        if tag=='img':self.parts.append('\n[棋盘图片参见原始来源]\n')


def records(archive):
    for entry in archive.infolist():
        if not entry.filename.startswith('raw/qa/') or not entry.filename.endswith('.json'):continue
        with archive.open(entry) as raw:doc=json.load(io.TextIOWrapper(raw,encoding='utf-8'))
        if not isinstance(doc,dict):continue
        for i,row in enumerate(doc.get('items',[])):
            if row.get('question_id') is not None:yield row,entry.filename+'#/items/'+str(i)


def import_qa(path):
    now=time.time();counts={};errors=[];questions={}
    with db.db() as c:c.execute('INSERT OR REPLACE INTO kb_import VALUES(?,?,?,?,?,?)',('collection-qa-v1',str(path),'running','{}',None,now))
    with zipfile.ZipFile(path) as archive:
        for row,ref in records(archive):
            if row.get('answer_id') is None:
                questions[row['question_id']]={'title':html.unescape(row.get('title','')),'tags':row.get('tags',[])}
        seen={};batch=[]
        def flush():
            with db.db() as c:
                for record in batch:
                    try:status=kb.import_record(record,conn=c)['status']
                    except (ValueError,KeyError,TypeError) as exc:
                        status='failed'
                        if len(errors)<100:errors.append(str(exc)[:300])
                    counts[status]=counts.get(status,0)+1
            batch.clear()
            with db.db() as c:c.execute('UPDATE kb_import SET counts=?,updated_at=? WHERE id=?',(store.encode(counts),time.time(),'collection-qa-v1'))
            time.sleep(.02)  # leave admission windows for ordinary application writes
        for row,ref in records(archive):
            aid=row.get('answer_id');qid=row['question_id'];key=('answer' if aid else 'question',aid or qid)
            revision=row.get('last_edit_date') or row.get('last_activity_date') or row.get('creation_date',0)
            if key in seen and seen[key]>=revision:continue
            seen[key]=revision
            owner=row.get('owner') or {};author=html.unescape(owner.get('display_name',''))
            license=row.get('content_license');url=row.get('link') or ('https://chess.stackexchange.com/a/'+str(aid) if aid else None)
            title=html.unescape(row.get('title') or questions.get(qid,{}).get('title') or 'Chess Stack Exchange #'+str(qid))
            ready=bool(license and str(license).startswith('CC BY-SA') and author and row.get('creation_date') and url)
            parser=PlainText();parser.feed(row.get('body',''))
            body=''.join(parser.parts).strip()
            batch.append({'kind':'qa','source':url or 'stackexchange:question/'+str(qid),'source_id':key[0]+':'+str(key[1]),
                'title':title+(' — answer' if aid else ''),'body':body,
                'metadata':{'usage':'index_and_display' if ready else 'metadata_only','license':license,'attribution':author,
                    'author_url':owner.get('link'),'source_url':url,'quality':'community_opinion_not_verified',
                    'raw_reference':ref,'creation_time':row.get('creation_date'),'revision_time':revision,
                    'link_origin':'api' if row.get('link') else 'canonical_answer_id','has_images':'<img' in row.get('body',''),
                    'language':'en','tags':row.get('tags') or questions.get(qid,{}).get('tags',[])},
                'structured':{'question_id':qid,'answer_id':aid,'score':row.get('score'),'accepted':row.get('is_accepted'),
                    'tags':row.get('tags') or questions.get(qid,{}).get('tags',[]),'post_type':key[0]}})
            if len(batch)>=100:flush()
        if batch:flush()
    with db.db() as c:c.execute('UPDATE kb_import SET status=?,counts=?,error=?,updated_at=? WHERE id=?',('completed_with_errors' if errors else 'completed',store.encode(counts),store.encode(errors),time.time(),'collection-qa-v1'))
    return {'counts':counts,'errors':errors,'unique_posts':len(seen),'policy':'仅逐项有许可、作者、来源和时间的帖子开放正文；社区观点不作引擎事实。'}

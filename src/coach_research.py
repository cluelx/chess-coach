"""Research checkpoints and study artifacts. No writes or actions from model output."""
import asyncio
import dataclasses
from contextlib import aclosing
from collections import Counter
import hashlib
import io
import json
import re
import chess.pgn


async def plan(model, question, approved, scope, usage=None):
    from . import paths
    sdk_options = {}
    if paths.is_desktop():
        from . import desktop_sdk
        sdk_options = await asyncio.to_thread(desktop_sdk.options)
    from codebuddy_agent_sdk import query, CodeBuddyAgentOptions, ResultMessage
    options=CodeBuddyAgentOptions(**sdk_options, model=model, tools=[], allowed_tools=[], setting_sources=[],
        permission_mode='dontAsk',persist_session=False,max_turns=1,
        system_prompt='只规划已确认的国际象棋学习任务，不访问外部信息，不解答。严格遵守范围与视角。只输出JSON对象，topics为应覆盖的具体知识点字符串数组，queries为具体中英文检索词字符串数组，checks为交付前需核对的事实字符串数组。不要加入操作、URL或授权。总计400字内。')
    prompt=json.dumps(dict(question=question,approved=approved,scope=scope),ensure_ascii=False)
    async with asyncio.timeout(22):
        async with aclosing(query(prompt=prompt,options=options)) as stream:
            async for msg in stream:
                if isinstance(msg,ResultMessage) and not msg.is_error:
                    tokens=getattr(msg,'usage',None)
                    if dataclasses.is_dataclass(tokens):tokens=dataclasses.asdict(tokens)
                    elif hasattr(tokens,'model_dump'):tokens=tokens.model_dump()
                    if usage is not None and isinstance(tokens,dict):usage.append(tokens)
                    text=msg.result or ''
                    data=json.loads(text[text.index('{'):text.rindex('}')+1])
                    return {k:[v.strip()[:120] for v in data[k] if isinstance(v,str) and v.strip()][:12]
                            for k in ('topics','queries','checks') if isinstance(data.get(k),list)}
    return {}


class Coverage:
    def __init__(self):
        self.plan={}
        self.count=0
        self.stale=0
        self.searches=[]
        self.fetched=set()
        self.exact_seen=set()

    def checkpoint(self,rows,tool,args,result):
        count=len(rows)
        added=count-self.count
        self.count=count
        if tool.startswith('search_') or tool=='WebSearch':
            self.stale=0 if added else self.stale+1
            self.searches.append(dict(tool=tool,query=str(args.get('query',''))[:140],new=added,
                                       matched=result.get('total'),returned=result.get('returned')))
        kinds=Counter(r['kind'] for r in rows.values())
        evidence=' '.join(str(r.get('title',''))+' '+str(r.get('line_name','')) for r in rows.values()).casefold()
        missing=[t for t in self.plan.get('topics',[]) if t.casefold() not in evidence]
        message='核对资料、整理推荐并回答' if self.stale>=3 and count else (
            '改用别名、英文或分支关键词，避免重复查询' if self.stale else
            '优先阅读关键网页正文并核对出处' if kinds['web'] and not self.fetched else '按计划补充缺少的主题')
        return dict(candidates=count,by_kind=dict(kinds),new=added,web_returns=len(self.fetched),
                    title_unmatched=missing,consecutive_no_gain=self.stale,next_step=message)


def combined(rows,lid):
    from .learning_system import resource
    lines=[r for r in rows if r['kind']=='opening' and r.get('pgn')]
    if len(lines)<2:return None
    game=chess.pgn.Game()
    game.headers['Event']='Opening study'
    seen=set()
    for r in lines:
        g=chess.pgn.read_game(io.StringIO(r['pgn']))
        if not g or g.errors or g.board().fen()!=game.board().fen():continue
        moves=tuple(g.mainline_moves())
        if not moves or moves in seen:continue
        seen.add(moves)
        node=game
        for m in moves:
            node=node.variation(m) if node.has_variation(m) else node.add_variation(m)
        node.comment=re.sub('[{}]','',r.get('line_name') or r['title'])
    if len(seen)<2:return None
    pgn=game.accept(chess.pgn.StringExporter(headers=False,variations=True,comments=True,columns=None))
    return resource(lid,'opening','合并查看 · '+str(len(seen))+' 条标准线路',persist=False,
        source_id=hashlib.sha256(pgn.encode()).hexdigest(),pgn=pgn,merged=True,has_board=True,
        line_count=len(seen),tier='line',topic='变例树',quality='opening_reference_line_not_complete_theory')


def previous_reference(cid,question):
    from . import db
    match=re.search(r'第([一二三四五六七八九十]|[1-9][0-9]*)(?:篇|个|条|份)(文章|网页|视频|资料|教程)?',question)
    if not match:return None
    number=int(match[1]) if match[1].isdigit() else '一二三四五六七八九十'.index(match[1])+1
    kinds={'文章':('article','web'),'网页':('web',),'视频':('video','tutorial'),'教程':('tutorial','video')}.get(match[2])
    for row in db.query("SELECT context FROM coach_message WHERE conversation_id=? AND role='assistant' ORDER BY created_at DESC LIMIT 20",(cid,)):
        data=json.loads(row['context'])
        refs=[r for r in data.get('resources',[]) if not r.get('merged') and r.get('start_s') is None
              and (r['kind'] in kinds if kinds else r['kind'] not in ('opening','game','engine'))]
        visible=[r for r in refs if r.get('tier') in ('priority','source')]
        numbered=[r for r in visible if isinstance(r.get('recommendation_number'),int) and r['recommendation_number']>0]
        if numbered:refs=sorted(numbered,key=lambda r:r['recommendation_number'])
        elif visible:refs=visible
        if refs:
            if len(refs)<number:return {'missing':True,'available':len(refs)}
            return {k:refs[number-1].get(k) for k in ('kind','title','url','source_id','id')}


def bili_search(topic,aliases):
    """One public search, no cookies, no retries or alternate identities."""
    import html
    import urllib.request
    import urllib.parse
    from .coach_context import relevant_video
    query=urllib.parse.urlencode(dict(search_type='video',keyword='国际象棋 '+topic,page=1))
    url='https://api.bilibili.com/x/web-interface/search/type?'+query
    request=urllib.request.Request(url,headers={'User-Agent':'ChessCoach/1.0'})
    with urllib.request.urlopen(request,timeout=8) as f:
        if urllib.parse.urlsplit(f.url).hostname!='api.bilibili.com':raise ValueError('unexpected host')
        response=json.loads(f.read(2_000_000))
    if response.get('code')!=0:raise ValueError('search unavailable')
    data=response.get('data') or {}
    def clean(v):return html.unescape(re.sub('<[^>]+>','',str(v or '')))[:500]
    items=[]
    for row in data.get('result') or []:
        bvid=row.get('bvid','')
        if not re.fullmatch(r'BV[A-Za-z0-9]{10}',bvid):continue
        item=dict(title=clean(row.get('title')),author=clean(row.get('author')),summary=clean(row.get('description')),
                  duration=clean(row.get('duration')),view_count=row.get('play'),url='https://www.bilibili.com/video/'+bvid)
        if not relevant_video(item,aliases):continue
        pic=row.get('pic') or ''
        if pic.startswith('//'):pic='https:'+pic
        if pic.startswith('https://'):item['thumbnail']=pic
        items.append(item)
    return dict(total=data.get('numResults'),returned=len(data.get('result') or []),items=items)


def video_index(lid,aliases):
    from pathlib import Path
    from . import db
    from .coach_context import usable_bili_video,source_key
    if not aliases:return []
    book=json.loads(Path(__file__).with_name('coach_video_catalog.json').read_text(encoding='utf8'))
    seen=set()
    rows=[]
    def add(item,source):
        if item.get('start_s') is not None or not usable_bili_video(item,aliases):return
        key=source_key(item)
        if key in seen:return
        seen.add(key)
        rows.append({k:item[k] for k in ('title','url','author','duration','view_count','thumbnail') if item.get(k)}|{'source':source})
    for r in db.query("SELECT payload FROM learning_resource WHERE learner_id=? AND kind='video' ORDER BY created_at DESC",(lid,)):
        item=json.loads(r['payload'])
        if item.get('source') in ('Bilibili','WebSearch','previous_search'):add(item,'previous_search')
    for bvid,title in book['items']:
        add(dict(kind='video',url='https://www.bilibili.com/video/'+bvid,title=title),'catalog_'+book['checked'])
    return rows


def memory_conflict(text,records):
    """Only flag obvious, mutually exclusive defaults. Never replace silently."""
    def axis(value):
        for group in (('中文','英文'),('优先视频','优先文章'),('简短回答','详细回答')):
            found=[x for x in group if x in value]
            if len(found)==1:return group,found[0]
        return None
    current=axis(text)
    if not current:return []
    return [r for r in records if r['kind']=='preference' and (old:=axis(r['text']))
            and old[0]==current[0] and old[1]!=current[1]]


def archived_memory(ctx,lid):
    from . import db
    marker=ctx.get('preference_record') or {}
    if not marker:return False
    row=db.one('SELECT revision FROM personal_memory WHERE id=? AND learner_id=?',(marker['id'],lid))
    return not row or row['revision']!=marker['revision']

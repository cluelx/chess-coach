import asyncio
import json
from pathlib import Path
import zipfile
import pytest
from src import db,personal,knowledge_store as kb,learning_system as store,coach_agent
from src.coach_extensions import extensions
from src.learning_adapters import Terms,Openings,Tutorials


@pytest.fixture
def database(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'DB_PATH',str(tmp_path/'test.db'))
    db.init_db();personal.migrate();db.ensure_learner('local')
    yield
    assert not coach_agent.ACTIVE


@pytest.fixture(scope='module')
def providers():
    terms=Terms()
    return terms,Openings(Path(__file__).resolve().parents[1]/'chess_kb_collection.zip',terms)


def article(source,title,body):
    return {'source':source,'source_id':source,'kind':'article','title':title,'body':body,
            'metadata':{'usage':'index_and_display','license':'fixture','attribution':'synthetic author'}}


def test_project_articles_cannot_reappear_and_removal_preserves_courses(database):
    from src import knowledge
    original=list(knowledge.KPS)
    with db.db() as c:
        c.execute('INSERT INTO kb_document VALUES(?,?,?,?,?,?,?,?)',('old','old','old','article','local:knowledge/k01',store.encode({'quality':'project_authored'}),'old',0))
        c.execute('INSERT INTO kb_fts VALUES(?,?,?)',('old','old','old'))
        c.execute('INSERT INTO kb_structured VALUES(?,?)',('old','{}'))
    r=store.resource('local','article','old',source_id='old');store.add_task('local',r['id'],'old goal','old reason',10)
    assert kb.purge_project_content()['removed']==1
    assert db.one('SELECT COUNT(*) n FROM kb_fts')['n']==0
    assert store.tasks('local')['items'][0]['status']=='archived'
    assert knowledge.KPS==original and kb.seed_local()['status']=='disabled_by_user'
    record=article('local:knowledge/k01','old','old')
    assert kb.import_record(record)['status']=='excluded_project_content'
    store.migrate();assert db.one('SELECT COUNT(*) n FROM kb_document')['n']==0


def test_chinese_english_query_groups_and_literal_chinese(database,providers):
    terms,_=providers
    kb.import_record(article('fixture:pin','A pin in the Ruy Lopez','A bishop pins a knight.'))
    kb.import_record(article('fixture:sicilian','Sicilian Defense','A knight fork.'))
    kb.import_record(article('fixture:zh','中国教学资料','这是关于牵制战术的教学例子。'))
    q='只查本地：西班牙开局的牵制';e=terms.expand_query(q)
    result=store.kb_search(q,expansion=e)
    assert result['total']==1 and result['items'][0]['title']=='A pin in the Ruy Lopez'
    result=store.kb_search('牵制',expansion=terms.expand_query('牵制'))
    assert result['total']==2
    assert e['scope']=='local' and e['raw_queries']==[q]


def test_opening_terminal_evidence_does_not_invent_unplayed_variation(providers):
    _,openings=providers
    broad=openings.identify('1. e4 c5 2. a3 a6 *')
    assert broad['status']=='matched' and 'Najdorf' not in broad['name']
    assert broad['matched_ply']<=4
    exact=openings.identify('[ECO "A00"]\n\n1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6 *')
    assert exact['status']=='matched' and 'Najdorf' in exact['name'] and exact['header_conflicts']
    assert exact['opening_system_id']=='opening.sicilian'
    targeted=openings.search('Sicilian Defense Najdorf')
    assert targeted['total']>0 and all('Najdorf' in r['name'] for r in targeted['items'])


def test_tutorial_text_time_index_and_deletion(database,tmp_path,providers):
    terms,_=providers;root=tmp_path/'artifacts';folder=root/'data/video-intake'/('a'*24);folder.mkdir(parents=True)
    (folder/'media.json').write_text(json.dumps({'title':'伦敦体系教学','source_url':'https://www.bilibili.com/video/BV1234567890','sha256':'b'*64}))
    (folder/'transcript.json').write_text(json.dumps({'segments':[{'start_s':20,'end_s':30,'text':'London System bishop development'},{'start_s':90,'end_s':100,'text':'London System castling'}]}))
    index=Tutorials(root,tmp_path/'index.db',terms);report=index.rebuild()
    assert report['counts']['tutorials']==1
    result=index.search('伦敦体系',limit=10,start_s=15,end_s=40)
    assert result['total']>=1
    assert any(x['start_s']==20 for x in result['items'])
    with db.db() as c:c.execute('INSERT INTO learning_deleted_tutorial VALUES(?,?,?)',('a'*24,0,None))
    index.remove('a'*24);assert index.search('London')['total']==0
    index.rebuild();assert index.search('London')['total']==0


def test_empty_and_duplicate_queries_preserve_other_strategies(database,monkeypatch,providers):
    import codebuddy_agent_sdk as sdk
    terms,openings=providers;monkeypatch.setattr(extensions,'terms',terms);monkeypatch.setattr(extensions,'openings',openings)
    async def query(**kwargs):
        tools=kwargs['options'].mcp_servers['personal-coach']['server'].tools
        for q in ('QZX1','QZX2','QZX3'):
            response=await tools['search_local_knowledge'].handler({'query':q})
            assert json.loads(response['content'][0]['text'])['status']=='no_match'
        for _ in range(3):duplicate=await tools['search_local_knowledge'].handler({'query':'QZX1'})
        assert json.loads(duplicate['content'][0]['text'])['status']=='query_rejected'
        response=await tools['search_opening_knowledge'].handler({'query':'西西里'})
        assert json.loads(response['content'][0]['text'])['total']>0
        yield sdk.AssistantMessage(content=[sdk.TextBlock(text='本地概念资料未匹配，但已找到有来源的西西里开局参考线路。')],model=coach_agent.MODEL)
    monkeypatch.setattr(sdk,'query',query)
    async def run():
        response=await coach_agent.ask(coach_agent.Ask(message='先查无结果，再查开局',resource_scope='local'))
        events=[json.loads(line) async for line in response.body_iterator]
        assert events[-1]['type']=='done'
        assert any(e['type']=='resource' and e['resource']['kind']=='opening' for e in events)
        row=db.one('SELECT result FROM coach_job WHERE id=?',(events[0]['run_id'],))
        assert json.loads(row['result'])['budget']['stop_reason'] is None
    asyncio.run(run())


def test_qa_import_only_indexes_posts_with_explicit_metadata(database,tmp_path):
    from src.qa_import import import_qa
    path=tmp_path/'qa.zip';owner={'display_name':'Fixture author','link':'https://example.org/author'}
    q={'question_id':1,'title':'Pin example','body':'<p>A pin</p>','content_license':'CC BY-SA 4.0','creation_date':1,'link':'https://chess.stackexchange.com/questions/1','owner':owner}
    a={'question_id':1,'answer_id':2,'body':'<p>Answer with a pin</p>','content_license':'CC BY-SA 4.0','creation_date':2,'owner':owner}
    missing={**q,'question_id':3,'content_license':None}
    with zipfile.ZipFile(path,'w') as z:z.writestr('raw/qa/posts.json',json.dumps({'items':[q,a,missing]}))
    result=import_qa(path)
    assert result['counts']['imported']==2 and result['counts']['metadata_only']==1
    again=import_qa(path);assert again['counts']['unchanged']==3
    assert store.kb_search('pin')['total']==2


def test_mixed_mode_enforces_one_online_continuation_when_local_is_empty(database,monkeypatch):
    import codebuddy_agent_sdk as sdk
    calls=[];aux_calls=[]
    async def query(**kwargs):
        opts=kwargs['options'];data=json.loads(kwargs['prompt'])
        if 'original' in data:
            assert opts.tools==[] and not opts.mcp_servers
            aux_calls.append(data['original'])
            yield sdk.ResultMessage('success',2,1,False,1,'aux-fixture',structured_output={'intent':'resources','deliverable':'教学资料','rewritten':data['original']})
            return
        calls.append(kwargs['prompt']);options=kwargs['options'];tools=options.mcp_servers['personal-coach']['server'].tools
        if len(calls)==1:
            await tools['search_local_knowledge'].handler({'query':'QZX_NO_DATA'})
            yield sdk.AssistantMessage(content=[sdk.TextBlock(text='本地没有匹配。')],model=coach_agent.MODEL)
        else:
            assert 'previous_draft' in json.loads(kwargs['prompt'])
            await options.hooks['PreToolUse'][0].hooks[0]({'tool_name':'WebSearch','tool_input':{'query':'chess'}},'search',{})
            await options.hooks['PostToolUse'][0].hooks[0]({'tool_name':'WebSearch','tool_response':{'url':'https://example.org/chess'}},'search',{})
            yield sdk.AssistantMessage(content=[sdk.TextBlock(text='已补充在线资源。')],model=coach_agent.MODEL)
    monkeypatch.setattr(sdk,'query',query)
    async def run():
        response=await coach_agent.ask(coach_agent.Ask(message='查一份教学资料'))
        events=[json.loads(line) async for line in response.body_iterator]
        assert len(aux_calls)==1 and len(calls)==2 and events[-1]['type']=='done'
        result=json.loads(db.one('SELECT result FROM coach_job WHERE id=?',(events[0]['run_id'],))['result'])
        assert result['attempts']==2 and result['resources']
    asyncio.run(run())


def test_explicit_local_request_never_enables_online_fallback(database,monkeypatch):
    import codebuddy_agent_sdk as sdk
    calls=[];aux_calls=[]
    async def query(**kwargs):
        opts=kwargs['options'];data=json.loads(kwargs['prompt'])
        if 'original' in data:
            assert opts.tools==[] and not opts.mcp_servers
            aux_calls.append(data['original'])
            yield sdk.ResultMessage('success',2,1,False,1,'aux-fixture',structured_output={'intent':'resources','deliverable':'教学资料','rewritten':data['original']})
            return
        calls.append(1);options=kwargs['options'];assert options.tools==[]
        await options.mcp_servers['personal-coach']['server'].tools['search_local_knowledge'].handler({'query':'QZX_NO_DATA'})
        yield sdk.AssistantMessage(content=[sdk.TextBlock(text='仅本地范围内没有匹配，明确说明限制。')],model=coach_agent.MODEL)
    monkeypatch.setattr(sdk,'query',query)
    async def run():
        response=await coach_agent.ask(coach_agent.Ask(message='只使用本地资料查这个概念'))
        events=[json.loads(line) async for line in response.body_iterator]
        assert len(aux_calls)==1 and len(calls)==1 and events[-1]['type']=='done'
    asyncio.run(run())


def test_indexed_generated_tutorial_reuses_without_probe_download_or_parser(database,tmp_path,monkeypatch,providers):
    from src import learning_tasks,material_tools,coach_api
    terms,_=providers;root=tmp_path/'cache';tid='a'*24;url='https://www.bilibili.com/video/BV1234567890?p=1'
    folder=root/'data/video-intake'/tid;folder.mkdir(parents=True)
    (folder/'media.json').write_text(json.dumps({'title':'Cached tutorial','source_url':url,'sha256':'b'*64}))
    (folder/'transcript.json').write_text('{"segments":[]}')
    page=root/'data/tutorial-pages'/tid;page.mkdir(parents=True)
    (page/'meta.json').write_text(json.dumps({'intake_id':tid,'title':'Cached tutorial','warnings':['pending review']}))
    (page/'tutorial-data.json').write_text(json.dumps({'video':{'source_url':url},'trees':{},'tree_order':[],'segments':[]}))
    index=Tutorials(root,tmp_path/'cached-index.db',terms);index.rebuild()
    monkeypatch.setattr(extensions,'tutorials',index)
    monkeypatch.setattr(asyncio,'create_subprocess_exec',lambda *a,**kw:pytest.fail('cache reuse must not probe'))
    monkeypatch.setattr(material_tools,'acquire_materials',lambda *a,**kw:pytest.fail('cache reuse must not download or parse'))
    cid=coach_agent.new_conversation()['id'];resource=store.resource('local','video','cached',url)
    async def run():
        result=await learning_tasks.start('local',cid,resource['id'])
        assert result['status']=='completed' and result['reused']
        assert result['result']['cache']=='existing_generated_tutorial' and not coach_api.JOBS
        assert result['local_playback'] is False, 'an old chapter without retained media must not promise local playback'
        assert coach_agent.conversation(cid)['messages']
    asyncio.run(run())


def test_family_search_excludes_similarly_named_unrelated_openings(providers):
    terms,openings=providers
    from src import coach_context as cc
    for query in ('斯堪的纳维亚防御','Scandinavian Defense'):
        rows=openings.search(query,limit=100)['items']
        assert rows and all(r['pgn'].startswith('1. e4 d5') for r in rows)
    aliases=cc.opening_aliases(terms,'帮我找一些 B 站讲解伦敦体系的视频，按知识点整理。')
    row=dict(kind='video',url='https://bilibili.com/video/BV1zkmMBkE19/')
    for title in ('伦敦美食','www.bilibili.com','国际象棋西西里防御'):
        assert not cc.usable_bili_video(dict(row,title=title),aliases)
    for title in ('新手学伦敦系统','London System','伦敦开局入门'):
        assert cc.usable_bili_video(dict(row,title=title),aliases)


def test_full_tree_keeps_pages_outside_model_response(database,providers,monkeypatch):
    from src.coach_budget import ToolBudget
    from src.coach_research import combined
    from src.learning_api import resource_board
    terms,book=providers
    monkeypatch.setattr(extensions,'openings',book)
    rows={}
    budget=ToolBudget()
    budget.opening_aliases=('scandinavian defense',)
    def collect(r):rows[r['id']]=r
    server,_=coach_agent.register_tools({},lambda *a,**k:None,lambda cmd:None,'local',
                                        budget=budget,candidates=rows,emit_resource=collect)
    result=asyncio.run(server['server'].tools['search_opening_knowledge'].handler(
        dict(query='Scandinavian Defense',limit=3,offset=3)))
    data=json.loads(result['content'][0]['text'])
    assert data['board_lines']==data['total']==len(rows)>3
    assert data['returned']==len(data['items'])==3
    assert all(rows[r['resource_id']]['pgn']==r['pgn'] for r in data['items'])
    merged=combined(list(rows.values()),'local')
    store.save_candidates('local',[merged])
    tree=resource_board(merged['id'])
    assert merged['line_count']==len(set(x['pgn'] for x in rows.values()))
    assert len(tree['nodes'])>len(rows)

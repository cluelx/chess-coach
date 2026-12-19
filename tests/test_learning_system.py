"""Phase five: isolated persistence, honest coverage, runtime budgets and confirmations."""
import asyncio
import json
import time
import pytest
from src import db,personal,coach_agent,learning_system as store,knowledge_store as kb

PGN='[White "Me"]\n[Black "Other"]\n[Result "1-0"]\n[Date "2026.12.01"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 1-0'


@pytest.fixture
def database(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'DB_PATH',str(tmp_path/'learning.db'))
    db.init_db();personal.migrate();db.ensure_learner('local')
    yield
    assert not coach_agent.ACTIVE


@pytest.fixture
def client(database,tmp_path,monkeypatch):
    monkeypatch.setenv('CHESS_COACH_LOG_DIR',str(tmp_path/'logs'))
    from src.app import app
    from src import coach
    coach.init()
    from fastapi.testclient import TestClient
    with TestClient(app) as c:yield c

@pytest.fixture
def legacy_client(client):
    """Historical implementation contract only; production must not mount this router."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    legacy = FastAPI()
    legacy.router.routes.extend(client.app.routes)
    legacy.include_router(coach_agent.router)
    with TestClient(legacy) as c:
        yield c



def test_migration_backup_idempotence(database):
    from pathlib import Path
    assert Path(db.DB_PATH+'.before-learning-v5.bak').exists()
    count=db.one('SELECT COUNT(*) n FROM kb_document')['n']
    assert count==0
    store.migrate();assert db.one('SELECT COUNT(*) n FROM kb_document')['n']==count


def test_summary_does_not_build_full_profile(database,monkeypatch):
    monkeypatch.setattr(personal,'profile',lambda *a:pytest.fail('must not materialize full profile'))
    assert personal.agent_summary('local')['games']['total']==0


def test_openings_count_games_not_positions_and_split_color(database):
    white=personal.import_games('local',PGN,'white')['game_ids'][0]
    # A different legal game is needed because identical games cannot change ownership.
    black=personal.import_games('local',PGN.replace('Bc5','Nf6'),'black')['game_ids'][0]
    with db.db() as c:
        for gid,loss in ((white,40),(black,200)):
            for ply in range(6):
                c.execute('UPDATE personal_position SET evidence=? WHERE game_id=? AND ply=?',(store.encode({'is_player':ply%2==(0 if gid==white else 1),'loss_cp':loss,'classification':'mistake'}),gid,ply))
    result=store.opening_summary('local',limit=1)
    assert result['total_games']==2 and result['total']==2 and result['has_more']
    white_stats=store.opening_summary('local',color='white')['items'][0]
    black_stats=store.opening_summary('local',color='black')['items'][0]
    assert white_stats['games']==1 and white_stats['loss_samples']==3 and white_stats['mean_loss_cp']==40
    assert black_stats['loss_samples']==3 and black_stats['mean_loss_cp']==200
    assert white_stats['wins']==1 and black_stats['losses']==1
    assert black_stats['weakness_status']=='insufficient_evidence'
    assert store.opening_summary('local',since='2026-12-02')['total_games']==0


def test_unanalysed_results_are_included_without_loss_samples(database):
    personal.import_games('local',PGN,'white')
    s=store.opening_summary('local')['items'][0]
    assert s['games']==1 and s['wins']==1 and s['loss_samples']==0 and s['mean_loss_cp'] is None


def test_opening_opponent_rating_filters_follow_player_color(database):
    rated=PGN.replace('[Result', '[WhiteElo "1200"]\n[BlackElo "1800"]\n[Result')
    personal.import_games('local',rated,'white')
    personal.import_games('local',rated.replace('Bc5','Nf6'),'black')
    result=store.opening_summary('local',opponent_rating_min=1700,opponent_rating_max=1900)
    assert result['total_games']==1 and result['items'][0]['color']=='white'
    assert result['items'][0]['opponent_rating_mean']==1800
    assert result['items'][0]['rating_samples']==1
    assert store.opening_summary('local',opponent_rating_max=1000)['total_games']==0


def test_preferences_preserve_history_and_do_not_overwrite_measured(database):
    store.save_preferences('local',{'level':'高级'},0,'completed')
    store.save_preferences('local',{'level':'不知道'},1,'completed')
    assert store.preferences('local')['revision']==2
    assert db.one('SELECT COUNT(*) n FROM learning_preference_revision')['n']==2
    with pytest.raises(ValueError):store.save_preferences('local',{},0,'completed')
    assert personal.agent_summary('local')['games']['total']==0


def test_resource_tasks_confirm_and_preserve_missing_history(client):
    r=store.resource('local','web','真实用户资源','https://example.org/chess')
    data={'resource_id':r['id'],'goal':'复述要点','reason':'用户选择','minutes':10}
    assert client.post('/api/learning-v5/tasks',json=data).status_code==409
    data['confirmed']=True
    a=client.post('/api/learning-v5/tasks',json=data).json()
    assert client.post('/api/learning-v5/tasks',json=data).json()['id']==a['id']
    assert client.get('/api/learning-v5/tasks').json()['items'][0]['status']=='pending'
    assert client.put('/api/learning-v5/tasks/'+a['id'],json={'status':'completed'}).status_code==409
    assert client.delete('/api/learning-v5/resources/'+r['id']+'?confirmed=true').status_code==200
    t=client.get('/api/learning-v5/tasks').json()['items'][0]
    assert t['status']=='archived' and not t['available']
    with pytest.raises(ValueError):store.get_resource('other',r['id'])


def test_conversation_crud_and_history_paging(legacy_client):
    client = legacy_client
    cid=client.post('/api/coach-v1/conversations',json={}).json()['id']
    for i in range(3):coach_agent.message(cid,'user',str(i),{})
    assert client.patch('/api/coach-v1/conversations/'+cid,json={'title':'开局学习'}).status_code==200
    assert client.get('/api/coach-v1/conversations').json()['items'][0]['title']=='开局学习'
    d=client.get('/api/coach-v1/conversations/'+cid+'?limit=1&offset=1').json()
    assert d['total']==3 and len(d['messages'])==1 and d['has_more']
    assert client.delete('/api/coach-v1/conversations/'+cid).status_code==409
    assert client.delete('/api/coach-v1/conversations/'+cid+'?confirmed=true').status_code==200


def test_knowledge_permissions_and_incremental_import(database):
    r={'kind':'qa','title':'fork tactics','source':'https://example.org/1','source_id':'1','body':'A knight fork attacks two targets.','metadata':{}}
    first=kb.import_record(r);assert first['status']=='metadata_only'
    assert store.kb_search('fork')['total']==0
    r['metadata']={'usage':'index_and_display','license':'fixture','attribution':'test author'}
    assert kb.import_record(r)['status']=='updated'
    assert kb.import_record(r)['status']=='unchanged'
    assert store.kb_search('fork')['total']==1
    r['body']='A pin restrains movement.';kb.import_record(r)
    assert store.kb_search('fork')['total']==1  # title still matches; no duplicate FTS rows
    assert store.kb_search('pin')['total']==1


def test_knowledge_structured_positions_and_pgn_validation(database):
    r={'kind':'annotated_game','title':'Example','source':'local:fixture','source_id':'1','body':'example',
       'metadata':{'usage':'index_and_display','license':'fixture','attribution':'test'},'structured':{'pgn':'1. e4 (1. d4 d5) e5 *'}}
    result=kb.import_record(r)
    assert db.one('SELECT COUNT(*) n FROM kb_position WHERE document_id=?',(result['id'],))['n']==5
    r['structured']['pgn']='1. e4 e9 *'
    with pytest.raises(ValueError):kb.import_record(r)


def test_budget_hard_stop_independent_of_sdk_error_handling(legacy_client,monkeypatch):
    client = legacy_client
    import codebuddy_agent_sdk as sdk
    async def query(**kwargs):
        tools=kwargs['options'].mcp_servers['personal-coach']['server'].tools
        for _ in range(20):
            await tools['get_user_profile'].handler({})
            await asyncio.sleep(.001)
        await asyncio.Event().wait()
        yield
    monkeypatch.setattr(sdk,'query',query)
    events=[json.loads(x) for x in client.post('/api/coach-v1/agent',json={'message':'重复查询测试','resource_scope':'local'}).text.splitlines()]
    assert events[-1]['type']=='done'
    assert any(e['type']=='answer' and 'tool_limit' in e['text'] for e in events)
    rid=events[0]['run_id'];d=client.get('/api/coach-v1/agent/'+rid+'/events').json()
    assert d['status']=='completed' and d['result']['budget']['tool_calls']==16
    assert d['result']['budget']['stop_reason']=='tool_limit'


def test_navigation_disconnect_does_not_cancel_server_task(database,monkeypatch):
    import codebuddy_agent_sdk as sdk
    async def query(**kwargs):
        await asyncio.sleep(.05)
        yield sdk.AssistantMessage(content=[sdk.TextBlock(text='服务端完成')],model=coach_agent.MODEL)
    monkeypatch.setattr(sdk,'query',query)
    async def run():
        response=await coach_agent.ask(coach_agent.Ask(message='navigation'))
        first=json.loads(await anext(response.body_iterator));await response.body_iterator.aclose()
        task=coach_agent.ACTIVE[first['run_id']]['task'];await task
        row=db.one('SELECT status FROM coach_job WHERE id=?',(first['run_id'],))
        assert row['status']=='completed'
        assert coach_agent.conversation(first['conversation_id'])['messages'][-1]['content']=='服务端完成'
    asyncio.run(run())


def test_native_search_resources_are_from_tool_output_and_local_disables_search(legacy_client,monkeypatch):
    client = legacy_client
    import codebuddy_agent_sdk as sdk
    async def query(**kwargs):
        opts=kwargs['options']
        if opts.tools:
            pre=opts.hooks['PreToolUse'][0].hooks[0];post=opts.hooks['PostToolUse'][0].hooks[0]
            assert await pre({'tool_name':'WebSearch','tool_input':{'query':'chess'}},None,{})=={}
            await post({'tool_name':'WebSearch','tool_response':{'items':[{'url':'https://www.bilibili.com/video/BV1234567890','title':'fixture'}]}},None,{})
        else:assert opts.allowed_tools and all(x.startswith('mcp__') for x in opts.allowed_tools)
        yield sdk.AssistantMessage(content=[sdk.TextBlock(text='完成')],model=coach_agent.MODEL)
    monkeypatch.setattr(sdk,'query',query)
    for scope in ('mixed','local'):
        events=[json.loads(x) for x in client.post('/api/coach-v1/agent',json={'message':'学习','resource_scope':scope}).text.splitlines()]
        cards=[e for e in events if e['type']=='resource']
        assert bool(cards)==(scope=='mixed')
        if cards:assert cards[0]['resource']['compatibility']=='unknown'


def test_video_requires_confirm_and_registered_owned_resource(legacy_client):
    client = legacy_client
    cid=client.post('/api/coach-v1/conversations',json={}).json()['id']
    assert client.post('/api/learning-v5/video-jobs',json={'conversation_id':cid,'resource_id':'fake'}).status_code==409
    assert client.post('/api/learning-v5/video-jobs',json={'conversation_id':cid,'resource_id':'fake','confirmed':True}).status_code==400


def test_external_modules_are_integrated(client):
    d=client.get('/api/learning-v5/capabilities').json()
    assert all(v['status']=='ready' for v in d.values())


def test_sdk_usage_dataclass_is_saved(legacy_client,monkeypatch):
    client = legacy_client
    import codebuddy_agent_sdk as sdk
    from codebuddy_agent_sdk.types import Usage
    async def query(**kwargs):
        yield sdk.AssistantMessage(content=[sdk.TextBlock(text='done')],model=coach_agent.MODEL)
        yield sdk.ResultMessage(subtype='success',duration_ms=1,duration_api_ms=1,is_error=False,num_turns=1,session_id='fixture',usage=Usage(input_tokens=7,output_tokens=3))
    monkeypatch.setattr(sdk,'query',query)
    events=[json.loads(x) for x in client.post('/api/coach-v1/agent',json={'message':'usage'}).text.splitlines()]
    assert events[-1]['type']=='done'
    result=client.get('/api/coach-v1/agent/'+events[0]['run_id']+'/events').json()['result']
    assert result['usage']['input_tokens']==7


def test_video_job_deduplicates_and_notifies_multiple_conversations(database,monkeypatch):
    from src import learning_tasks,material_tools,tutorial_page,coach_api
    class Process:
        returncode=0
        async def communicate(self):return b'{"status":"completed","decision":"compatible"}',b''
    async def spawn(*args,**kwargs):return Process()
    async def acquire(url,record,progress):
        await asyncio.sleep(.02)
        return {'status':'completed','id':'a'*24}
    monkeypatch.setattr(asyncio,'create_subprocess_exec',spawn)
    monkeypatch.setattr(material_tools,'acquire_materials',acquire)
    monkeypatch.setattr(tutorial_page,'ensure_page',lambda x:{'warnings':['pending review'],'url':'/tutorial/'+x})
    cid1=coach_agent.new_conversation()['id'];cid2=coach_agent.new_conversation()['id']
    r=store.resource('local','video','fixture','https://www.bilibili.com/video/BV1234567890')
    async def run():
        a=await learning_tasks.start('local',cid1,r['id']);task=coach_api.JOBS[a['id']]
        b=await learning_tasks.start('local',cid2,r['id']);assert a['id']==b['id'] and b['reused']
        await task
        assert learning_tasks.job('local',a['id'])['status']=='completed'
        for cid in (cid1,cid2):
            c=coach_agent.conversation(cid);assert len(c['messages'])==1 and c['jobs'][0]['id']==a['id']
        c=await learning_tasks.start('local',cid2,r['id']);assert c['reused']
        assert len(coach_agent.conversation(cid2)['messages'])==1
    asyncio.run(run())


def test_video_incompatible_does_not_download(database,monkeypatch):
    from src import learning_tasks,material_tools,coach_api
    class Process:
        returncode=0
        async def communicate(self):return b'{"status":"completed","decision":"uncertain","reasons":["insufficient_decoded_frames"]}',b''
    async def spawn(*a,**k):return Process()
    monkeypatch.setattr(asyncio,'create_subprocess_exec',spawn)
    monkeypatch.setattr(material_tools,'acquire_materials',lambda *a:pytest.fail('must not download'))
    cid=coach_agent.new_conversation()['id'];r=store.resource('local','video','fixture','https://www.bilibili.com/video/BV1234567890')
    async def run():
        a=await learning_tasks.start('local',cid,r['id']);await coach_api.JOBS[a['id']]
        assert learning_tasks.job('local',a['id'])['status']=='failed'
        assert len(coach_agent.conversation(cid)['messages'])==1
    asyncio.run(run())


def test_opening_provider_boundary_and_backfill_never_runs_engine(database,monkeypatch):
    from src.coach_extensions import extensions
    monkeypatch.setattr(extensions,'openings',None)
    assert store.backfill_openings('local')['status']=='not_integrated'
    class Fixture:
        def identify(self,pgn):return {'status':'matched','name':'fixture-opening','eco':'C00','version':'fixture-v1'}
    monkeypatch.setattr(extensions,'openings',Fixture())
    gid=personal.import_games('local',PGN,'white')['game_ids'][0]
    assert store.opening_summary('local')['items'][0]['opening']=='fixture-opening'
    result=store.backfill_openings('local');assert result['updated']==1 and not result['engine_analysis_started']


def test_oversized_results_have_owned_reference_not_corrupt_json(database,monkeypatch):
    monkeypatch.setattr(personal,'agent_summary',lambda lid:{'metrics':['x'*30000],'total':1234})
    server,_=coach_agent.register_tools({},lambda *a,**kw:None,lambda cmd:None,'local')
    async def run():
        handlers=server['server'].tools
        response=await handlers['get_user_profile'].handler({})
        value=json.loads(response['content'][0]['text'])
        assert value['status']=='detail_available'
        raw=db.one('SELECT payload FROM coach_tool_result WHERE id=?',(value['result_id'],))['payload']
        assert json.loads(raw)['total']==1234
        detail=await handlers['get_tool_result'].handler({'result_id':value['result_id']})
        assert json.loads(detail['content'][0]['text'])['has_more']
    asyncio.run(run())


def test_collection_import_batches_deduplicates_and_records_failure(database,tmp_path):
    import zipfile
    from src.collection_import import import_collection,PRAXIS
    import chess
    path=tmp_path/'collection.zip'
    row={'id':'fixture:1','rules':{'motif':'FORK'},'graph':{'header':{'fen':chess.STARTING_FEN},'played_line':{'line_san':['e4','e5']},'best_line':{'line_san':['d4','d5']}}}
    with zipfile.ZipFile(path,'w') as z:
        z.writestr(PRAXIS+'data/graphs/train.jsonl',json.dumps(row)+'\nnot json\n')
        z.writestr(PRAXIS+'data/graphs/validation.jsonl','')
        z.writestr(PRAXIS+'data/test/test.jsonl','')
    first=import_collection(path)
    assert first['counts']['imported']==1 and first['counts']['failed']==1
    second=import_collection(path)
    assert second['counts']['unchanged']==1 and second['counts']['failed']==1
    result=kb.search_structured(kind='praxis',motif='FORK',fen=chess.STARTING_FEN)
    assert result['total']==1
    assert result['items'][0]['metadata']['quality']=='machine_generated_evidence_not_human_annotation'


def test_deleted_tutorial_is_archived_and_cannot_regenerate_on_visit(client,tmp_path,monkeypatch):
    from src import tutorial_page
    pages=tmp_path/'tutorial-pages';folder=pages/('a'*24);folder.mkdir(parents=True)
    (folder/'meta.json').write_text('{}')
    monkeypatch.setattr(tutorial_page,'PAGES',pages)
    r=store.resource('local','tutorial','fixture',source_id='a'*24,local_url='/tutorial/'+'a'*24)
    result=client.delete('/api/learning-v5/resources/'+r['id']+'?confirmed=true')
    assert result.status_code==200 and result.json()['generated_page_archived']
    assert not folder.exists()
    assert client.get('/tutorial/'+'a'*24).status_code==404


def test_user_link_is_registered_without_network_and_provided_to_agent(legacy_client,monkeypatch):
    client = legacy_client
    import codebuddy_agent_sdk as sdk
    async def query(**kwargs):
        prompt=json.loads(kwargs['prompt']);assert not kwargs['options'].tools
        if 'original' in prompt:
            yield sdk.ResultMessage('success',2,1,False,1,'aux-fixture',structured_output={'intent':'answer','deliverable':'打开或说明','rewritten':prompt['original']})
            return
        assert prompt['user_resources'][0]['source']=='user_input'
        assert prompt['user_resources'][0]['url']=='https://www.bilibili.com/video/BV1234567890?p=1'
        yield sdk.AssistantMessage(content=[sdk.TextBlock(text='等待用户确认')],model=coach_agent.MODEL)
    monkeypatch.setattr(sdk,'query',query)
    events=[json.loads(x) for x in client.post('/api/coach-v1/agent',json={'message':'https://www.bilibili.com/video/BV1234567890','resource_scope':'local'}).text.splitlines()]
    assert events[0]['type']=='run' and events[-1]['type']=='done'
    assert any(e['type']=='resource' for e in events)


def test_search_source_extraction_preserves_titles_and_excludes_assets():
    from src.learning_sources import search_sources
    r=search_sources({'items':[{'title':'Chess lesson','url':'https://example.org/lesson','favicon':'https://cdn.example.org/logo.ico'}],
                      'text':'[Training](https://lichess.org/training) https://cdn.example.org/a.png'})
    assert len(r)==2
    assert r[0]['title']=='Chess lesson' and r[1]['title']=='Training'


def test_invalid_tool_arguments_do_not_execute_but_count_toward_budget(database,monkeypatch):
    from src.coach_budget import ToolBudget
    budget=ToolBudget()
    server,_=coach_agent.register_tools({},lambda *a,**kw:None,lambda cmd:None,'local',budget)
    async def run():
        result=await server['server'].tools['get_user_opening_summary'].handler({'limit':True})
        assert result['isError']
        assert budget.calls==1 and budget.failures==1
    asyncio.run(run())


def test_plan_proposals_persist_without_applying(legacy_client,monkeypatch):
    client = legacy_client
    import codebuddy_agent_sdk as sdk
    async def query(**kwargs):
        tools=kwargs['options'].mcp_servers['personal-coach']['server'].tools
        await tools['propose_plan_update'].handler({'goal':'复习开局'})
        yield sdk.AssistantMessage(content=[sdk.TextBlock(text='请确认草案')],model=coach_agent.MODEL)
    monkeypatch.setattr(sdk,'query',query)
    events=[json.loads(x) for x in client.post('/api/coach-v1/agent',json={'message':'学习计划'}).text.splitlines()]
    c=client.get('/api/coach-v1/conversations/'+events[0]['conversation_id']).json()
    assert json.loads(c['messages'][-1]['context'])['ui_proposals'][0]['action']=='propose_plan_update'
    assert db.one("SELECT COUNT(*) n FROM training_plan WHERE status='active'")['n']==0

"""Offline product scenarios. All state belongs to an isolated SQLite fixture."""
import asyncio
import json
from types import SimpleNamespace
import pytest

from src import coach_agent as agent, coach_context as cc, db, learning_api, learning_system as store, personal


@pytest.fixture(autouse=True)
def isolated(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'DB_PATH',str(tmp_path/'coach.db'))
    db.init_db()
    personal.migrate()
    db.ensure_learner('local')


def toolset(**kw):
    server,_=agent.register_tools({},lambda *a,**k:None,lambda cmd:None,'local',**kw)
    return server['server'].tools


def invoke(t,name,**args):
    response=asyncio.run(t[name].handler(args))
    return json.loads(response['content'][0]['text'])


def test_materials_are_ordered_and_untrusted_refs_do_not_create_cards():
    rows=[store.resource('local','web',str(i),f'https://example.org/{i}',persist=False) for i in range(10)]
    candidates={r['id']:r for r in rows}
    ratings={}
    t=toolset(candidates=candidates,ratings=ratings)
    picks=[dict(ref=r['url'],topic='典型计划',tier='priority',reason='覆盖主线') for r in rows[::-1][:6]]
    assert invoke(t,'organize_materials',items=picks)['selected']==6
    assert asyncio.run(t['organize_materials'].handler({'items':[dict(picks[0],ref='fake')]}))['isError']
    selected=cc.select_resources(rows,'',ratings)
    assert [r['title'] for r in selected[:6]]==['9','8','7','6','5','4']
    assert selected[6]['tier']=='candidate'
    store.save_candidates('local',selected)
    assert 'tier' not in store.get_resource('local',rows[-1]['id'])


def test_opening_reference_opens_at_branch(monkeypatch):
    def search(*a):
        return store.page([dict(eco='B01',name='Scandinavian Defense',pgn='1. e4 d5 2. exd5 Qxd5 3. Nc3 Qa5',source='https://example.org')],1,10,0)
    monkeypatch.setattr(agent.extensions,'openings',SimpleNamespace(search=search))
    r=invoke(toolset(),'search_opening_knowledge',query='斯堪的纳维亚')['items'][0]
    session=learning_api.resource_board(r['resource_id'])
    assert session['nodes'][session['selected_id']]['san']=='Qa5'


def test_history_search_recovers_candidates_across_chats():
    cid=agent.new_conversation()['id']
    r=store.resource('local','article','孤兵分析',source_id='a')
    agent.message(cid,'assistant','已整理',{'resources':[r]})
    agent.new_conversation()
    t=toolset()
    hit=invoke(t,'get_conversation_message',query='孤兵')['items'][0]
    assert invoke(t,'get_conversation_message',message_id=hit['message_id'])['materials'][0]['source_id']=='a'


def test_losses_date_window_and_denominator():
    for i,(player,result) in enumerate([('white','0-1'),('black','1-0'),('white','1-0')]):
        pgn=f'[Date "2026.12.0{i+1}"]\n[Result "{result}"]\n\n1. e4 {["e5","c5","d5"][i]} {result}'
        personal.import_games('local',pgn,player,analysis={'moves':[{'is_player':player=='white','loss':140},{'is_player':player=='black','loss':170}],'findings':[]})
    r=store.evidence('local',losses_only=True,last_games=1,limit=1)
    assert r['coverage']['eligible_games']==2 and r['coverage']['selected_games']==1
    assert sum(i['decisions'] for i in r['coverage']['by_phase'])==r['total']
    assert sum(i['errors_ge120'] for i in r['coverage']['by_phase'])==1
    assert r['items'][0]['loss_cp']==170 and r['coverage']['loss_cp_ge_120']==1
    assert store.evidence('local',losses_only=True,since='2026-12-03')['total']==0
    assert store.opening_summary('local',limit=1)['coverage_by_side']['black']['losses']==1


def test_confirmed_plan_and_finish(monkeypatch):
    import codebuddy_agent_sdk as sdk
    async def fake(**kw):
        assert json.loads(kw['prompt'])['confirmed_research_plan']=='只查本地'
        assert kw['options'].tools==[]
        tools=kw['options'].mcp_servers['personal-coach']['server'].tools
        assert 'organize_materials' in tools
        await agent.finish_search(next(iter(agent.ACTIVE)))
        item=await tools['get_user_profile'].handler({})
        assert '停止' in item['content'][0]['text'] or '结束' in item['content'][0]['text']
        yield sdk.AssistantMessage(content=[sdk.TextBlock(text='已根据现有材料回答')],model=agent.MODEL)
    monkeypatch.setattr(sdk,'query',fake)
    async def run():
        response=await agent.ask(agent.Ask(message='找资料',interactive=True,research_plan='只查本地'))
        return [json.loads(e) async for e in response.body_iterator]
    events=asyncio.run(run())
    assert events[-1]['type']=='done',events[-2:]


def test_probe_only(monkeypatch):
    from src import learning_tasks
    async def fake(url):return 'compatible'
    monkeypatch.setattr(learning_tasks,'probe_video',fake)
    r=store.resource('local','video','sample','https://www.bilibili.com/video/BV1234567890')
    assert asyncio.run(learning_api.probe_resource(r['id'],True))['decision']=='compatible'
    assert db.one('SELECT COUNT(*) n FROM coach_job')['n']==0


def test_saved_research_course_and_marks():
    cid=agent.new_conversation()['id']
    resources=[store.resource('local','article',str(i),source_id=str(i)) for i in range(4)]
    agent.message(cid,'assistant','研究结果',{'resources':resources})
    mid=agent.conversation(cid)['messages'][0]['id']
    args=dict(message_id=mid,title='学习')
    saved=learning_api.save_research(learning_api.SaveResearch(**args))
    assert saved['count']==4
    ids=[r['id'] for r in resources[::-1]]
    with pytest.raises(learning_api.HTTPException):
        learning_api.save_research(learning_api.SaveResearch(**args,course=True,ordered_ids=ids))
    course=learning_api.save_research(learning_api.SaveResearch(**args,course=True,confirmed=True,ordered_ids=ids))
    assert [r['id'] for r in store.get_resource('local',course['id'])['materials']]==ids
    for event in ('favorite','review'):
        learning_api.resource_state(ids[0],learning_api.ResourceState(event=event))
    library=learning_api.library()
    agent.delete_conversation(cid,confirmed=True)
    assert store.get_resource('local',saved['id'])['materials']==resources
    assert len(library['items'])==3
    assert library['states'][ids[0]]=={'favorite':True,'state':'review'}


def test_only_fresh_verified_download_can_be_released(tmp_path,monkeypatch):
    import hashlib
    from src import learning_tasks,video_intake,tutorial_page
    monkeypatch.setattr(video_intake,'CACHE',tmp_path/'cache')
    monkeypatch.setattr(tutorial_page,'PAGES',tmp_path/'pages')
    key='a'*24
    folder=video_intake.CACHE/key
    page=tutorial_page.PAGES/key
    folder.mkdir(parents=True)
    page.mkdir(parents=True)
    video=folder/'video.mp4'
    video.write_bytes(b'fixture')
    sha=hashlib.sha256(video.read_bytes()).hexdigest()
    media=dict(fresh_download=True,file=video.name,sha256=sha,media_completeness={'status':'duration_verified'})
    (folder/'media.json').write_text(json.dumps(media))
    (folder/'lock.sqlite').touch()
    (folder/'transcript.json').write_text('{}')
    (page/'meta.json').write_text(json.dumps({'media_sha256':sha}))
    for name in ('alignment.json','tutorial-data.json'):(page/name).write_text('{}')
    result=dict(id=key,cached=False,status='completed',media=media)
    tutorial=dict(artifact_id=key)
    for change in [dict(cached=True),dict(status='partial'),dict(media=dict(media,file='../video.mp4')),dict(media=dict(media,fresh_download=False))]:
        assert not learning_tasks.release_download({**result,**change},tutorial)
        assert video.is_file()
    assert learning_tasks.release_download(result,tutorial)
    assert not video.exists() and (folder/'transcript.json').is_file()


def test_corrected_subtitles_do_not_replace_original_or_cross_media(tmp_path,monkeypatch):
    from src import tutorial_align as ta
    key='b'*24
    monkeypatch.setattr(ta,'ROOT',tmp_path)
    monkeypatch.setattr(ta,'INTAKE_DIR',tmp_path/'data/video-intake')
    monkeypatch.setattr(ta,'PARSE_DIR',tmp_path/'parses')
    folder=ta.INTAKE_DIR/key
    corrected=tmp_path/'data/term-fixes'/key
    graph=ta.PARSE_DIR/'abc'/'result'
    for p in (folder,corrected,graph):p.mkdir(parents=True)
    (graph/'graph.json').write_text('{"nodes":[]}')
    (folder/'media.json').write_text('{"sha256":"abc"}')
    original=dict(source='faster-whisper',media_sha256='abc',segments=[dict(id='1',text='old')])
    (folder/'transcript.json').write_text(json.dumps(original))
    for sha,expected in [('abc','fixed'),('xyz','old')]:
        (corrected/'transcript.corrected.json').write_text(json.dumps(dict(media_sha256=sha,segments=[dict(id='1',text_original='old',text='fixed')])))
        assert ta.load_inputs(key)[1][0]['text']==expected
    assert json.loads((folder/'transcript.json').read_text())==original


def test_explicit_preferences_only():
    assert cc.explicit_preference('以后优先推荐视频')
    for text in ('我这次只看中文','我喜欢这个吗？','我喜欢视频，但这周看文章','我想学开局','我喜欢视频但不要记住'):
        assert cc.explicit_preference(text) is None


def test_engine_line_board_uses_real_start(monkeypatch):
    import chess
    from src import engine_service
    monkeypatch.setattr(engine_service,'analyse_position',lambda *a,**kw:dict(fen=chess.STARTING_FEN,pv_uci=['e2e4','c7c5']))
    r=invoke(toolset(),'read_engine_result',fen=chess.STARTING_FEN)
    session=learning_api.resource_board(r['resources'][0]['id'])
    assert session['selected_id']=='root'
    assert {n['uci'] for n in session['nodes'].values()}=={None,'e2e4','c7c5'}

def test_intro_and_video_intents():
    assert cc.tool_set('介绍一下斯堪的纳维亚防御。',{})=={'search_opening_knowledge'}
    assert not cc.quick_opening('介绍一下我的常用开局')
    assert cc.bili_videos('帮我找一些 B 站讲解伦敦体系的视频，按知识点整理。')
    assert not cc.bili_videos('找B站视频和相关文章')


def test_bili_dedup_prefers_local_and_keeps_chapters():
    url='https://www.bilibili.com/video/BV12345?p=1'
    web=dict(kind='video',id='w',url='https://bilibili.com/video/BV12345/',title='视频')
    local=dict(kind='tutorial',id='l',url=url,title='教程')
    rows=[web,local,dict(local,id='c',start_s=5),dict(local,id='p',url=url[:-1]+'2')]
    ratings={}
    tools=toolset(candidates={r['id']:r for r in rows},ratings=ratings)
    pick=dict(ref='https://www.bilibili.com/video/BV12345',topic='伦敦体系',tier='priority',reason='入门')
    result=invoke(tools,'organize_materials',items=[pick,dict(pick,ref='fake')])
    assert result['selected']==1 and result['skipped']==['fake']
    cards=cc.select_resources(rows,'',ratings)
    assert cards[0]['id']=='l' and cards[0]['tier']=='priority'
    assert {r['id'] for r in cards}=={'l','c','p'}


def test_search_pages_are_not_direct_videos():
    assert cc.link_kind('https://bilibili.com/read/cv123')=='web'
    assert cc.link_kind('https://m.bilibili.com/video/BV1zkmMBkE19/')=='video'
    assert cc.link_kind('https://www.youtube.com/@teacher')=='web'
    assert cc.link_kind('https://www.youtube.com/watch?v=sample')=='video'


def test_combined_opening_replays_and_preserves_alternatives():
    from src import coach_research as cr
    lines=[dict(kind='opening',title=name,pgn=pgn) for name,pgn in [
        ('base','1. e4 d5'),('queen','1. e4 d5 2. exd5 Qxd5'),('knight','1. e4 d5 2. exd5 Nf6')]]
    item=cr.combined(lines+lines,'local')
    assert item['line_count']==3
    store.save_candidates('local',[item])
    board=learning_api.resource_board(item['id'])
    assert board['selected_id']==board['root_id']
    assert len(board['nodes'])==6
    assert any(len(x['children'])==2 for x in board['nodes'].values())


def test_memory_proposals_never_write():
    row=personal.save_memory('local','preference','读中文')
    commands=[]
    tools,_=agent.register_tools({},lambda *a,**k:None,commands.append,'local')
    t=tools['server'].tools
    result=invoke(t,'propose_memory',operation='edit',memory_id=row['id'],text='优先英文')
    assert result['status']=='awaiting_confirmation'
    assert commands[0]['previous']['revision']==1
    invoke(t,'propose_memory',operation='delete',memory_id=row['id'])
    assert personal.memories('local')[0]['text']=='读中文'
    assert asyncio.run(t['propose_memory'].handler({'operation':'delete','memory_id':'invalid'}))['isError']


def test_study_windows_and_course_materials():
    from src import coach_research as cr
    cid=agent.new_conversation()['id']
    items=[store.resource('local',k,k,source_id=str(i)) for i,k in enumerate(('article','opening','article','tutorial'))]
    agent.message(cid,'assistant','结果',{'resources':items})
    assert cr.previous_reference(cid,'第二篇文章说了什么')['source_id']=='2'
    assert cr.previous_reference(cid,'第三篇文章')['missing']
    mid=agent.conversation(cid)['messages'][0]['id']
    data=learning_api.SaveResearch(message_id=mid,title='测试课程',course=True,confirmed=True,
        ordered_ids=[x['id'] for x in items],lesson_numbers=[1,2,1,2])
    saved=learning_api.save_research(data)
    assert [x['lesson'] for x in learning_api.resource(saved['id'])['materials']]==[1,1,2,2]
    learning_api.resource_state(items[0]['id'],learning_api.ResourceState(event='learned'))
    review=store.study_review('local','2026-12-15')
    assert review['courses'][0]['marked_learned']==1
    assert review['periods'][0]['since']=='2026-11-18'
    assert review['periods'][1]['until']=='2026-11-17'


def test_video_index_and_no_gain():
    from src import coach_research as cr
    rows=cr.video_index('local',['伦敦体系','伦敦系统'])
    assert rows and all('伦敦' in r['title'] for r in rows)
    assert not cr.video_index('local',[])
    monitor=cr.Coverage()
    for i in range(4):
        result=monitor.checkpoint({'1':dict(kind='video',title='测试')},'WebSearch',{'query':str(i)},{})
    assert result['consecutive_no_gain']==3
    assert '整理' in result['next_step']


def test_exact_position_fen_query_is_not_keyword():
    import chess
    personal.import_games('local','1. d4 d5 2. Bf4 *','white')
    board=chess.Board()
    for san in ('d4','d5','Bf4'):board.push_san(san)
    result=invoke(toolset(),'search_user_positions',query=board.fen(),fen=board.fen(),limit=10)
    assert result['returned_exact_games']==1


def test_auto_memory_edit_and_delete_drop_stale_context():
    from src import coach_research as cr
    cid=agent.new_conversation()['id']
    pref=personal.save_memory('local','preference','我更喜欢英文教程')
    agent.message(cid,'user','我更喜欢英文教程',{'preference_record':pref})
    assert store.context_history(cid)['recent']
    assert cr.memory_conflict('我更喜欢中文教程',personal.memories('local'))
    pref=personal.save_memory('local','preference','中文教程',pref['id'])
    assert not store.context_history(cid)['recent']
    agent.message(cid,'assistant','中文教程',{'preference_record':pref})
    personal.delete_memory('local',pref['id'])
    assert not store.context_history(cid)['recent']


def test_coverage_unanalysed_is_not_zero_error():
    personal.import_games('local','[Date "2026.12.01"]\n[Result "0-1"]\n\n1. d4 d5 0-1','white')
    coverage=store.evidence('local',last_games=10,losses_only=True)['coverage']
    assert coverage['unanalysed_games']==len(coverage['unanalysed_ids'])==1
    assert not coverage['by_phase'] and coverage['analysed_games']==0


def test_saved_materials_recover_after_chat_removed():
    cid=agent.new_conversation()['id']
    items=[store.resource('local','article','兵形案例',source_id='testbook')]
    agent.message(cid,'assistant','先看兵形',{'resources':items})
    mid=agent.conversation(cid)['messages'][0]['id']
    saved=learning_api.save_research(learning_api.SaveResearch(message_id=mid,title='案例合集'))
    agent.delete_conversation(cid,confirmed=True)
    rows={}
    server,_=agent.register_tools({},lambda *a,**kw:None,lambda cmd:None,'local',
        emit_resource=lambda r:rows.setdefault(r['id'],r),candidates=rows)
    t=server['server'].tools
    match=invoke(t,'get_conversation_message',query='案例合集')['items'][0]
    assert match['message_id']=='saved:'+saved['id']
    assert invoke(t,'get_conversation_message',message_id=match['message_id'])['content']=='先看兵形'
    assert list(rows)==[items[0]['id']]


def test_position_count_across_pages():
    import chess
    for m in ['d5','Nf6','f5']:
        personal.import_games('local','1. d4 '+m+' *','white')
    board=chess.Board()
    board.push_san('d4')
    pages=[invoke(toolset(),'search_user_positions',fen=board.fen(),limit=1,offset=i) for i in range(3)]
    assert {p['total_exact_games'] for p in pages}=={3}
    assert len({p['items'][0]['game_id'] for p in pages})==3

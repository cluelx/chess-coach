"""Local contracts for coach routing. Live coverage is a separate browser gate."""
import asyncio
import json
import pytest
from src import coach_agent as agent,coach_aux as aux,db,learning_system as ls,personal


@pytest.fixture(autouse=True)
def isolated(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'DB_PATH',str(tmp_path/'agent-iteration.db'))
    db.init_db()
    personal.migrate()
    db.ensure_learner('local')


def test_fallback_and_explicit_web_scope():
    assert aux.local_only('只使用本地资源。')
    assert aux.local_only('不要联网找视频。')
    assert not aux.local_only('请联网搜索伦敦体系')
    assert aux.rule('找几个伦敦体系视频',{}).intent=='video'
    assert aux.rule('制定两天学习计划',{}).intent=='plan'
    result,meta=asyncio.run(aux.interpret('这步怎么走',{'fen':'fixture'},{},[],None,aux.ModelSettings(assistant_enabled=False)))
    assert result.intent=='position' and result.rewritten=='这步怎么走'
    assert meta['status']=='disabled' and meta['actual_model'] is None


def test_unknown_ids_and_malformed_json_fallback(monkeypatch):
    import codebuddy_agent_sdk as sdk
    async def fake(**kw):
        assert kw['options'].tools==[] and kw['options'].mcp_servers=={}
        assert kw['options'].effort=='low' and kw['options'].model==aux.DEFAULT
        assert 'original' in json.loads(kw['prompt'])
        yield sdk.AssistantMessage(content=[],model=aux.DEFAULT)
        yield sdk.ResultMessage('success',20,8,False,1,'fixture',structured_output={'intent':'video','deliverable':'视频链接',
            'rewritten':'查第二条','references':['fake','known'],'title':'伦敦体系视频'})
    monkeypatch.setattr(sdk,'query',fake)
    r,metrics=asyncio.run(aux.interpret('查第二条',{}, {},[{'id':'known','title':'第二条','kind':'video'}],None,aux.ModelSettings()))
    assert r.references==['known'] and metrics['actual_model']==aux.DEFAULT and metrics['wall_ms']>=0
    with pytest.raises(ValueError):aux.decode('{"title":"棋谱"} 撒谎',aux.Title)


def test_first_title_is_immutable_after_manual_rename():
    cid=agent.new_conversation()['id']
    assert aux.new_title(cid)
    assert aux.save_first_title(cid,'新手学意大利开局')
    assert not aux.save_first_title(cid,'不可覆盖')
    agent.rename_conversation(cid,agent.RenameIn(title='我手动命名'))
    assert not aux.save_first_title(cid,'也不可覆盖')
    assert ls.conversations('local')['items'][0]['title']=='我手动命名'


@pytest.mark.parametrize('prompt,scope,expected',[
    ('帮我找几个伦敦体系视频','mixed',True),('帮我找几个视频，不联网','mixed',False),
    ('找几个开局视频','local',False),('找几个视频','online',True),
])
def test_interactive_nonresearch_web_permission(monkeypatch,prompt,scope,expected):
    import codebuddy_agent_sdk as sdk
    aux.configure(aux.ModelSettings(assistant_enabled=False))
    async def fake(**kw):
        opts=kw['options']
        payload=json.loads(kw['prompt'])
        assert payload['message']==prompt
        assert not payload.get('confirmed_research_plan')
        assert ('WebSearch' in opts.tools) is expected
        response=await opts.hooks['PreToolUse'][0].hooks[0]({'tool_name':'WebSearch','tool_input':{'query':'伦敦体系'}},None,None)
        assert (response.get('decision')=='block') is not expected
        yield sdk.AssistantMessage(content=[sdk.TextBlock(text='视频示例')],model=aux.DEFAULT)
    monkeypatch.setattr(sdk,'query',fake)
    async def run():
        response=await agent.ask(agent.Ask(message=prompt,resource_scope=scope,interactive=True))
        return [json.loads(v) async for v in response.body_iterator]
    events=asyncio.run(run())
    assert any(e['type']=='interpretation' for e in events)
    assert any(e['type']=='done' for e in events),events[-2:]


from src import coach_media,coach_curate,learning_api
from fastapi import HTTPException


def test_shared_video_identity_and_no_conversion_until_confirmation():
    url='https://m.bilibili.com/video/BV1Se411D7QD?spm_id_from=discard'
    a=ls.resource('local','video','历史伦敦体系',url,source='previous_search')
    b=learning_api.video_resource(learning_api.LinkIn(url='http://www.bilibili.com/video/BV1Se411D7QD/?p=1'))
    c=ls.resource('local','video','在线伦敦体系','https://bilibili.com/video/BV1Se411D7QD',source='WebSearch')
    assert a['id']==b['id']==c['id']
    assert c['url']=='https://www.bilibili.com/video/BV1Se411D7QD?p=1'
    with pytest.raises(HTTPException) as caught:
        asyncio.run(learning_api.video(learning_api.VideoIn(resource_id=c['id'])))
    assert caught.value.status_code==409
    assert not db.one("SELECT 1 FROM coach_job WHERE kind='video_tutorial'")


def test_video_preflight_is_metadata_only(monkeypatch):
    from src import media_runtime,paths
    from types import SimpleNamespace
    monkeypatch.setattr(paths,'has_video_pipeline',lambda:True)
    monkeypatch.setattr(media_runtime,'ffmpeg',lambda:None)
    monkeypatch.setattr(media_runtime,'parser_environment',lambda:SimpleNamespace(model_source='fixture'))
    monkeypatch.setattr(coach_media,'public_bili',lambda _:dict(status='public_metadata',duration_s=99,reason='fixture'))
    link='https://www.bilibili.com/video/BV1Se411D7QD?p=2'
    assert coach_media.conversion_preflight(link,check=False)['can_start'] is False
    out=coach_media.conversion_preflight(link,check=True)
    assert out['can_start'] and out['duration_s']==99 and out['part']==2
    assert coach_media.conversion_preflight('https://youtu.be/ue7iVwKVGXg',check=True)['status']=='unsupported'
    assert coach_media.video_link('https://bilibili.com@other.example/video/BV1Se411D7QD') is None
    assert coach_media.video_link('https://bilibili.com/video/BV1Se411D7QD?p=0') is None
    assert not db.one("SELECT 1 FROM coach_job WHERE kind='video_tutorial'")


def test_curated_cap_honest_low_count_appending():
    rows=[ls.resource('local','video',f'伦敦体系 {i} '+('入门','变例','实战')[i%3],
        f'https://www.bilibili.com/video/BV1Se411D7QD?p={i}',persist=False) for i in range(1,15)]
    ratings={r['id']:{'topic':'基础' if i%2 else '实战','reason':'主题命中','tier':'priority','order':i} for i,r in enumerate(rows)}
    selected=coach_curate.pick(rows,'',ratings,intent='video',aliases=('伦敦体系',),prior=[rows[-1]['id']])
    kept=[r for r in selected if r['tier']=='priority']
    assert len(kept)==10 and kept[0]['id']==rows[-1]['id']
    assert len({r['topic'] for r in kept})>=2 and len(selected)==14
    unknown=ls.resource('local','video','随手一局','https://youtu.be/ue7iVwKVGXg',persist=False)
    short=coach_curate.pick([rows[0],unknown],'',ratings,intent='video',aliases=('伦敦体系',))
    assert [r['id'] for r in short if r['tier']=='priority']==[rows[0]['id']]


from src import academy_assignments as aa,academy_plans as ap,academy_works as aw
from concurrent.futures import ThreadPoolExecutor


def work(parts=4):
    return aw.propose('local',aw.Proposal(title='入门局面示范',kind='lesson',
        parts=[aw.Part(title=f'第 {i+1} 节',text='观察白方中心，比较马的发展。',san='e4 e5 Nf3') for i in range(parts)]))


def test_course_plan_shared_immutable_progress_future_and_versions():
    ls.save_preferences('local',{'minutes_per_day':9},0,'saved')
    d=work()
    ids=[f"work:{d['id']}:1:{x['id']}" for x in d['parts']]
    body=aa.Assignment(kind='work',ref=d['id'],version=1,arrangement='chapters')
    result=aa.assign(body)
    assert result['created'] and len(result['tasks'])==4
    legacy=aa.assign(body)
    assert not legacy['receipt'] and legacy['plan_id']==result['plan_id']
    chapter=ids[-1]
    future=result['tasks'][-1]
    assert future['day']>1
    with ThreadPoolExecutor(max_workers=4) as pool:
        hit=list(pool.map(lambda x:aa.update(aa.Section(key=chapter,step=x,complete=True)),range(4)))
    assert sum(x['updated_plan_tasks'] for x in hit)==1
    assert len({x['completed_at'] for x in hit})==1
    row=ap.plans()['statuses'][future['id']]
    assert row['when']==hit[0]['completed_at'] and row['value']=='completed'
    assert aa.progress(chapter)['plan']['tasks'][0]['date']==future['date']
    assert 'version=1&part=' in ap.resolve(result['plan_id'],future['id'])['route']
    edited=aw.propose('local',aw.Proposal(work_id=d['id'],base=1,kind='lesson',title='第二版',
        parts=[aw.Part(**{**p,'text':'重写说明'}) for p in d['parts']]))
    assert edited['version']==2
    assert '&version=1&' in ap.resolve(result['plan_id'],future['id'])['route']
    assert aa.progress(ids[-1].replace(':1:',':2:'))['progress']=={}
    assert ap.plans()['statuses'][future['id']]['when']==hit[0]['completed_at']
    with pytest.raises(HTTPException):aa.undo(result['receipt'])


def test_small_course_group_assignment_and_undo_preserves_old_history():
    doc=work(2)
    grouped=aa.assign(aa.Assignment(kind='work',ref=doc['id']))
    assert len(grouped['tasks'])==1
    old=grouped['plan_id']
    second=aa.assign(aa.Assignment(kind='first-game',ref='intro',chapters=['first-game:8']))
    assert len(second['tasks'])==1 and not second['created']
    reverted=aa.undo(second['receipt'])
    assert reverted['route']!='/study-plan' and len(ap.plans()['active']['tasks'])==1
    assert len(ap.version(second['plan_id'])['tasks'])==2 and len(ap.version(old)['tasks'])==1
    for p in doc['parts']:
        aa.update(aa.Section(key=f"work:{doc['id']}:1:{p['id']}",complete=True))
    task=ap.plans()['active']['tasks'][0]
    assert ap.plans()['statuses'][task['id']]['value']=='completed'


def test_course_center_reuses_author_progress():
    from src import academy_progress
    sample=aa.field_data()[0]
    r=aa.assign(aa.Assignment(kind='field-guide',ref=sample['id']))
    marked=academy_progress.put(sample['id'],academy_progress.Position(scene=1,step=3,done=True))
    assert marked['updated_plan_tasks']==1
    assert ap.plans()['statuses'][r['tasks'][0]['id']]['value']=='completed'
    assert academy_progress.progress()[sample['id']]['scene']==1

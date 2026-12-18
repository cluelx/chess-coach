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

"""Phase 0–3 regression cases. No network, engine, SDK subprocess or app startup."""
import asyncio
import json

import chess
import pytest

from src import coach_agent as agent, coach_context as cc, db, engine_service
from src import learning_system as store, personal
from src.learning_adapters import Terms


@pytest.fixture(autouse=True)
def isolated(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'DB_PATH',str(tmp_path/'fixture.db'))
    db.init_db()
    personal.migrate()
    db.ensure_learner('local')


def tools(context=None,commands=None,events=None,**kw):
    server,_=agent.register_tools(context or {},
        lambda kind,**data:events.append((kind,data)) if events is not None else None,
        lambda cmd:commands.append(cmd) if commands is not None else None,'local',**kw)
    return server['server'].tools


def invoke(t,name,**args):
    response=asyncio.run(t[name].handler(args))
    return json.loads(response['content'][0]['text'])


def test_board_source_and_atomic_command(monkeypatch):
    commands=[]
    board=chess.Board()
    board.push_uci('e2e4')
    t=tools(dict(initial=chess.STARTING_FEN,history=['e2e4'],fen=board.fen(),revision='1'),commands)
    assert invoke(t,'locate_analysis_node',history=[])['legal_move_count']==20
    assert invoke(t,'locate_analysis_node',history=['e4'])['code']=='tool_error'
    assert len(commands)==1 and commands[0]['history']==[]
    def engine(fen,initial,history,**kw):
        return {'fen':engine_service.replay(initial,history,fen).fen()}
    monkeypatch.setattr(engine_service,'analyse_position',engine)
    for args in ({'history':[]},{'fen':chess.STARTING_FEN},{'initial':chess.STARTING_FEN}):
        assert invoke(t,'read_engine_result',**args)['fen']==chess.STARTING_FEN
    assert invoke(t,'read_engine_result',initial=chess.STARTING_FEN,fen=board.fen())['code']=='tool_error'


def test_history_constraints_and_status():
    cid=agent.new_conversation()['id']
    original='甲'*2000+'。以后不要推荐视频。'+'乙'*2000+'只看文字'
    agent.message(cid,'user',original,{})
    budget=agent.ToolBudget()
    budget.reason='tool_limit'
    agent.message(cid,'assistant','可核查的结论\n\n'+budget.conclusion(),{})
    history=store.context_history(cid)
    assert history['recent'][-1]['content']=='可核查的结论'
    assert history['recent'][0]['content'].endswith('只看文字')
    assert history['constraints_to_verify'][0]['excerpt']=='以后不要推荐视频'
    assert cc.clean('user',budget.conclusion())==budget.conclusion()


def test_fts_filters_order_and_chinese():
    with db.db() as c:
        for id,title,body,kind in [('a','Other','pawn','qa'),('b','Pawn','test','qa'),
                                    ('c','Pawn','孤兵结构','article'),('d','Other','test','qa')]:
            c.execute("INSERT INTO kb_document VALUES(?,?,?,?,?,'{}','v',1)",(id,title,body,kind,'fixture'))
            c.execute('INSERT INTO kb_fts VALUES(?,?,?)',(id,title,body))
    result=store.kb_search('pawn',1,kind='qa')
    assert result['total']==2 and result['items'][0]['id']=='b'
    assert store.kb_search('pawn',1,1,kind='qa')['items'][0]['id']=='a'
    assert store.kb_search('孤兵',expansion=Terms().expand_query('孤兵'))['total']==1


def test_cache_and_projection():
    events=[]
    t=tools(events=events)
    profile=invoke(t,'get_user_profile',include_tasks=True,include_openings=True)
    assert profile['pending_tasks']==[] and profile['openings']['total']==0
    assert invoke(t,'get_user_category_stats')==profile['categories']
    assert events[-1][1]['cache_hit']
    assert invoke(tools(resource_scope='online'),'search_opening_knowledge',query='Italian')['status']=='scope_disabled'


def test_resource_selection_and_identity():
    items=[store.resource('local','video',str(i),'https://example.org/video/'+str(i//2),source_id=str(i),persist=False)
           for i in range(10)]
    assert db.one('SELECT count(*) n FROM learning_resource')['n']==0
    selected=cc.select_resources(items,items[-1]['id'])
    assert len(selected)==5 and len({r['url'] for r in selected})==5
    assert selected[0]['id']==items[-1]['id']
    assert len({store.resource('local','game','例',source_id='g',ply=i)['id'] for i in (1,2)})==2


@pytest.mark.parametrize('question,required',[
    ('我的开局胜率','get_user_opening_summary'),('视频教程','search_local_tutorials'),
    ('战术题练习','recommend_puzzles'),('复盘这步','get_review_comparison'),
    ('结合开局制定计划','propose_plan_update'),('继续','get_conversation_message')])
def test_route(question,required):
    visible=cc.tool_set(question,{})
    t=tools(visible=visible)
    assert required in t
    assert (len(t)==29 and 'propose_memory' in t) if visible is None else len(t)<29


def test_sdk_error_before_yield(monkeypatch):
    import codebuddy_agent_sdk as sdk
    from codebuddy_agent_sdk._errors import ExecutionError
    async def query(**kw):
        raise ExecutionError(['Max turns (12) exceeded'],'error_max_turns')
        yield
    monkeypatch.setattr(sdk,'query',query)
    async def run():
        response=await agent.ask(agent.Ask(message='测试'))
        return [json.loads(e) async for e in response.body_iterator]
    events=asyncio.run(run())
    result=json.loads(db.one('SELECT result FROM coach_job WHERE id=?',(events[0]['run_id'],))['result'])
    assert result['answer_status']=='partial'
    assert result['budget']['stop_reason']=='sdk_turn_limit'
    assert store.context_history(events[0]['conversation_id'])['recent'][-1]['role']=='user'



def test_metric_denominators():
    personal.import_games('local','1. e4 e5 2. Nf3 *','white',analysis={
        'moves':[{'is_player':True,'loss':150,'classification':'normal'},
                 {'is_player':False,'loss':200},
                 {'is_player':True,'loss':2,'classification':'mistake'}],
        'findings':[{'ply':1,'motif':'fork'}]})
    phase=store.category_stats('local')['items'][0]
    assert phase['samples']==2 and phase['error_moves']==phase['classified_errors']==1
    assert store.opening_summary('local')['items'][0]['error_moves']==1
    metrics=personal.profile('local')['metrics']
    assert metrics[0]['error_count']==1
    assert metrics[3]['observed_events']==1 and metrics[3]['error_rate'] is None


def test_agent_keeps_all_candidates_without_claiming_endorsement(monkeypatch):
    import codebuddy_agent_sdk as sdk
    async def query(**kw):
        opts=kw['options']
        await opts.hooks['PostToolUse'][0].hooks[0]({'tool_name':'WebSearch',
            'tool_response':{'items':[dict(title='source '+str(i),url='https://example.org/'+str(i)) for i in range(8)]}},'a',{})
        assert db.one('SELECT count(*) n FROM learning_resource')['n']==0
        yield sdk.AssistantMessage(content=[sdk.TextBlock(text='https://example.org/7')],model=agent.MODEL)
    monkeypatch.setattr(sdk,'query',query)
    async def run():
        response=await agent.ask(agent.Ask(message='资料'))
        return [json.loads(e) async for e in response.body_iterator]
    events=asyncio.run(run())
    selected=[e['resource'] for e in events if e['type']=='resource']
    assert len(selected)==8 and selected[0]['url'].endswith('/7')
    assert db.one('SELECT count(*) n FROM learning_resource')['n']==8
    assert selected[0]['tier']=='mentioned' and selected[-1]['tier']=='candidate'
    saved=json.loads(db.one("SELECT context FROM coach_message WHERE role='assistant'")['context'])
    assert saved['resources']==selected



def test_projection_keeps_source_and_proposal_refs():
    data={'items':[{'name':n,'source':'book'} for n in ('one','two')],
          'resources':[{'kind':'opening','id':i} for i in ('a','b')]}
    result=cc.project(data)
    assert result['shared_item_fields']=={'source':'book'}
    assert [r['resource_id'] for r in result['items']]==['a','b']
    budget=agent.ToolBudget()
    budget.remember('search_opening_knowledge',result)
    assert budget.results[0]['resource_ids']==['a','b']

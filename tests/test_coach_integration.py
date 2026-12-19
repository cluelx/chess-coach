"""Regression contracts for the three integration stages. All databases are isolated."""
import asyncio
import copy
import json
import runpy
import sqlite3
from unittest.mock import patch
import chess
import chess.engine
import pytest
from src import analysis_contract as contract,db,personal,engine,review,coach_agent,coach_api

PGN='[Event "Test"]\n[White "Me"]\n[Black "Other"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bc4 Nf6 4. d3 d6 *'


@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.setattr(db,"DB_PATH",str(tmp_path/"test.db"))
    db.init_db();personal.migrate()
    yield
    assert not coach_agent.ACTIVE
    assert not coach_api.JOBS


def analyse(pgn=PGN):
    return review.analyze_pgn(pgn,player_color="white",engine_depth=0)


def save_game(lid="local"):
    a=analyse();rid=db.save_review(lid,{"headers":a["headers"]},PGN,"white",0,a)
    personal.import_games(lid,PGN,"white",review_id=rid,analysis=a)
    return rid,a


def test_initial_review_never_runs_decode(monkeypatch):
    from src import decode_saved
    monkeypatch.setattr(review,'_rule_points',lambda *a:[{'ply':1}])
    monkeypatch.setattr(decode_saved,'decode_analysis',lambda *a,**k:pytest.fail('automatic Decode'))
    result=analyse()
    assert result['turning_points']==[{'ply':1}]


def test_opening_review_only_reads_cached_decode(store,monkeypatch):
    from src import decode_saved
    rid,_=save_game()
    monkeypatch.setattr(decode_saved,'decode_review',lambda *a,**k:pytest.fail('opening review ran Decode'))
    assert coach_api.decision(rid,1,cached_only=True)['status']=='not_decoded'
    standard={'generation':'stored_pv_no_search','status':'ok','lines':[{'san':['e4']}]}
    coach_api.save_comparison(rid,1,{}, {'standard':standard})
    assert coach_api.decision(rid,1,cached_only=True)['lines']==standard['lines']


def test_migration_backup_and_idempotence(store):
    path=db.DB_PATH+".before-coach-v1.bak"
    with sqlite3.connect(path) as c:
        assert c.execute("SELECT count(*) FROM puzzle").fetchone()[0]==0
        assert not c.execute("SELECT 1 FROM sqlite_master WHERE name='personal_game'").fetchone()
    personal.migrate()
    assert db.one("SELECT COUNT(*) n FROM coach_migration")["n"]==1


def test_batch_dedup_headers_and_incremental(store):
    r=personal.import_games("local",PGN+"\n\n"+PGN.replace('Test','OtherEvent'),"white")
    assert (r["imported"],r["duplicates"])==(1,1)
    assert personal.import_games("local",PGN,"white")["duplicates"]==1
    assert db.one("SELECT COUNT(*) n FROM personal_position")["n"]==9
    assert personal.profile("local")["metrics"][0]["status"]=="insufficient_evidence"
    conflict=personal.import_games("local",PGN,"black")
    assert conflict["errors"] and not conflict["game_ids"]


def test_illegal_games_are_isolated(store):
    r=personal.import_games("local",'1. e4 e5 2. e9 *',"white")
    assert r["errors"] and r["imported"]==0
    with pytest.raises(ValueError):personal.parse_batch(PGN,"auto")


def test_memory_revisions_delete_and_user_scope(store):
    m=personal.save_memory("local","goal","改善残局技术")
    personal.save_memory("local","goal","多练车兵残局",m["id"])
    assert personal.memories("local","残局")[0]["revision"]==2
    assert db.one("SELECT COUNT(*) n FROM personal_memory_revision")["n"]==1
    with pytest.raises(ValueError):personal.delete_memory("other",m["id"])
    personal.delete_memory("local",m["id"])
    assert not personal.memories("local")
    assert db.one("SELECT COUNT(*) n FROM personal_memory_revision")["n"]==0


def test_history_position_matching_and_scope(store):
    personal.import_games("local",PGN,"white")
    result=personal.search_positions("local",fen=chess.STARTING_FEN)
    assert result["items"][0]["ply"]==0
    assert result["items"][0]["score_components"]["exact"]==10
    assert not personal.search_positions("other",fen=chess.STARTING_FEN)["items"]
    assert not personal.search_positions("local",query="not-a-real-opening")["items"]


def test_profile_requires_multiple_games_and_does_not_count_reanalysis(store):
    rid,a=save_game()
    # Synthetic engine evidence, clearly marked by this fixture, for aggregate rules.
    for m in a["moves"]:
        if m["is_player"]:m.update(loss=200,tag="mistake")
    personal.import_games("local",PGN,"white",review_id=rid,analysis=a)
    one=personal.profile("local")["metrics"][0]
    assert one["affected_games"]==1 and one["status"]=="insufficient_evidence"
    personal.import_games("local",PGN,"white",review_id=rid,analysis=a)
    assert personal.profile("local")["metrics"][0]["samples"]==one["samples"]
    for variation in ('1. d4 d5 2. c4 e6 3. Nc3 Nf6 4. Bg5 Be7 *','1. c4 e5 2. Nc3 Nf6 3. g3 d5 4. cxd5 Nxd5 *'):
        b=analyse(variation)
        for m in b["moves"]:
            if m["is_player"]:m.update(loss=180,tag="mistake")
        personal.import_games("local",variation,"white",analysis=b)
    p=personal.profile("local")
    assert p["metrics"][0]["status"]=="candidate"
    assert p["metrics"][0]["affected_games"]==3
    assert 0<p["metrics"][0]["confidence"]<1
    assert p["metrics"][-1]["status"]=="insufficient_evidence"
    assert all(e["position_id"] and e["game_id"] for e in p["metrics"][0]["evidence"])


def test_engine_keeps_all_multipv_and_long_pv():
    b=chess.Board();path=[]
    for san in ['e4','e5','Nf3','Nc6','Bc4','Nf6','d3','d6','O-O','Be7']:
        path.append(b.parse_san(san));b.push(path[-1])
    infos=[{"pv":path,"depth":10,"score":chess.engine.PovScore(chess.engine.Cp(20),chess.WHITE)},
           {"pv":[chess.Move.from_uci("d2d4")],"depth":10,"score":chess.engine.PovScore(chess.engine.Cp(10),chess.WHITE)}]
    class Fake:
        id={"name":"test"}
        def analyse(self,*a,**k):return infos
    with patch.object(engine,"_get",return_value=Fake()):
        r=engine.analyse_positions([chess.STARTING_FEN],multipv=2,depth=10)[0]
    assert len(r["pv_uci"])==10 and len(r["candidates"])==2
    assert json.loads(json.dumps(r))["candidates"][0]["score"]["cp"]==20


def standard_fixture():
    concept={"name":"pawn_test","text":"兵形变化","family":"pawns","intervals":[
        {"start_ply":1,"end_ply":4,"onset":"appeared","displayable":True,"validation":{"status":"supported","verified_at_ply":2}}]}
    rows=[{"san":["e4","e5","Nf3","Nc6"],"concepts":[concept],"events":[]},
          {"san":["d4","d5","c4","e6"],"concepts":[concept],"events":[]}]
    raw={"status":"ok","round_events":{"main":rows,"positive":[rows[0]]*6},"quality":{"errors":[]}}
    return raw


def test_dual_pv_projection_no_mutation_and_traceable_nodes():
    raw=standard_fixture();original=copy.deepcopy(raw)
    result=contract.comparison(chess.STARTING_FEN,raw,weaknesses=["pawns"])
    assert raw==original
    assert len(result["lines"])==2
    assert result["lines"][0]["uci"][0]=="d2d4"
    assert result["lines"][1]["uci"][0]=="e2e4"
    for line in result["lines"]:
        assert len(line["key_nodes"])<=3
        assert line["key_nodes"][0]["score_components"]["user_relevance"]==3
        assert line["key_nodes"][0]["fen"]==line["positions"][2]["fen"]
        assert line["hypothetical"]


def test_unknown_concepts_not_promoted():
    raw=standard_fixture();raw["round_events"]["main"][0]["concepts"][0]["intervals"][0]["displayable"]=False
    result=contract.comparison(chess.STARTING_FEN,raw)
    assert not result["lines"][1]["key_nodes"]


def test_saved_comparison_separates_actual_continuation(store):
    rid,a=save_game();b=chess.Board(a["moves"][0]["fen"]);b.push_uci("d2d4")
    a["moves"][0].update(best={"pv_uci":["d2d4","d7d5"]},pv_after=["c7c5"])
    result=contract.review_decision(a,1)
    assert result["lines"][0]["uci"]==["e2e4","c7c5"]
    assert result["actual_game_continuation"][:2]==["e2e4","e7e5"]
    assert result["pv_completeness"]=="legacy_may_be_truncated"


@pytest.fixture
def client(store,monkeypatch,tmp_path):
    monkeypatch.setenv("CHESS_COACH_LOG_DIR",str(tmp_path/"logs"))
    from src.app import app
    from src import coach
    coach.init()
    from fastapi.testclient import TestClient
    with TestClient(app) as client:yield client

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



def test_api_confirmation_and_backward_compatibility(client):
    assert client.get("/api/bootstrap").status_code==200
    assert client.post("/api/coach-v1/history/import",json={"pgn":PGN}).status_code==409
    assert client.post("/api/coach-v1/history/preview",json={"pgn":PGN}).json()["new"]==1
    imported=client.post("/api/coach-v1/history/import",json={"pgn":PGN,"confirmed":True}).json()
    assert imported["imported"]==1
    assert client.post("/api/coach-v1/history/analyse",json={"game_ids":imported["game_ids"]}).status_code==409
    assert client.post("/api/coach-v1/memories",json={"kind":"goal","text":"test"}).status_code==409
    assert client.get("/api/coach-v1/profile").status_code==200


def test_saved_decision_api_and_raw_visibility(client):
    rid,a=save_game()
    assert client.get(f"/api/coach-v1/reviews/{rid}/decisions/1").json()["lines"]
    assert client.get(f"/api/coach-v1/reviews/{rid}/decisions/999").status_code==400
    assert client.get(f"/api/coach-v1/reviews/{rid}/decisions/1/raw").json()["review_move"]["uci"]=="e2e4"
    assert client.get("/api/coach-v1/reviews/999/decisions/1").status_code==404


def test_agent_uses_real_sdk_tools_and_only_validated_ui(store):
    rid,a=save_game();events=[];commands=[]
    ctx=coach_agent.validate_context(coach_agent.Context(route="#/review",revision="5",review_id=rid,initial=chess.STARTING_FEN,fen=chess.STARTING_FEN))
    server,names=coach_agent.register_tools(ctx,lambda kind,**data:events.append({"kind":kind,**data}),commands.append,"local")
    assert len(names)==29 and any(n.endswith("__propose_memory") for n in names) and not any("Bash" in n or "download" in n for n in names)
    handlers=server["server"].tools
    async def run():
        result=await handlers["get_current_position"].handler({});assert not result.get("isError")
        invalid=await handlers["request_ui_operation"].handler({"action":"eval","ply":1});assert invalid["isError"]
        good=await handlers["request_ui_operation"].handler({"action":"jump_ply","ply":2});assert not good.get("isError")
        bad=await handlers["request_ui_operation"].handler({"action":"jump_ply","ply":999});assert bad["isError"]
    asyncio.run(run())
    assert len(commands)==1 and commands[0]["ply"]==2
    assert any(e["kind"]=="tool_failed" and "elapsed_ms" in e for e in events)


def test_agent_opens_full_pgn_tree_and_rejects_illegal_supplied_moves(store):
    pgn='1. e4 (1. d4 d5) e5 *'
    a=analyse(pgn)
    rid=db.save_review('local',{'headers':a['headers']},pgn,'white',0,a)
    commands=[]
    ctx=coach_agent.validate_context(coach_agent.Context(route='#/review',revision='r',review_id=rid,
        ply=1,initial=chess.STARTING_FEN,history=['e2e4']))
    server,_=coach_agent.register_tools(ctx,lambda *a,**k:None,commands.append,'local')
    async def run():
        good=await server['server'].tools['open_analysis_board'].handler({'source_type':'current'})
        assert not good.get('isError')
        bad=await server['server'].tools['open_analysis_board'].handler({'source_type':'pgn','pgn':'1. e4 e9 *'})
        assert bad.get('isError')
    asyncio.run(run())
    assert len(commands)==1
    tree=commands[0]['session']
    assert len(tree['nodes'])==5 and tree['source']['pgn']==pgn
    assert tree['nodes'][tree['selected_id']]['uci']=='e2e4'


def test_context_rejects_mismatched_game_or_illegal_fen(store):
    rid,_=save_game()
    with pytest.raises(ValueError):coach_agent.validate_context(coach_agent.Context(review_id=rid,ply=1,initial=chess.STARTING_FEN,history=["d2d4"]))
    with pytest.raises(ValueError):coach_agent.validate_context(coach_agent.Context(fen="invalid"))


def test_agent_stream_session_delta_and_fixed_model(legacy_client,monkeypatch):
    client = legacy_client
    import codebuddy_agent_sdk as sdk
    async def query(**kwargs):
        opts=kwargs["options"]
        assert opts.model==coach_agent.MODEL and opts.tools==['WebSearch','WebFetch'] and not opts.persist_session
        assert all(t.startswith("mcp__personal-coach__") or t in ('WebSearch','WebFetch') for t in opts.allowed_tools)
        yield sdk.StreamEvent(uuid="x",session_id="s",event={"delta":{"type":"text_delta","text":"真实"}})
        yield sdk.AssistantMessage(content=[sdk.TextBlock(text="真实工具证据回答")],model=coach_agent.MODEL)
    monkeypatch.setattr(sdk,"query",query)
    response=client.post("/api/coach-v1/agent",json={"message":"当前局面？"})
    events=[json.loads(x) for x in response.text.splitlines()]
    assert any(e["type"]=="delta" for e in events)
    assert events[-1]["type"]=="done"
    cid=events[0]["conversation_id"]
    assert len(client.get("/api/coach-v1/conversations/"+cid).json()["messages"])==2
    assert personal.profile("local")["memories"]==[]
    assert not coach_agent.ACTIVE


def test_agent_error_is_persisted(legacy_client,monkeypatch):
    client = legacy_client
    import codebuddy_agent_sdk as sdk
    async def query(**kwargs):
        raise RuntimeError("Authentication required")
        yield
    monkeypatch.setattr(sdk,"query",query)
    events=[json.loads(x) for x in client.post("/api/coach-v1/agent",json={"message":"问题"}).text.splitlines()]
    assert events[-1]["type"]=="error"
    assert events[-1]["error"]["code"]=="auth_required"
    assert not events[-1]["error"]["retryable"]
    assert db.one("SELECT status FROM coach_job ORDER BY created_at DESC LIMIT 1")["status"]=="failed"


@pytest.mark.parametrize("assistant",[False,True])
def test_sdk_auth_error_events_show_reauthorization(legacy_client,monkeypatch,assistant):
    client = legacy_client
    import codebuddy_agent_sdk as sdk
    from src import coach_auth
    monkeypatch.setattr(coach_auth,"STATE",{"status":"unknown"})
    async def query(**kwargs):
        if assistant:
            yield sdk.AssistantMessage(content=[sdk.TextBlock(text="401 Unauthorized")],model=coach_agent.MODEL,error="authentication_failed")
        else:
            yield sdk.ErrorMessage(error="401 Unauthorized")
    monkeypatch.setattr(sdk,"query",query)
    events=[json.loads(x) for x in client.post("/api/coach-v1/agent",json={"message":"问题"}).text.splitlines()]
    assert events[-1]["error"]["code"]=="auth_required"
    assert client.get("/api/coach-v1/auth").json()["status"]=="auth_required"
    assert len(client.get("/api/coach-v1/conversations/"+events[0]["conversation_id"]).json()["messages"])==1


def test_job_cancellation_and_incremental_skip(store,monkeypatch):
    game_id=personal.import_games("local",PGN,"white")["game_ids"][0]
    entered=asyncio.Event();cleaned=asyncio.Event()
    async def compute(*a,**k):
        try:entered.set();await asyncio.Event().wait()
        finally:cleaned.set()
    monkeypatch.setattr(coach_api,"compute",compute)
    async def run():
        body=coach_api.AnalyseIn(game_ids=[game_id],confirmed=True)
        r=await coach_api.start_analysis(body)
        await entered.wait();await coach_api.cancel(r["id"])
        assert cleaned.is_set()
        assert db.one("SELECT status FROM coach_job WHERE id=?",(r["id"],))["status"]=="cancelled"
    asyncio.run(run())


def test_restart_marks_jobs_interrupted(store):
    with db.db() as c:c.execute("INSERT INTO coach_job VALUES('x','local','history_analysis','running','{}','{}',NULL,NULL,0,0)")
    personal.migrate()
    assert db.one("SELECT status FROM coach_job WHERE id='x'")["status"]=="interrupted"


def test_agent_cancel_before_first_sdk_event(store,monkeypatch):
    import codebuddy_agent_sdk as sdk
    async def query(**kwargs):
        await asyncio.Event().wait();yield
    monkeypatch.setattr(sdk,"query",query)
    async def run():
        response=await coach_agent.ask(coach_agent.Ask(message="question"))
        first=json.loads(await anext(response.body_iterator));rid=first["run_id"]
        await coach_agent.cancel(rid)
        rest=[]
        async with asyncio.timeout(2):
            async for line in response.body_iterator:rest.append(json.loads(line))
        assert db.one("SELECT status FROM coach_job WHERE id=?",(rid,))["status"]=="cancelled"
        assert not coach_agent.ACTIVE
    asyncio.run(run())


def test_agent_timeout(legacy_client,monkeypatch):
    client = legacy_client
    import codebuddy_agent_sdk as sdk
    monkeypatch.setattr(coach_agent,"TIMEOUT",.02)
    async def query(**kwargs):
        await asyncio.Event().wait();yield
    monkeypatch.setattr(sdk,"query",query)
    events=[json.loads(x) for x in client.post("/api/coach-v1/agent",json={"message":"question"}).text.splitlines()]
    assert events[-1]['type']=='done'
    assert any(e['type']=='answer' and 'time_limit' in e['text'] for e in events)


def test_process_cancellation_kills_tree(monkeypatch):
    from src import coach_compute
    calls=[]
    class Process:
        returncode=None
        pid=12345
        async def communicate(self,data):await asyncio.Event().wait()
        async def wait(self):self.returncode=-9;return -9
        def kill(self):self.returncode=-9
    process=Process()
    async def create(*args,**kwargs):calls.append(args);return process
    monkeypatch.setattr(coach_compute.asyncio,"create_subprocess_exec",create)
    async def run():
        with pytest.raises(TimeoutError):await coach_compute.compute({"operation":"position"},timeout=.02)
        assert process.returncode is not None
    asyncio.run(run())
    if coach_compute.os.name=="nt":assert "taskkill"==calls[-1][0] and "/T" in calls[-1]


def test_incremental_analysis_skips_completed_games(store,monkeypatch):
    rid,a=save_game()
    game_id=personal.games("local")[0]["id"]
    with db.db() as c:c.execute("UPDATE personal_game SET analysis_depth=10 WHERE id=?",(game_id,))
    async def unexpected(*a,**k):raise AssertionError("不应重复运行引擎")
    monkeypatch.setattr(coach_api,"compute",unexpected)
    async def run():
        job=await coach_api.start_analysis(coach_api.AnalyseIn(game_ids=[game_id],confirmed=True))
        task=coach_api.JOBS[job["id"]];await task
        row=db.one("SELECT status,result FROM coach_job WHERE id=?",(job["id"],))
        assert row["status"]=="completed" and json.loads(row["result"])["skipped"]==[game_id]
    asyncio.run(run())


def test_learning_events_are_idempotent(client):
    payload={"kind":"concept_view","source_key":"event-one","payload":{"concept":"pawns"}}
    assert client.post("/api/coach-v1/learning-events",json=payload).status_code==200
    client.post("/api/coach-v1/learning-events",json=payload)
    assert db.one("SELECT COUNT(*) n FROM personal_event WHERE kind='concept_view'")["n"]==1


def test_deleted_review_does_not_leave_profile_evidence(client):
    rid,a=save_game()
    assert client.delete(f"/api/review/saved/{rid}").status_code==200
    assert not personal.games("local")
    assert not personal.search_positions("local")["items"]


def test_explicit_identity_correction_reindexes_without_engine(client, monkeypatch):
    from src import engine_service
    rid,_=save_game()
    game_id=personal.games('local')[0]['id']
    monkeypatch.setattr(engine_service,'analyse_position',lambda *a,**k:pytest.fail('identity correction searched'))
    response=client.post('/api/settings/identities/resolve',json={'game_id':game_id,'color':'black','confirmed':True})
    assert response.status_code==200 and response.json()['engine_searches']==0
    assert personal.games('local')[0]['player']=='black'
    positions=db.query('SELECT ply,evidence FROM personal_position WHERE game_id=? ORDER BY ply',(game_id,))
    for row in positions[:-1]:
        assert json.loads(row['evidence'])['is_player'] == (row['ply']%2==1)
    assert db.saved_review('local',rid)['res']['player']=='black'
    assert client.post('/api/settings/identities/resolve',json={'game_id':'not-owned','color':'black','confirmed':True}).status_code==404


def test_mate_display_shortcut_preserves_raw_concepts():
    from src import move_explanation
    board=chess.Board()
    def row(ucis):return engine._review_row(board,[chess.Move.from_uci(u) for u in ucis])[1]
    positive=row(["e2e4","e7e5"]);negative=row(["d2d4","d7d5"])
    groups={"positive":{"main":positive,"branches":[positive],"forced_mate":True},
            "negative":{"main":negative,"branches":[negative],"forced_mate":False}}
    concept={"name":"checking initiative against the enemy king","intervals":[],"plies":[]}
    ranked={"analysis":[],"motifs":[],"evaluated":30,"events":{"main":[[concept],[concept]],"positive":[[concept]],"negative":[[concept]]}}
    with patch.object(engine,"comparison_positions",return_value=groups),patch.object(engine,"extend_review_lines",return_value=False),patch.object(move_explanation,"_ranked_concepts",return_value=ranked):
        result=move_explanation._explain(chess.STARTING_FEN,"e2e4","d2d4",depth=10)
    assert result["round_events"]["main"][0]["concepts"]==[]
    assert result["raw_round_events"]["main"][0]["concepts"][0]["name"]==concept["name"]
    assert result["raw_concept_analysis"]==ranked


def test_error_redacts_bearer_credentials():
    error=coach_agent.public_error(RuntimeError("401 Bearer "+"private-token-value"*4))
    assert error["code"]=="auth_required" and "private-token-value" not in error["detail"]


def test_pv_scoped_jump_does_not_silently_return_to_actual_game(store):
    rid,_=save_game();commands=[]
    ctx=coach_agent.validate_context(coach_agent.Context(route='#/review',revision='x',review_id=rid,initial=chess.STARTING_FEN,fen=chess.STARTING_FEN))
    standard=contract.comparison(chess.STARTING_FEN,standard_fixture());standard['ply']=1
    server,_=coach_agent.register_tools(ctx,lambda *a,**k:None,commands.append,'local')
    handlers=server['server'].tools
    async def run():
        with patch.object(coach_agent,'decision',return_value=standard):await handlers['get_review_comparison'].handler({'ply':1})
        result=await handlers['request_ui_operation'].handler({'action':'jump_ply','decision_id':standard['decision_id'],'role':'recommended_best_response','ply':1})
        assert not result.get('isError')
        invalid=await handlers['request_ui_operation'].handler({'action':'jump_ply','decision_id':standard['decision_id'],'ply':1})
        assert invalid.get('isError')
    asyncio.run(run())
    assert commands[0]['action']=='select_pv' and commands[0]['role']=='recommended_best_response'
    assert commands[0]['ply']==1

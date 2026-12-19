"""Deterministic plan and identity contracts. No downloads or model calls."""
import pytest
from src import unified_plans as p,unified_media as m,unified_resources as r
from src.unified_tools import Rejected

@pytest.fixture
def source(monkeypatch):
    data={"id":"a"*32,"kind":"video","url":"https://www.bilibili.com/video/BV1Z4411c7VU?p=1","checked":1,"tier":"metadata","title":"分集目录","episodes":[{"part":1,"title":"第一集","cid":11,"duration_s":65,"evidence_id":"ver1"}]}
    monkeypatch.setattr(r,"resolve",lambda lid,key:data)
    return data

def video(**kw):
    return p.Task(**dict(dict(kind="video",part=1,goal="观察走法",minutes=2,material="a"*32),**kw))

def test_directory_only(source):
    item=p.material("alice",video())
    assert "未核实片段内容" in item["evidence"] and item["original_url"].endswith("?p=1&t=0")
    assert p.material("alice",video(start_s=1,end_s=61,minutes=1))["original_url"].endswith("&t=1")

@pytest.mark.parametrize("kw",[{"part":2},{"end_s":66,"start_s":5},{"start_s":20,"end_s":20},{"minutes":1},{"start_s":1}])
def test_bad_range(source,kw):
    with pytest.raises(Rejected):p.material("alice",video(**kw))

def test_identity(source):
    e=source["episodes"][0]
    assert m.episode_id("alice",e)!=m.episode_id("bob",e)
    assert m.episode_id("alice",e)!=m.episode_id("alice",dict(e,evidence_id="ver2"))
    assert m.episode_id("alice",e)==m.episode_id("alice",dict(e,title="重命名"))

def test_empty_title(source):
    source["episodes"][0]["title"]=""
    with pytest.raises(Rejected):p.material("alice",video(start_s=0,end_s=30))

def test_budget(source):
    for budget,mode in [(0,"exact"),(1,"max"),(3,"about"),(3,"exact")]:
        with pytest.raises(Rejected):p.compile_day("a",p.Day(date="2026-12-30",mode=mode,budget=budget,tasks=[video()]),{},set())


@pytest.fixture
def qa_db(monkeypatch,tmp_path):
    from src import db
    monkeypatch.setenv("CHESS_COACH_DATA_DIR",str(tmp_path/"data"))
    monkeypatch.setattr(db,"DB_PATH",str(tmp_path/"db.sqlite"))
    db.init_db()
    from src import personal
    personal.migrate()
    p.init()
    r.init()
    m.init()
    from src import unified_runtime as live
    live.recover()
    return db


def test_reading_fragment_is_grounded():
    assert p.section_url("https://www.example.org/course#menu",{"anchor":"victory","text":"not used"}).endswith("#victory")
    assert p.section_url("https://www.example.org/course",{"text":"King and pawn basics—hold the opposition first.","anchor":None}).endswith(
        ":~:text=King%20and%20pawn%20basics%E2%80%94hold%20the%20opposition%20first.")
    assert p.section_url("https://www.example.org/course",{"text":"空 格标注。","anchor":""}).endswith(
        "#:~:text=%E7%A9%BA%20%E6%A0%BC%E6%A0%87%E6%B3%A8%E3%80%82")


def test_distinct_learners_and_no_legacy_runtime_mount(qa_db):
    from src.app import app
    from src import unified_runtime as live
    from fastapi import HTTPException
    from fastapi.testclient import TestClient
    cid = live.new_conversation()["id"]
    with pytest.raises(HTTPException) as er:
        live.conversation("another-learner", cid)
    assert er.value.status_code==404
    with pytest.raises(Rejected) as er:
        m.lookup("another-learner","fake")
    assert er.value.detail["code"]=="PROPOSAL"
    with TestClient(app) as c:
        routes={r.path for r in app.routes}
        assert "/api/coach/messages" in routes
        assert not routes.intersection({"/api/coach-v1/agent","/api/learning/chat/stream","/api/coach"})
        assert c.get("/api/coach/conversations/"+cid).json()["total"]==0
        assert c.patch("/api/coach/conversations/"+cid,json={"title":"旧会话接入"}).status_code==200
        assert c.delete("/api/coach/conversations/"+cid).status_code==409


def test_worker_persists_error_from_new_runtime(qa_db,monkeypatch):
    import asyncio
    from contextlib import asynccontextmanager
    from src import unified_runtime as live,coach_auth
    class Fake:
        async def wait(self):pass
    @asynccontextmanager
    async def worker(name,jid):
        assert name=="agent"
        live.finish(qa_db.local_learner_id(),jid,"auth_required",error="请先登录")
        yield Fake()
    monkeypatch.setattr(live,"worker",worker)
    monkeypatch.setattr(coach_auth,"STATE",{"status":"unknown"})
    async def once():
        body=live.Message(message="模拟账号已过期",request_id="test-isolated-001")
        created=await live.message(body)
        await asyncio.gather(*list(live.ACTIVE.values()))
        repeat=await live.message(body)
        assert repeat==created or (repeat["run"],repeat["conversation_id"])==(created["run"],created["conversation_id"])
        h=live.messages(created["conversation_id"])
        assert h["total"]==2
        assert h["messages"][-1]["context"]["status"]=="auth_required"
        assert live.progress(created["run"])["status"]=="auth_required"
        assert live.messages(created["conversation_id"],limit=1,offset=0)["has_more"]
        assert live.messages(created["conversation_id"],limit=1,offset=1)["messages"][0]["role"]=="assistant"
        assert coach_auth.STATE["status"]=="auth_required"
        assert not live.ACTIVE
    asyncio.run(once())


def test_media_cleanup_only_owns_one_attempt_and_keeps_manifest(qa_db):
    from src import media_lease
    token=media_lease.create("episode")
    work=media_lease.folder(token)
    keep=work.parent/"not-owned.bin"
    keep.write_bytes(b"user supplied")
    own=work/"tmp"/"video.mp4"
    own.parent.mkdir()
    own.write_bytes(b"owned")
    with media_lease.lock(token):
        assert media_lease.clean(token)=="blocked"
        assert own.exists()
    assert media_lease.clean(token)=="clean"
    assert not work.exists()
    assert keep.read_bytes()==b"user supplied"
    manifest=qa_db.one("select manifest from unified_scratch where token=?",(token,))[0]
    assert "tmp/video.mp4" in manifest


def test_startup_cleanup_does_not_delete_hard_links(qa_db):
    import os
    from src import media_lease
    token=media_lease.create("episode")
    work=media_lease.folder(token)
    (work/"tmp").mkdir()
    source=work.parent/"not-owned.bin"
    source.write_bytes(b"keep")
    attached=work/"tmp"/"linked.mp4"
    os.link(source,attached)
    media_lease.init()
    assert qa_db.one("select status from unified_scratch where token=?",(token,))[0]=="blocked"
    assert attached.read_bytes()==source.read_bytes()==b"keep"
    attached.unlink()
    assert media_lease.clean(token)=="clean" and source.read_bytes()==b"keep"


def test_pgn_reads_legal_branch_and_preserves_cn_comment():
    import chess
    from io import StringIO
    import chess.pgn
    b=chess.Board()
    nodes={"0":{"fen":b.fen(),"children":["1","2"]}}
    for key, move in (("1","e2e4"),("2","d2d4")):
        child=b.copy()
        child.push_uci(move)
        nodes[key]={"fen":child.fen(),"move_uci":move,"children":[]}
    data={"video":{"title":"样例","transcript":{"source":"asr"}},
          "tree_order":["match"],"trees":{"match":{"nodes":nodes,"root":"0"}},
          "segments":[{"text":"这里控制中心","start_s":3.5,"positions":[{"tree":"match","node_id":"1"}]}]}
    text,n=m.pgn(data)
    assert n==2
    g=chess.pgn.read_game(StringIO(text))
    assert not g.errors
    assert [v.move.uci() for v in g.variations]==["e2e4","d2d4"]
    assert "3.5s · 这里控制中心" in g.variations[0].comment
    assert g.headers["CommentSource"]=="asr"



def test_selected_review_uses_exact_saved_pre_move_fen_and_checks_learner(qa_db):
    import chess
    from src import review, unified_personal
    game='[White "Fixture"]\n[Black "Opponent"]\n\n1. d4 d5 2. Nc3 *'
    details=review.analyze_pgn(game,player_color="white",engine_depth=0)
    lid=qa_db.local_learner_id()
    rid=qa_db.save_review(lid,{'headers':details['headers']},game,'white',0,details)
    board=chess.Board();board.push_san("d4")
    info=unified_personal.selected_review(lid,rid,2,board.fen())
    assert info["san"]=="d5" and info["uci"]=="d7d5"
    assert info["selected_matches"]==["before"] and info["before"]==board.fen()
    with pytest.raises(Rejected):
        unified_personal.selected_review("other",rid,2)

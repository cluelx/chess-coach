"""Regression tests for the shared study archive and local browser workbench."""
import asyncio
import json
from pathlib import Path
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src import browser_media, coach_agent, db, desktop_media, learning_api, learning_system, learning_tasks, personal, tutorial_page


@pytest.fixture
def isolated(monkeypatch,tmp_path):
    monkeypatch.setattr(db,'DB_PATH',str(tmp_path/'study.db'))
    monkeypatch.setenv('CHESS_COACH_DATA_DIR',str(tmp_path/"data"))
    monkeypatch.setattr(tutorial_page,'PAGES',tmp_path/"pages")
    db.init_db()
    personal.migrate()
    db.ensure_learner('local')
    app=FastAPI()
    app.include_router(learning_api.router)
    app.include_router(browser_media.router)
    with TestClient(app,base_url="http://127.0.0.1:8765",raise_server_exceptions=False) as client:
        yield client,tmp_path
    assert not desktop_media.RUNNING


def test_answer_and_course_are_real_records_with_owner_confirmation_and_pagination(isolated):
    client,_=isolated
    cid=coach_agent.new_conversation()["id"]
    tutorial=learning_system.resource("local","tutorial","真实资料入口",source_id="a"*24,local_url="/tutorial/"+"a"*24)
    coach_agent.message(cid,"assistant","这一课先看真实教程，再记下关键失误。",{"resources":[tutorial]})
    message=db.one("SELECT id FROM coach_message WHERE conversation_id=?",(cid,))["id"]
    base="/api/learning-v5/library"
    saved=client.post(base,json={"title":"这份回答","message_id":message})
    assert saved.status_code==200
    bad_course={"title":"课程","message_id":message,"course":True}
    assert client.post(base,json=bad_course).status_code==409
    assert client.post(base,json={**bad_course,"confirmed":True,"ordered_ids":["nonesuch"]}).status_code==400
    course={**bad_course,"confirmed":True,"ordered_ids":[tutorial["id"]],"lesson_numbers":[2]}
    c=client.post(base,json=course)
    assert c.status_code==200
    assert client.post(base,json=course).json()["id"]==c.json()["id"]
    item=client.get("/api/learning-v5/resources/"+c.json()["id"]).json()
    assert item["materials"][0]["lesson"]==2 and "教程" in item["content"]
    page=client.get(base+"?limit=1").json()
    assert page["total"]==3 and page["has_more"] and len(page["items"])==1
    rid=saved.json()["id"]
    assert client.delete("/api/learning-v5/resources/"+rid).status_code==409
    assert client.delete("/api/learning-v5/resources/"+rid+"?confirmed=true").json()["deleted"]
    assert db.one("SELECT id FROM coach_message WHERE id=?",(message,))
    assert client.post(base,json={"title":" ","message_id":message}).status_code==400


def test_saved_tutorial_can_be_favorited_without_duplicate_events(isolated):
    client,tmp=isolated
    tid="b"*24
    path=tmp/"pages"/tid
    path.mkdir(parents=True)
    (path/"meta.json").write_text(json.dumps({"intake_id":tid,"title":"真实交互教程"}),encoding="utf8")
    state="/api/learning-v5/tutorials/"+tid+"/favorite"
    assert not client.get(state).json()["favorite"]
    saved=client.post(state,json={"event":"favorite"}).json()
    assert saved["favorite"] and client.post(state,json={"event":"favorite"}).json()==saved
    assert db.one("SELECT COUNT(*) n FROM learning_activity WHERE resource_id=?",(saved["id"],))["n"]==1
    library=client.get("/api/learning-v5/library").json()
    assert library["items"][0]["kind"]=="tutorial" and library["states"][saved["id"]]["favorite"]
    assert not client.post(state,json={"event":"unfavorite"}).json()["favorite"]
    assert client.get("/api/learning-v5/library").json()["items"][0]["id"]==saved["id"]
    assert (path/"meta.json").exists()


def test_failed_sqlite_transaction_is_not_a_saved_answer(isolated):
    client,_=isolated
    cid=coach_agent.new_conversation()["id"]
    coach_agent.message(cid,"assistant","真实测试内容。",{})
    mid=db.one("SELECT id FROM coach_message WHERE conversation_id=?",(cid,))["id"]
    with db.db() as conn:
        conn.execute("""CREATE TRIGGER qa_disk_error BEFORE INSERT ON learning_resource
                        BEGIN SELECT RAISE(ABORT,'QA injected storage failure'); END""")
    err=client.post("/api/learning-v5/library",json={"title":"不能保存","message_id":mid})
    assert err.status_code>=400
    assert db.one("SELECT COUNT(*) n FROM learning_resource")["n"]==0


def test_browser_upload_validates_origin_size_and_kind_without_native_paths(isolated,monkeypatch):
    client,tmp=isolated
    headers={"content-type":"application/octet-stream"}
    url="/api/video-workbench/uploads?kind=video&name=lesson.mp4"
    assert client.post(url,content=b"sample",headers={**headers,"origin":"https://outside.invalid"}).status_code==403
    assert client.post("/api/video-workbench/uploads",params={"kind":"video","name":"no-file.txt"},
                       content=b"sample",headers=headers).status_code==400
    monkeypatch.setitem(browser_media._ALLOWED,"video",({".mp4"},16))
    assert client.post(url,content=b"x"*32,headers=headers).status_code==413
    upload=client.post(url,content=b"x"*8,headers=headers)
    assert upload.status_code==200
    assert len(upload.json()["id"])==32
    assert client.post("/api/video-workbench/jobs",json={"video":"bogus","tutorial":False}).status_code==400
    bad=client.post("/api/video-workbench/knowledge",json={"id":upload.json()["id"]})
    assert bad.status_code==400
    assert not list((tmp/"data").glob("local-video-jobs/*"))


def test_concurrent_video_submission_has_one_job_even_when_index_yields(isolated,monkeypatch):
    _,_=isolated
    from src import coach_api
    from src.coach_extensions import extensions
    import time
    async def verify():
        cid=coach_agent.new_conversation()["id"]
        r=learning_system.resource("local","video","QA existing public reference","https://www.bilibili.com/video/BVTest?p=1")
        remaining=asyncio.Event()
        async def block(*args):
            await remaining.wait()
        class Tutorials:
            def find_by_url(self,url):
                time.sleep(.025);return None
        monkeypatch.setattr(extensions,"tutorials",Tutorials())
        monkeypatch.setattr(learning_tasks,"execute",block)
        a,b=await asyncio.gather(learning_tasks.start("local",cid,r["id"]),learning_tasks.start("local",cid,r["id"]))
        assert a["id"]==b["id"] and b["reused"]
        assert db.one("SELECT COUNT(*) n FROM coach_job WHERE kind='video_tutorial'")["n"]==1
        remaining.set()
        await coach_api.JOBS[a["id"]]
    asyncio.run(verify())


def test_workbench_history_surfaces_online_output_and_interrupted_job(isolated):
    client,_=isolated
    cid=coach_agent.new_conversation()["id"]
    jid=uuid.uuid4().hex
    with db.db() as conn:
        conn.execute("INSERT INTO coach_job VALUES(?,?,?,?,?,?,?,?,?,?)",
            (jid,"local","video_tutorial","interrupted",
             json.dumps({"conversation_id":cid,"url":"https://www.bilibili.com/video/BVTest?p=1"}),
             json.dumps({"stage":"正在识别"}),None,"服务重启",123.0,124.0))
    out=client.get("/api/video-workbench/jobs").json()["items"][0]
    assert out["id"]==jid and out["online_tutorial"] and out["status"]=="interrupted"
    assert "重试" in out["message"] and not out["tutorial_url"]


def test_probe_timeout_stops_only_its_own_worker(monkeypatch):
    from src.video_diagnostics import VideoFailure
    from src.video_probe_worker import run_probe

    class Child:
        returncode=None
        killed=False
        waited=False
        async def communicate(self):
            await asyncio.sleep(10)
        def kill(self):
            self.killed=True
        async def wait(self):
            self.waited=True
            self.returncode=-1

    child=Child()
    async def create(*args,**kwargs):return child
    monkeypatch.setattr(asyncio,"create_subprocess_exec",create)
    with pytest.raises(VideoFailure) as error:
        asyncio.run(run_probe("fixture.mp4",timeout=.01))
    assert error.value.code=="worker_timeout" and child.killed and child.waited


def test_upgrade_does_not_purge_existing_tagged_knowledge(isolated):
    client,_=isolated
    from src import knowledge_store
    source="local:knowledge/old-owned-reference"
    record={"kind":"article","source":source,"source_id":"old",
            "title":"旧库合法有权保留的材料","body":"用于验证不改写旧数据库或其收藏引用",
            "metadata":{"license":"CC0-1.0","usage":"index_and_display"}}
    # Keep the existing rule: do not *newly import* built-in project content.
    assert knowledge_store.import_record(record)["status"]=="excluded_project_content"
    identifier="a"*32
    meta=json.dumps({"status":"ready","quality":"project_authored","license":"CC0-1.0"})
    with db.db() as conn:
        conn.execute("INSERT INTO kb_document VALUES(?,?,?,?,?,?,?,?)",
                     (identifier,record["title"],record["body"],"article",source,meta,"legacy",12.0))
        conn.execute("INSERT INTO kb_fts(id,title,body) VALUES(?,?,?)",
                     (identifier,record["title"],record["body"]))
    favorite=learning_system.resource("local","article",record["title"],source_id=identifier)
    client.post("/api/learning-v5/resources/"+favorite["id"]+"/state",json={"event":"favorite"}).raise_for_status()
    before=dict(db.one("SELECT * FROM kb_document WHERE id=?",(identifier,)))
    learning_system.migrate()
    assert dict(db.one("SELECT * FROM kb_document WHERE id=?",(identifier,)))==before
    assert db.one("SELECT id FROM kb_fts WHERE id=?",(identifier,))
    assert client.get("/api/learning-v5/library").json()["states"][favorite["id"]]["favorite"]

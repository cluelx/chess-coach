"""Offline authorization regression: never logs out the real SDK account."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from starlette.requests import Request
from src import coach_auth as auth, coach_auth_worker as worker, unified_runtime


def request(origin=None):
    return Request({"type":"http", "scheme":"http", "server":("testserver",80),
                    "path":"/", "root_path":"", "headers":[] if origin is None else [(b"origin",origin.encode())]})


@pytest.fixture(autouse=True)
def reset(monkeypatch):
    monkeypatch.setattr(auth,"TASK",None)
    monkeypatch.setattr(auth,"STATE",{"status":"unknown","message":"unknown"})


def test_worker_uses_real_sdk_api_without_model(monkeypatch):
    import codebuddy_agent_sdk as sdk
    calls=[]
    class Flow:
        auth_url="https://example.com/authorize"
        async def wait(self):calls.append("wait")
        def __await__(self):return self.wait().__await__()
        async def cancel(self):calls.append("close")
    async def logout():calls.append("logout")
    async def authenticate(**kwargs):calls.append("authenticate");return Flow()
    monkeypatch.setattr(sdk,"logout",logout)
    monkeypatch.setattr(sdk,"authenticate",authenticate)
    from src import unified_env, unified_sdk
    monkeypatch.setattr(unified_env, "setup", lambda:None)
    monkeypatch.setattr(unified_env, "local", lambda *x:".")
    monkeypatch.setattr(unified_sdk, "runtime", lambda:{})
    monkeypatch.setattr(worker,"emit",lambda **data:calls.append(data))
    asyncio.run(worker.authorize())
    assert calls==["authenticate",{"type":"url","url":"https://example.com/authorize"},"wait",{"type":"done"},"close"]


def test_confirm_origin_and_single_active_flow(monkeypatch):
    calls=[]
    async def authorize(reset,region):calls.append((reset,region));await asyncio.Event().wait()
    monkeypatch.setattr(auth,"_authorize",authorize)
    async def run():
        with pytest.raises(Exception) as err:await auth.start(auth.Start(),request())
        assert err.value.status_code==400
        with pytest.raises(Exception) as err:await auth.start(auth.Start(confirmed=True),request("https://evil.example"))
        assert err.value.status_code==403
        assert auth.TASK is None
        await auth.start(auth.Start(confirmed=True),request())
        first=auth.TASK
        await auth.start(auth.Start(confirmed=True),request())
        assert auth.TASK is first
        await asyncio.sleep(0)
        assert calls==[(False,"cn")]
        with pytest.raises(Exception) as err:await unified_runtime.message(unified_runtime.Message(message="blocked",request_id="test-request-01"))
        assert err.value.status_code==409
        await auth.shutdown()
        assert first.cancelled() and auth.TASK is None
    asyncio.run(run())


@pytest.mark.parametrize("events,returncode,expected",[
    ([{"type":"url","url":"https://example.com/auth"},{"type":"done"}],0,"authorized"),
    ([{"type":"url","url":"javascript:alert(1)"}],1,"failed"),
    ([{"type":"error"}],1,"failed"),
    ([],0,"failed"),
])
def test_authorization_protocol(monkeypatch,events,returncode,expected):
    class Output:
        async def readline(self):return (json.dumps(events.pop(0))+"\n").encode() if events else b""
    class Process:
        stdout=Output();pid=123;returncode=None
        async def wait(self):self.returncode=returncode;return returncode
    process=Process()
    async def create(*a,**k):
        if a[0]=="taskkill":return SimpleNamespace(wait=process.wait)
        return process
    monkeypatch.setattr(auth.asyncio,"create_subprocess_exec",create)
    asyncio.run(auth._authorize())
    assert auth.STATE["status"]==expected
    assert "auth_url" not in auth.STATE


@pytest.mark.parametrize("cancel",[False,True])
def test_timeout_and_cancel_stop_process(monkeypatch,cancel):
    entered=asyncio.Event();killed=[]
    class Process:
        returncode=None;pid=123
        async def readline(self):entered.set();await asyncio.Event().wait()
        async def wait(self):self.returncode=-9;return -9
        def kill(self):killed.append(True)
    process=Process();process.stdout=process
    async def create(*a,**k):
        if a[0]=="taskkill":killed.append(True)
        return process
    monkeypatch.setattr(auth.asyncio,"create_subprocess_exec",create)
    monkeypatch.setattr(auth,"TIMEOUT",.02)
    async def run():
        task=asyncio.create_task(auth._authorize());await entered.wait()
        if cancel:task.cancel()
        await asyncio.gather(task,return_exceptions=True)
    asyncio.run(run())
    assert killed and process.returncode is not None
    assert auth.STATE["status"]==("cancelled" if cancel else "failed")

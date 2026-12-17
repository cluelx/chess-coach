"""Offline test: official SDK, real app routes and MCP, mocked remote CLI only."""
import asyncio
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def fixture():
    def send(data):
        print(json.dumps(data), flush=True)

    def recv():
        return json.loads(sys.stdin.readline())

    init = recv()
    realm = os.environ["QA_AUTH_REALM"]
    if init["request"]["subtype"] == "logout":
        assert init["request"]["environment"] == realm
        send({"type": "control_response", "response": {
            "subtype": "success", "request_id": init["request_id"], "response": {}}})
        return
    assert init["request"]["subtype"] == "initialize"
    send({"type": "control_response", "response": {
        "subtype": "success", "request_id": init["request_id"], "response": {}}})
    servers = init["request"].get("sdkMcpServers")
    msg = recv()
    if msg.get("request", {}).get("subtype") == "authenticate":
        assert init["request"]["environment"] == msg["request"]["environment"] == realm
        assert msg["request"]["endpoint"] is None
        url = "https://copilot.tencent.com/qa" if realm == "internal" else "https://www.codebuddy.ai/qa"
        send({"type": "control_request", "request_id": "auth", "request": {
            "subtype": "auth_url_callback", "authState": {"authUrl": url}}})
        recv()
        send({"type": "control_request", "request_id": "done", "request": {
            "subtype": "auth_result_callback", "success": True,
            "userinfo": {"userId": "synthetic-test", "userName": "QA"}}})
        recv()
        return
    assert msg["type"] == "user"
    if servers == ["personal-coach"]:
        assert json.loads(msg["message"]["content"])["context"]["fen"] == FEN
        tool = "get_current_position"
        args = {}
        text = "QA MCP returned verified starting position"
    elif servers == ["chess-coach"]:
        tool = "parse_pgn_or_fen"
        args = {"content": FEN}
        text = '{"ok":true}'
    else:
        raise AssertionError(servers)
    send({"type": "control_request", "request_id": "mcp", "request": {
        "subtype": "mcp_message", "server_name": servers[0], "message": {
            "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}}}})
    reply = recv()["response"]["response"]["mcp_response"]["result"]
    assert not reply.get("isError") and FEN in reply["content"][0]["text"], reply
    send({"type": "assistant", "message": {"content": [{"type": "text", "text": text}],
                                           "model": "deepseek-v4.1-flash"}})
    send({"type": "result", "subtype": "success", "result": text, "num_turns": 1, "is_error": False})


async def verify(wheel, root):
    sys.path.insert(0, str(ROOT))
    os.environ.update(USERPROFILE=str(root), HOME=str(root), APPDATA=str(root), LOCALAPPDATA=str(root),
                      CHESS_COACH_DESKTOP="1", CHESS_COACH_HOME=str(root), CHESS_COACH_DATA_DIR=str(root/"data"),
                      CHESS_COACH_DB_PATH=str(root/"qa.db"), CHESS_COACH_TOKEN="t"*64,
                      CHESS_COACH_BUNDLED_MODELS_DIR=str(ROOT/"models"), CHESS_COACH_API_KEY="not-a-key",
                      CODEBUDDY_CODE_PATH="bad-path.exe", CODEBUDDY_API_KEY="not-a-key")
    from src import desktop_sdk, coach_agent, coach_auth_worker, coach_auth, codebuddy, app
    # Isolated sentinel, never the user's actual legacy profile.
    legacy = root / "data" / "codebuddy-profile"
    legacy.mkdir(parents=True)
    (legacy / "qa-only.txt").write_text("old profile marker")
    assert desktop_sdk.selected_region() == "cn"
    desktop_sdk.install(wheel)
    import anyio
    original = anyio.open_process
    called = []

    async def isolated_process(cmd, *a, **kw):
        # Refuse any real CLI execution: only the test process may launch here.
        assert cmd[0] == desktop_sdk.options()["codebuddy_code_path"], cmd[0]
        region = desktop_sdk.selected_region()
        cn = region == "cn"
        assert kw["env"]["CODEBUDDY_CONFIG_DIR"] == str(root / "data" / ("codebuddy-profile-cn" if cn else "codebuddy-profile"))
        assert kw["env"].get("CODEBUDDY_INTERNET_ENVIRONMENT") == ("internal" if cn else None)
        assert not (root / "data" / "codebuddy-profile-cn" / "qa-only.txt").exists()
        kw["env"]["QA_AUTH_REALM"] = "internal" if cn else "external"
        assert not {"CHESS_COACH_TOKEN", "CODEBUDDY_API_KEY", "CODEBUDDY_CODE_PATH", "CHESS_COACH_API_KEY"} & kw["env"].keys()
        if "--tools" in cmd:
            assert cmd[cmd.index("--tools")+1] == ""
        called.append(True)
        return await original([sys.executable, "-B", str(Path(__file__).resolve()), "--fixture"], *a, **kw)

    auth = []
    async with app.lifespan(app.app):
        with patch.object(anyio, "open_process", isolated_process), patch.object(
                coach_auth_worker, "emit", lambda **k: auth.append(k)):
            await asyncio.wait_for(coach_auth_worker.authorize(), 12)
            assert auth == [{"type": "url", "url": "https://copilot.tencent.com/qa"}, {"type": "done"}], auth
            assert coach_auth.valid_auth_url(auth[0]["url"], "cn")
            assert not coach_auth.valid_auth_url("https://www.codebuddy.ai/qa", "cn")
            assert not coach_auth.valid_auth_url("https://copilot.tencent.com.attacker.invalid/qa", "cn")
            print("[ok] old preview and fresh default send internal in actual SDK auth and env; domestic URL callback")
            response = await coach_agent.ask(coach_agent.Ask(message="QA", resource_scope="local",
                                                             context=coach_agent.Context(fen=FEN)))
            events = [json.loads(chunk) async for chunk in response.body_iterator]
            assert events[-1]["type"] == "done", events[-1]
            assert any(e.get("text") == "QA MCP returned verified starting position" for e in events)
            assert any(e.get("event", {}).get("tool") == "get_current_position" for e in events)
            print("[ok] actual SDK transport, mocked headless CLI, real personal-coach MCP and stream")
            result = await asyncio.to_thread(codebuddy.request, [{"content": "JSON"}, {"content": "QA"}],
                                             mcp=True, timeout=10)
            assert result["ok"] and len(called) == 3
            print("[ok] legacy learning routed via SDK and in-process PGN/FEN tool; zero remote calls")
            desktop_sdk.configure(region="intl")
            auth.clear()
            with patch.object(sys, "argv", [sys.argv[0], "--reset", "--region=intl"]):
                await asyncio.wait_for(coach_auth_worker.authorize(), 12)
            assert auth == [{"type": "url", "url": "https://www.codebuddy.ai/qa"}, {"type": "done"}], auth
            assert len(called) == 5
            assert coach_auth.valid_auth_url(auth[0]["url"], "intl")
            assert not coach_auth.valid_auth_url("https://copilot.tencent.com/qa", "intl")
            assert (legacy / "qa-only.txt").read_text() == "old profile marker"
            assert json.loads(desktop_sdk._prefs_path().read_text())["region"] == "intl"
            print("[ok] explicit international selection persists and SDK logout + auth use external; old profile untouched")


if __name__ == "__main__":
    if sys.argv[1] == "--fixture":
        fixture()
    elif sys.argv[1] == "--run":
        asyncio.run(asyncio.wait_for(verify(Path(sys.argv[2]).resolve(), Path(sys.argv[3])), 40))
    else:
        # The zip importer/metadata cache may keep the wheel open on Windows.
        # Let the child exit before the owner removes its disposable profile.
        with tempfile.TemporaryDirectory(prefix="coach-protocol-") as td:
            subprocess.run([sys.executable, "-B", __file__, "--run", sys.argv[1], td], check=True, timeout=60)

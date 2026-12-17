#!/usr/bin/env python3
"""Chess Coach 桌面后端统一入口（开发环境与 PyInstaller 冻结共用）。

用法：
  python desktop/backend_entry.py [--desktop] [--host 127.0.0.1] [--port 8765]
  python desktop/backend_entry.py --worker <name> [worker args...]
  python desktop/backend_entry.py --version

PyInstaller 生成的后端 exe 使用同样的参数；冻结后 `--worker` 替代
`python -m src.xxx` / `python script.py` / `python -c` 子进程。
"""
from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _worker(name: str, args: list[str]) -> int:
    from src import paths

    if name == "mcp-server":
        sys.argv = ["chess-coach-mcp", *args]
        runpy.run_module("src.mcp_server", run_name="__main__")
    elif name == "coach-auth":
        sys.argv = ["coach-auth", *args]
        runpy.run_module("src.coach_auth_worker", run_name="__main__")
    elif name == "coach-worker":
        sys.argv = ["coach-worker", *args]
        from src import coach_worker

        coach_worker.main()
    elif name == "probe-video":
        sys.argv = ["probe-video", *args]
        runpy.run_module("src.probe_chess_video", run_name="__main__")
    elif name == "video-intake":
        sys.argv = ["video-intake", *args]
        runpy.run_module("src.video_intake", run_name="__main__")
    elif name == "video-parser":
        from src.media_runtime import setup_parser
        from src.video_diagnostics import stage, VideoFailure
        try:
            with stage("components"):
                setup_parser()
        except VideoFailure as exc:
            import json
            print(json.dumps({"status": "failed", "error": str(exc),
                              "failure": exc.detail_record()}, ensure_ascii=False))
            return 1
        sys.argv = ["chess_video_parser", *args]
        runpy.run_module("chess_video_parser.__main__", run_name="__main__")
    elif name == "binprop-runtime":
        sys.path.insert(0, str(paths.resource_path("vendor", "binprop")))
        sys.argv = ["binary_properties.runtime", "--worker"]
        runpy.run_module("binary_properties.runtime", run_name="__main__")
    elif name == "binprop-review":
        sys.argv = ["run_chess_review.py", *args]
        vendor = paths.resource_path("vendor", "binprop")
        sys.path.insert(0, str(vendor))
        runner = vendor / "run_chess_review.py"
        runpy.run_path(str(runner), run_name="__main__")
    elif name == "codebuddy-smoke":
        # Local diagnostic: no prompts, authentication, model calls or network.
        import asyncio
        import json
        import subprocess
        import tempfile
        from src import desktop_sdk
        if not paths.is_desktop() or not os.environ.get("CHESS_COACH_DATA_DIR"):
            raise SystemExit("An explicit desktop runtime directory is required")
        desktop_sdk.scrub_environment()
        opts = desktop_sdk.options()
        from codebuddy_agent_sdk import __version__, CodeBuddyAgentOptions
        from src import coach_agent
        import chess
        fen = chess.STARTING_FEN
        cfg, names = coach_agent.register_tools({"fen": fen}, lambda *a, **kw: None,
                                                lambda *a: None, "diagnostic", resource_scope="local")
        CodeBuddyAgentOptions(**opts, mcp_servers={"personal-coach": cfg}, tools=[],
                              allowed_tools=names, setting_sources=[], persist_session=False)
        result = asyncio.run(cfg["server"].handle_message({
            "jsonrpc": "2.0", "method": "tools/call", "id": 1,
            "params": {"name": "get_current_position", "arguments": {}}}))
        if json.loads(result["result"]["content"][0]["text"]).get("fen") != fen:
            raise SystemExit("Unexpected MCP result")
        with tempfile.TemporaryDirectory() as profile:
            proc = subprocess.run([opts["codebuddy_code_path"], "--version"], cwd=profile,
                env={**os.environ, "HOME": profile, "USERPROFILE": profile, "CODEBUDDY_CONFIG_DIR": profile},
                capture_output=True, text=True, encoding="utf-8", timeout=20, check=True,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        print(json.dumps({"sdk": __version__, "cli": proc.stdout.strip(), "tools": len(names),
                          "mcp_get_current_position": True, "model_calls": 0}))
    elif name == "model-smoke":
        from src import model_manager

        target = args[0] if args else (model_manager.local_model_path() or "")
        ok, detail = model_manager.smoke_test(target)
        print(detail)
        return 0 if ok else 1
    else:
        print(f"unknown worker: {name}", file=sys.stderr)
        return 2
    return 0


def _serve(host: str, port: int, desktop: bool) -> int:
    if desktop:
        if host != "127.0.0.1" or len(os.getenv("CHESS_COACH_TOKEN", "").strip()) < 32:
            print("Desktop requires loopback and a private session token", file=sys.stderr)
            return 2
        os.environ["CHESS_COACH_DESKTOP"] = "1"
    import uvicorn

    from src.app import app

    uvicorn.run(
        app,
        host=host,
        port=port,
        reload=False,
        log_level=os.environ.get("CHESS_COACH_LOG_LEVEL", "info"),
        access_log=False,
        proxy_headers=False,
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--worker" in argv:
        index = argv.index("--worker")
        if index + 1 >= len(argv):
            print("--worker 需要名称", file=sys.stderr)
            return 2
        return _worker(argv[index + 1], argv[index + 2:])
    from src import paths

    if "--version" in argv or "-V" in argv:
        print(paths.app_version())
        return 0
    desktop = "--desktop" in argv or paths.is_desktop() or paths.is_frozen()
    host = os.environ.get("CHESS_COACH_HOST", "127.0.0.1")
    port = int(os.environ.get("CHESS_COACH_PORT", "8765"))
    index = 0
    while index < len(argv):
        item = argv[index]
        if item == "--host" and index + 1 < len(argv):
            host = argv[index + 1]
            index += 2
        elif item == "--port" and index + 1 < len(argv):
            port = int(argv[index + 1])
            index += 2
        else:
            index += 1
    return _serve(host, port, desktop)


if __name__ == "__main__":
    raise SystemExit(main())

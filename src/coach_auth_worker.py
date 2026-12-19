"""Dedicated login process; stdout carries URLs/status only, never account data."""
import asyncio
import json
import sys


def emit(**data):
    print(json.dumps(data), flush=True)


async def authorize():
    import os
    from . import unified_env
    unified_env.setup()
    from .unified_sdk import runtime
    os.chdir(unified_env.local("sdk"))
    options = runtime()
    from codebuddy_agent_sdk import authenticate
    flow = None
    try:
        flow = await authenticate(timeout=300, environment="internal", **options)
        if flow.auth_url:
            emit(type="url", url=flow.auth_url)
        await flow
        emit(type="done")
    finally:
        if flow is not None:
            await flow.cancel()


if __name__ == "__main__":
    try:
        asyncio.run(authorize())
    except Exception:
        emit(type="error")
        raise SystemExit(1)

"""Dedicated login process; stdout carries URLs/status only, never account data."""
import asyncio
import json
import sys


def emit(**data):
    print(json.dumps(data), flush=True)


async def authorize():
    from . import desktop_sdk, paths
    if paths.is_desktop():
        desktop_sdk.scrub_environment()
    region = next((arg.partition("=")[2] for arg in sys.argv if arg.startswith("--region=")), None)
    options = desktop_sdk.auth_options(region)
    from codebuddy_agent_sdk import authenticate, logout
    flow = None
    try:
        # Only launched after the user explicitly confirms reauthorization.
        # authenticate() alone short-circuits on stale local credentials.
        if "--reset" in sys.argv or not paths.is_desktop():
            await logout(**options)
        flow = await authenticate(timeout=300, **options)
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

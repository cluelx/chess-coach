"""Dedicated login process; stdout carries URLs/status only, never account data."""
import asyncio
import json


def emit(**data):
    print(json.dumps(data), flush=True)


async def authorize():
    from codebuddy_agent_sdk import authenticate, logout
    flow = None
    try:
        # Only launched after the user explicitly confirms reauthorization.
        # authenticate() alone short-circuits on stale local credentials.
        await logout()
        flow = await authenticate(timeout=300)
        if not flow.auth_url:
            raise RuntimeError("No new authorization URL")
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

"""在 CLI 侧完成 CodeBuddy 登录，凭据落盘后 SDK（以及你的服务进程）才能调用模型。

背景：桌面端（WorkBuddy）的登录态不等于 CodeBuddy CLI 的登录态。SDK 子进程读的是 CLI
自己保存的凭据，缺失时 query() 会报 “Authentication required. Please use /login”。

用法（在普通终端里执行，不要在 WorkBuddy 的内置终端里执行）：
    python scripts/sdk_login.py                 # 打印链接并自动打开浏览器，最长等 300 秒
    python scripts/sdk_login.py 600             # 自定义等待秒数
    python scripts/sdk_login.py --no-browser    # 只打印链接

登录一次即可，凭据保存在用户目录下，之后 python run.py 启动的服务直接可用。
"""
import asyncio
import os
import sys
import webbrowser

# 这些变量由 WorkBuddy 桌面端注入，会让 SDK 子进程去桌面端网关鉴权而不是你自己的账号。
# 从桌面端终端启动时才需要清理；普通终端里本来就没有。
INHERITED_GATEWAY_VARS = (
    "CODEBUDDY_HOST",
    "CODEBUDDY_GATEWAY_AUTH",
    "CODEBUDDY_GATEWAY_PASSWORD",
    "CODEBUDDY_SERVICE_PROXY_URL",
    "CODEBUDDY_API_KEY_HELPER_DISABLED",
)


async def login(timeout: float, open_browser: bool) -> int:
    for name in INHERITED_GATEWAY_VARS:
        os.environ.pop(name, None)
    from codebuddy_agent_sdk import authenticate

    try:
        flow = await authenticate(timeout=timeout)
    except Exception as exc:
        print(f"无法启动登录流程：{type(exc).__name__}: {exc}")
        return 1
    if flow.auth_url:
        print(f"请在浏览器打开以下链接完成登录（{int(timeout)} 秒内有效）：\n{flow.auth_url}\n", flush=True)
        if open_browser:
            try:
                webbrowser.open(flow.auth_url)
            except Exception:
                pass
    else:
        print("未取得登录链接，可能已经登录；直接尝试一次模型调用验证。", flush=True)
    try:
        result = await flow
    except Exception as exc:
        print(f"登录未完成：{type(exc).__name__}: {exc}")
        return 1
    user = getattr(result, "userinfo", None)
    name = getattr(user, "name", None) or getattr(user, "email", None) or "已登录"
    print(f"登录成功：{name}")
    return 0


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    seconds = float(args[0]) if args else 300.0
    sys.exit(asyncio.run(login(seconds, "--no-browser" not in sys.argv)))

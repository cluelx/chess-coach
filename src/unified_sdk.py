"""One fixed, installed SDK and domestic DeepSeek model. No API-key fallback."""
from pathlib import Path
import os
import re
from . import unified_env

MODEL="deepseek-v4.1-flash"
EFFORT="high"

def runtime():
    import codebuddy_agent_sdk as sdk
    cli = Path(sdk.__file__).parent/"bin"/"codebuddy-headless.exe"
    if sdk.__version__!="0.3.303" or not cli.is_file():
        raise RuntimeError("需要本机 CodeBuddy SDK 0.3.303 及其内置程序")
    # Reuse the SDK's normal login on this machine. Never inspect storage, import
    # credentials, logout or load a .env. All task state lives in the lab.
    unified_env.setup()
    profile=unified_env.private(unified_env.DATA,unified_env.DATA/"sdk-login")
    if not profile.exists():
        profile.mkdir(mode=0o700,parents=True,exist_ok=True)
    env = {"CODEBUDDY_CODE_DEBUG_LOGS_DIR": str(unified_env.local("logs","sdk")),
           "CODEBUDDY_CONFIG_DIR": str(profile), "TMP":str(unified_env.local("tmp")),"TEMP":str(unified_env.local("tmp")),"HOME":str(profile), "USERPROFILE":str(profile),
           "CODEBUDDY_INTERNET_ENVIRONMENT":"internal",
           "CODEBUDDY_DISABLE_AUTO_MEMORY":"1", "DISABLE_AUTOUPDATER":"1",
           "CODEBUDDY_CODE_DISABLE_BACKGROUND_TASKS":"1","DISABLE_TELEMETRY":"1",
           "OTEL_TRACES_EXPORTER":"none","OTEL_LOGS_EXPORTER":"none",
           "OTEL_METRICS_EXPORTER":"none","OTEL_LOG_RAW_API_BODIES":""}
    return dict(codebuddy_code_path=str(cli),env=env)


def error_category(error):
    msg=str(error).lower()
    if any(x in msg for x in ("auth","login","log in","unauthorized","401","登录","授权","credential")):
        return "auth_required"
    if any(x in msg for x in ("timeout","timed out","超时")): return "timeout"
    if any(x in msg for x in ("fetch failed","enotfound","econn","network","socket","connection","网络","http error")):
        return "network"
    if any(x in msg for x in ("quota","rate limit","429","余额","用量","额度")): return "quota"
    if "max_turn" in msg or "max turns" in msg:return "turn_limit"
    return "sdk_error"


def clean_error(exc):
    msg=str(exc)
    msg=re.sub(r'https?://[^\s]+','[url]',msg)
    msg=re.sub(r'(?i)[a-z]:[\\/][^\s]+','[path]',msg)
    msg=re.sub(r'(?i)(?:key|authorization|token|cookie|session|credential|code|secret)[^\s,;]*(?:\s+[^\s,;]+)?','[redacted]',msg)
    return re.sub(r'[A-Za-z0-9/+=_-]{28,}','[redacted]',msg)[:270]

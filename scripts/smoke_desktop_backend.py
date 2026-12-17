"""End-to-end smoke test for the desktop backend (dev entry or frozen exe).

Usage:
    python scripts/smoke_desktop_backend.py --entry
    python scripts/smoke_desktop_backend.py --binary dist-backend/chess-coach-backend/chess-coach-backend(.exe)

The script boots the backend with a throwaway desktop data directory, a random port and
a random local token, then verifies:
  * /health answers without a token and reports the VERSION file's version
  * /api/health is 401 without a token and works with x-chess-coach-token
  * GET / requires an authenticated header; credentials never appear in URLs
  * /api/desktop/info reports an installed, compatible bundled FENShot model
  * /api/learning/settings never persists API keys to SQLite in desktop mode
  * /api/bootstrap works even when no knowledge archive is present
"""
from __future__ import annotations

import argparse
import json
import hmac
import contextlib
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def request(url: str, *, token: str | None = None, body: dict | None = None, opener=None, timeout: float = 120, extra_headers=None):
    headers = dict(extra_headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["x-chess-coach-token"] = token
        if "/api/desktop/" in url:
            headers["x-chess-coach-control"] = hmac.new(token.encode(), b"desktop-control", "sha256").hexdigest()
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if body is not None else "GET")
    try:
        if opener is not None:
            with opener.open(req, timeout=timeout) as response:
                return response.status, response.read(), response.headers
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.status, response.read(), response.headers
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers


def wait_health(base: str, child: subprocess.Popen, timeout: float = 90) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if child.poll() is not None:
            raise RuntimeError(f"backend exited early with code {child.returncode}")
        try:
            status, _, _ = request(base + "/health", timeout=2)
            if status == 200:
                return
        except Exception:
            pass
        time.sleep(0.3)
    raise RuntimeError("backend health check timed out")


def check_coach(base, token, wheel):
    """Desktop must fail closed until the tester installs the official component."""
    def call(path, payload=None):
        return request(base + path, token=token, body=payload, timeout=60)

    assert call("/api/learning/settings", {"provider": "api"})[0] == 400
    assert call("/api/learning/settings", {"provider": "codebuddy", "api_base": "https://example.invalid"})[0] == 400
    assert call("/api/learning/settings", {"provider": "codebuddy", "api_key": "smoke-alpha"})[0] == 400
    assert call("/api/desktop/secrets", {"api_key": "smoke-beta"})[0] in (404, 405)
    assert call("/api/sdk/chat", {"message": "test"})[0] in (404, 405)
    assert call("/api/coach-v1/agent", {"message": "test"})[0] == 503
    assert call("/api/coach-v1/auth/start", {"confirmed": True})[0] == 503
    assert json.loads(call("/api/coach-v1/auth")[1])["status"] == "sdk_required"
    config = json.loads(call("/api/learning/settings", {"provider": "codebuddy"})[1])
    assert config["provider"] == "codebuddy" and not config["has_api_key"] and not config["cli_detected"]
    endpoint = "/api/desktop/codebuddy/install"
    assert request(base + endpoint, body={}, extra_headers={"x-chess-coach-token": token})[0] == 403
    assert call(endpoint, {"source": "bad.whl"})[0] == 400
    if wheel:
        with tempfile.TemporaryDirectory(prefix="wrong-digest-") as bad_dir:
            bad = Path(bad_dir) / "other.whl"
            with bad.open("wb") as f:
                f.truncate(wheel.stat().st_size)
            assert call(endpoint, {"source": str(bad.resolve())})[0] == 400
            assert not json.loads(call("/api/desktop/codebuddy/status")[1])["ready"]
        status, data, _ = call(endpoint, {"source": str(wheel.resolve())})
        assert status == 200 and json.loads(data)["ready"], (status, data[:250])
        assert json.loads(call("/api/learning/settings")[1])["cli_detected"]
        assert json.loads(call("/api/coach-v1/auth")[1])["status"] == "unknown"
        assert call("/api/coach-v1/auth/start", {"confirmed": False})[0] == 400
        assert call("/api/coach-v1/agent", {"message": "不要联网"})[0] == 400


def check_binprop(command, env):
    payload = {"groups": {"positive": [], "negative": []}, "start_limit": 1, "followup": 1,
               "before_fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"}
    process = subprocess.run([*command, "--worker", "binprop-review"], input=json.dumps(payload),
                             capture_output=True, text=True, encoding="utf-8", timeout=270, env=env, check=True)
    result = json.loads(process.stdout)
    assert result["evaluated"] == result["expected"] == 30 and not result["errors"], result["errors"][:2]
    assert all(row["available"] for row in result["analysis"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--entry", action="store_true", help="run desktop/backend_entry.py with this Python")
    source.add_argument("--binary", type=Path, help="frozen chess-coach-backend executable / app folder")
    parser.add_argument("--models", type=Path, default=ROOT / "models", help="bundled models directory")
    parser.add_argument(
        "--workdir",
        type=Path,
        default=None,
        help="parent directory for a new disposable child; existing files are never removed",
    )
    parser.add_argument("--sdk-wheel", type=Path, help="Pinned official wheel for isolated offline SDK diagnostics")
    args = parser.parse_args()

    binary = args.binary
    if binary is not None and binary.is_dir():
        names = ("chess-coach-backend.exe", "chess-coach-backend")
        binary = next((binary / name for name in names if (binary / name).is_file()), binary)
    if binary is not None and not binary.is_file():
        print(f"backend binary not found: {binary}", file=sys.stderr)
        return 2
    models = args.models.resolve()
    if not (models / "fenshot" / "current" / "manifest.json").is_file():
        print(f"bundled model manifest not found under {models}", file=sys.stderr)
        return 2

    parent = args.workdir.resolve() if args.workdir else None
    if parent:
        parent.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix="chess-coach-smoke-", dir=parent))
    log_dir = temp
    # Force an empty, managed SDK selection for this negative check, even when
    # the local development machine has an approved SDK near the checkout.
    (temp / 'data').mkdir()
    (temp / 'data' / 'codebuddy-preferences.json').write_text('{"source":"managed"}', encoding='utf-8')
    # Malformed optional content must not prevent startup.
    (temp / "knowledge").mkdir()
    (temp / "knowledge/chess_kb_collection.zip").write_bytes(b"invalid fixture")
    port = free_port()
    token = "smoke-" + os.urandom(16).hex()
    env = {k: v for k, v in os.environ.items() if not k.startswith("CHESS_COACH_")}
    env.update(
        {
            "CHESS_COACH_DESKTOP": "1",
            "CHESS_COACH_API_KEY": "smoke-gamma",
            "CHESS_COACH_DEFAULT_PROVIDER": "api",
            "CODEBUDDY_CODE_PATH": str(temp / "not-a-cli.exe"),
            "USERPROFILE": str(temp), "HOME": str(temp),
            "APPDATA": str(temp), "LOCALAPPDATA": str(temp),
            "CHESS_COACH_MODEL_RELEASES_URL": "http://127.0.0.1/disabled",
            "CHESS_COACH_HOST": "127.0.0.1",
            "CHESS_COACH_PORT": str(port),
            "CHESS_COACH_TOKEN": token,
            "CHESS_COACH_HOME": str(temp),
            "CHESS_COACH_DATA_DIR": str(temp / "data"),
            "CHESS_COACH_DB_PATH": str(temp / "database" / "chess_coach.db"),
            "CHESS_COACH_KNOWLEDGE_DIR": str(temp / "knowledge"),
            "CHESS_COACH_TUTORIAL_INDEX": str(temp / "knowledge" / "tutorial-index-v1.sqlite3"),
            "CHESS_COACH_MODELS_DIR": str(temp / "models"),
            "CHESS_COACH_BUNDLED_MODELS_DIR": str(models),
            "CHESS_COACH_LOG_DIR": str(temp / "logs"),
            "CHESS_COACH_ENGINE_DIR": str(temp / "engine"),
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1",
        }
    )
    command = (
        [sys.executable, str(ROOT / "desktop" / "backend_entry.py")]
        if args.entry
        else [str(binary)]
    )
    worker_command = list(command)
    command += ["--desktop", "--host", "127.0.0.1", "--port", str(port)]
    log_path = log_dir / "backend.log"
    log_handle = log_path.open("w", encoding="utf-8")
    child = subprocess.Popen(command, cwd=str(ROOT), env=env, stdout=log_handle, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    failures: list[str] = []
    started = False
    try:
        try:
            wait_health(base, child)
        except Exception:
            log_handle.flush()
            print("---- backend log (tail) ----", file=sys.stderr)
            print("".join(log_path.read_text(encoding="utf-8", errors="replace").splitlines(True)[-40:]), file=sys.stderr)
            print(f"temp dir kept for inspection: {temp}", file=sys.stderr)
            raise
        started = True
        print(f"[ok] backend ready on {base}")

        expected_version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        status, raw, _ = request(base + "/health")
        health = json.loads(raw)
        if status != 200 or health.get("version") != expected_version:
            failures.append(f"/health version mismatch: {status} {health}")

        nonce = os.urandom(32).hex()
        status, raw, _ = request(base + "/health?challenge=" + nonce)
        proof = hmac.new(token.encode(), b"health:" + nonce.encode(), "sha256").hexdigest()
        assert status == 200 and json.loads(raw)["proof"] == proof
        assert request(base + "/health", extra_headers={"Host": "example.invalid"})[0] == 400
        assert request(base + "/api/health", token=token, extra_headers={"Origin": "http://127.0.0.1:1"})[0] == 403
        assert request(base + "/api/desktop/model/rollback", body={},
                       extra_headers={"x-chess-coach-token": token})[0] == 403
        assert request(base + "/api/health", token="wrong")[0] == 401
        favorite = {"id": "mock-opening", "title": "开局收藏"}
        assert request(base + "/api/learning/favorites", token=token, body=favorite)[0] == 200
        assert json.loads(request(base + "/api/learning/favorites", token=token)[1])[favorite["id"]] == favorite
        status, _, _ = request(base + "/api/health")
        if status != 401:
            failures.append(f"/api/health without token expected 401, got {status}")

        status, raw, _ = request(base + "/api/health", token=token)
        if status != 200 or "puzzles" not in json.loads(raw):
            failures.append(f"/api/health with token failed: {status} {raw[:200]!r}")

        status, _, _ = request(base + "/?token=not-a-credential")
        if status != 401:
            failures.append("URL authentication must be disabled")
        status, raw, headers = request(base + "/", token=token)
        if status != 200 or b"<html" not in raw.lower() or not headers.get("content-security-policy"):
            failures.append(f"authenticated index with CSP expected, got {status}")
        if headers.get("set-cookie"):
            failures.append("localhost cookies cross port boundaries; use per-origin headers")

        status, raw, _ = request(base + "/api/desktop/info", token=token)
        info = json.loads(raw) if status == 200 else {}
        model = info.get("model") or {}
        if status != 200 or not model.get("installed") or not model.get("compatible"):
            failures.append(f"/api/desktop/info model not ready: {status} {raw[:300]!r}")
        if not info.get("desktop"):
            failures.append("/api/desktop/info desktop flag is false")

        status, raw, _ = request(
            base + "/api/learning/settings",
            token=token,
            body={"provider": "api", "api_key": "sk-smoke-secret", "brave_key": "brave-smoke-secret"},
        )
        if status != 400:
            failures.append(f"desktop must reject raw credentials via settings: {status}")
        check_coach(base, token, args.sdk_wheel)
        if args.sdk_wheel:
            diag = subprocess.run([*worker_command, "--worker", "codebuddy-smoke"],
                                  text=True, encoding="utf-8", stdout=subprocess.PIPE, timeout=60, env=env, check=True)
            result = json.loads(diag.stdout)
            assert result["tools"] >= 20 and result["mcp_get_current_position"] and result["model_calls"] == 0
            print("[ok] official SDK + CLI + real MCP, no remote model call:", result)
        check_binprop(worker_command, env)
        print("[ok] CodeBuddy SDK only, API path rejected, BinProp 30/30")
        db_path = temp / "database" / "chess_coach.db"
        with contextlib.closing(sqlite3.connect(db_path)) as conn:
            rows = conn.execute("SELECT payload FROM learning_settings").fetchall()
        stored = json.dumps(rows)
        if any(marker in db_path.read_bytes() for marker in (b"smoke-alpha", b"smoke-beta", b"smoke-gamma")):
            failures.append("mock API key in database")
        if "sk-smoke-secret" in stored or "brave-smoke-secret" in stored or "sk-smoke-2" in stored:
            failures.append("plaintext secret found in SQLite learning_settings")

        status, raw, _ = request(base + "/api/bootstrap", token=token)
        if status != 200 or "learner" not in json.loads(raw):
            failures.append(f"/api/bootstrap failed with invalid optional knowledge archive: {status} {raw[:200]!r}")

        status, raw, _ = request(base + "/api/desktop/model/rollback", token=token, body={})
        if status != 400:
            failures.append(f"rollback without previous expected 400, got {status} {raw[:200]!r}")

        # The test source is deliberately invalid HTTP: fail closed without network access.
        status, raw, _ = request(base + "/api/desktop/model/check", token=token, body={}, timeout=45)
        if status != 200 or json.loads(raw).get("ok") is not False:
            failures.append(f"model check failed: {status} {raw[:200]!r}")

        # Malformed image data should return a validation error, not 500.
        status, raw, _ = request(base + "/api/learning/image", token=token, body={"data": "%%%"})
        if status not in (400, 422):
            failures.append(f"invalid image expected 400/422, got {status} {raw[:200]!r}")
    except Exception as exc:
        failures.append(f"unexpected smoke failure: {type(exc).__name__} {exc}")
        import traceback
        traceback.print_exc()
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/pid", str(child.pid), "/T", "/F"], capture_output=True)
                else:
                    child.kill()
        child.wait(timeout=10)
        log_handle.close()
        for log in [log_path, *(temp / "logs").glob("*.log")]:
            if any(marker in log.read_bytes() for marker in (b"smoke-alpha", b"smoke-beta", b"smoke-gamma")):
                failures.append("mock API key in logs")
        if failures:
            print("---- backend log (tail) ----")
            try:
                print("".join(log_path.read_text(encoding="utf-8", errors="replace").splitlines(True)[-40:]))
            except OSError:
                pass
            for failure in failures:
                print("[fail]", failure)
            print(f"temp dir kept for inspection: {temp}")
            return 1
        shutil.rmtree(temp, ignore_errors=True)

    print("[ok] health, auth token, URL rejection, CSP, model info, secrets policy, bootstrap")
    print("desktop backend smoke PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

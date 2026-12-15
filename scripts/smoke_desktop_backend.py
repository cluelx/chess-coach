"""End-to-end smoke test for the desktop backend (dev entry or frozen exe).

Usage:
    python scripts/smoke_desktop_backend.py --entry
    python scripts/smoke_desktop_backend.py --binary dist-backend/chess-coach-backend/chess-coach-backend(.exe)

The script boots the backend with a throwaway desktop data directory, a random port and
a random local token, then verifies:
  * /health answers without a token and reports the VERSION file's version
  * /api/health is 401 without a token and works with x-chess-coach-token
  * GET /?token=... sets the HttpOnly session cookie and serves index.html
  * /api/desktop/info reports an installed, compatible bundled FENShot model
  * /api/learning/settings never persists API keys to SQLite in desktop mode
  * /api/bootstrap works even when no knowledge archive is present
"""
from __future__ import annotations

import argparse
import http.cookiejar
import json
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


def request(url: str, *, token: str | None = None, body: dict | None = None, opener=None, timeout: float = 120):
    headers = {}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["x-chess-coach-token"] = token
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
        help="optional data directory for the backend (created by the backend; default: fresh temp dir)",
    )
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

    temp = args.workdir.resolve() if args.workdir else Path(tempfile.mkdtemp(prefix="chess-coach-smoke-"))
    log_dir = Path(tempfile.mkdtemp(prefix="chess-coach-smoke-log-"))
    port = free_port()
    token = "smoke-" + os.urandom(16).hex()
    env = {**os.environ}
    for key in ("CHESS_COACH_API_KEY", "CHESS_COACH_BRAVE_KEY", "CHESS_COACH_TOKEN"):
        env.pop(key, None)
    env.update(
        {
            "CHESS_COACH_DESKTOP": "1",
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

        status, _, _ = request(base + "/api/health")
        if status != 401:
            failures.append(f"/api/health without token expected 401, got {status}")

        status, raw, _ = request(base + "/api/health", token=token)
        if status != 200 or "puzzles" not in json.loads(raw):
            failures.append(f"/api/health with token failed: {status} {raw[:200]!r}")

        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        status, raw, headers = request(base + f"/?token={token}", opener=opener)
        if status != 200 or b"<html" not in raw.lower():
            failures.append(f"/?token= expected index.html, got {status}")
        cookie = next((c for c in jar if c.name == "chess_coach_session"), None)
        set_cookie = str(headers.get("set-cookie", "")).lower()
        if cookie is None or "httponly" not in set_cookie:
            failures.append("session cookie missing or not HttpOnly")
        # The protected page itself must work with the cookie.
        status, raw, _ = request(base + "/", opener=opener)
        if status != 200:
            failures.append(f"/ with session cookie expected 200, got {status}")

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
        settings = json.loads(raw) if status == 200 else {}
        if status != 200 or not settings.get("has_api_key") or not settings.get("desktop"):
            failures.append(f"settings save failed in desktop mode: {status} {raw[:200]!r}")
        status, raw, _ = request(base + "/api/desktop/secrets", token=token, body={"api_key": "sk-smoke-2"})
        if status != 200 or not json.loads(raw).get("has_api_key"):
            failures.append(f"desktop secrets update failed: {status} {raw[:200]!r}")

        db_path = temp / "database" / "chess_coach.db"
        with sqlite3.connect(db_path) as conn:
            rows = conn.execute("SELECT payload FROM learning_settings").fetchall()
        stored = json.dumps(rows)
        if "sk-smoke-secret" in stored or "brave-smoke-secret" in stored or "sk-smoke-2" in stored:
            failures.append("plaintext secret found in SQLite learning_settings")

        status, raw, _ = request(base + "/api/bootstrap", token=token)
        if status != 200 or "learner" not in json.loads(raw):
            failures.append(f"/api/bootstrap failed without knowledge archive: {status} {raw[:200]!r}")

        status, raw, _ = request(base + "/api/desktop/model/rollback", token=token, body={})
        if status != 400:
            failures.append(f"rollback without previous expected 400, got {status} {raw[:200]!r}")

        # Model check must not crash offline; with no release it stays usable.
        status, raw, _ = request(base + "/api/desktop/model/check", token=token, body={}, timeout=45)
        if status != 200:
            failures.append(f"model check failed: {status} {raw[:200]!r}")

        # Malformed image data should return a validation error, not 500.
        status, raw, _ = request(base + "/api/learning/image", token=token, body={"data": "%%%"})
        if status not in (400, 422):
            failures.append(f"invalid image expected 400/422, got {status} {raw[:200]!r}")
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
        log_handle.close()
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
        shutil.rmtree(log_dir, ignore_errors=True)

    print("[ok] health, auth token, session cookie, model info, secrets policy, bootstrap")
    print("desktop backend smoke PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Persistent cache of complete Decode results, including sampled branch evidence."""
import hashlib
import json
import logging
import sqlite3
import threading
import time
from pathlib import Path

from . import db, engine, paths

_lock = threading.RLock()
_root = paths.app_root()


def cache_key(request):
    digest = hashlib.sha256(b"decode-cache-v1")
    # Invalidate when the implementation, concept rules or engine binary changes.
    sources = sorted((_root / "src").glob("*.py")) + sorted((_root / "vendor/binprop").rglob("*.py"))
    if sources:
        for source in sources:
            digest.update(str(source.relative_to(_root)).encode())
            digest.update(source.read_bytes())
    else:
        # PyInstaller 冻结后没有源码文件，以版本号区分实现变化
        digest.update(f"app-version:{paths.app_version()}".encode())
    binary = engine.find_binary()
    if binary:
        stat = Path(binary).stat()
        digest.update(f"{binary}:{stat.st_size}:{stat.st_mtime_ns}".encode())
    digest.update(json.dumps(request, sort_keys=True, ensure_ascii=False).encode())
    return digest.hexdigest()


def get_or_compute(request, compute):
    # Serialize identical requests (and avoid concurrent engine cache misses).
    with _lock:
        key = cache_key(request)
        try:
            with db.db() as conn:
                conn.execute("CREATE TABLE IF NOT EXISTS decode_branch_cache (cache_key TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at REAL NOT NULL)")
                row = conn.execute("SELECT payload, created_at FROM decode_branch_cache WHERE cache_key=?", (key,)).fetchone()
            if row:
                result = json.loads(row["payload"])
                result["cache"] = {"hit": True, "created_at": row["created_at"], "storage": "sqlite"}
                return result
        except (OSError, ValueError, sqlite3.Error):
            logging.exception("Decode cache read failed; computing normally")
        result = compute()
        # Never persist missing engines, failed rules or incomplete responses.
        quality = result.get("quality") or {}
        if result.get("round_events") and result.get("coach") and not quality.get("errors"):
            created = time.time()
            try:
                with db.db() as conn:
                    conn.execute("INSERT OR REPLACE INTO decode_branch_cache VALUES (?, ?, ?)",
                                 (key, json.dumps(result, ensure_ascii=False), created))
                result["cache"] = {"hit": False, "created_at": created, "storage": "sqlite"}
            except (OSError, sqlite3.Error):
                logging.exception("Decode cache write failed; returning computed result")
        return result

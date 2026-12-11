"""Read-only inspection of the production DB: tables, row counts, learner ids."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
DB = ROOT / "data" / "chess_coach.db"

print("db exists:", DB.is_file(), "size:", DB.stat().st_size if DB.is_file() else None)
for suffix in ("-wal", "-shm"):
    p = Path(str(DB) + suffix)
    print(suffix, p.is_file(), p.stat().st_size if p.is_file() else None)

uri = f"file:{DB.as_posix()}?mode=ro"
conn = sqlite3.connect(uri, uri=True)
conn.row_factory = sqlite3.Row
print("journal_mode:", conn.execute("PRAGMA journal_mode").fetchone()[0])
tables = [r[0] for r in conn.execute(
    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
print("tables:", tables)
for t in tables:
    try:
        n = conn.execute(f"SELECT COUNT(*) FROM [{t}]").fetchone()[0]
        print(f"  {t:28s} {n}")
    except Exception as exc:  # noqa: BLE001
        print(f"  {t:28s} ERR {exc}")

for table in ("learner", "local_profile", "personal_game", "personal_position",
              "personal_memory"):
    if table in tables:
        try:
            rows = conn.execute(f"SELECT * FROM [{table}] LIMIT 5").fetchall()
            print(table, "sample:", [dict(r) for r in rows][:5])
        except Exception as exc:  # noqa: BLE001
            print(table, "ERR", exc)
conn.close()
sys.exit(0)

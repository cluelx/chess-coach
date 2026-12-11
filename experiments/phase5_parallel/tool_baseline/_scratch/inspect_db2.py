"""Read-only: which learner actually owns data, and the remaining row counts."""
from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
DB = ROOT / "data" / "chess_coach.db"
conn = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
conn.row_factory = sqlite3.Row


def show(sql, *params):
    print(">>", sql)
    for row in conn.execute(sql, params).fetchall():
        print("   ", dict(row))


show("SELECT learner_id, COUNT(*) n FROM personal_game GROUP BY learner_id ORDER BY n DESC")
show("SELECT learner_id, COUNT(*) n FROM personal_position GROUP BY learner_id") if False else None
show("SELECT g.learner_id, COUNT(*) n FROM personal_position p JOIN personal_game g ON g.id=p.game_id "
     "GROUP BY g.learner_id ORDER BY n DESC")
show("SELECT learner_id, COUNT(*) n FROM attempt GROUP BY learner_id ORDER BY n DESC")
show("SELECT learner_id, status, COUNT(*) n FROM training_plan GROUP BY learner_id, status")
show("SELECT learner_id, status, COUNT(*) n FROM training_session GROUP BY learner_id, status")
show("SELECT learner_id, COUNT(*) n FROM kp_state GROUP BY learner_id ORDER BY n DESC")
show("SELECT id, name, level FROM learner LIMIT 8")
show("SELECT COUNT(*) n, SUM(analysis IS NOT NULL) analysed FROM personal_game")
show("SELECT game_id, COUNT(*) n FROM personal_position GROUP BY game_id ORDER BY n DESC LIMIT 5")
show("SELECT id, learner_id, opening, phase FROM personal_position LIMIT 3")
conn.close()

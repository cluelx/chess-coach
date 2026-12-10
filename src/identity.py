"""Platform identities and deterministic user-colour resolution.

The learner may have several aliases per platform.  Matching is always
case-insensitive and never uses Elo or any inferred strength.  Ambiguous and
unmatched games stay explicit until the user resolves them per game.
"""

from __future__ import annotations

import time
import uuid
import sqlite3

from . import db

PLATFORMS = ("lichess", "chesscom", "local", "other")


def _platform(value: str | None) -> str:
    value = (value or "other").strip().lower()
    return value if value in PLATFORMS else "other"


def _clean(value: str) -> str:
    return " ".join((value or "").strip().split())


def list_identities(learner_id: str) -> list[dict]:
    rows = db.query(
        "SELECT id,platform,username,created_at FROM platform_identity "
        "WHERE learner_id=? ORDER BY platform,username", (learner_id,),
    )
    return [dict(row) for row in rows]


def add_identity(learner_id: str, platform: str, username: str) -> dict:
    platform = _platform(platform)
    username = _clean(username)
    if not username or len(username) > 50:
        raise ValueError("用户名需为 1–50 个字符")
    existing = db.one(
        "SELECT id FROM platform_identity WHERE learner_id=? AND platform=? AND lower(username)=lower(?)",
        (learner_id, platform, username),
    )
    if existing:
        return {"id": existing["id"], "platform": platform, "username": username, "duplicate": True}
    identity_id = uuid.uuid4().hex
    db.execute(
        "INSERT INTO platform_identity(id,learner_id,platform,username,created_at) VALUES(?,?,?,?,?)",
        (identity_id, learner_id, platform, username, time.time()),
    )
    return {"id": identity_id, "platform": platform, "username": username, "duplicate": False}


def delete_identity(learner_id: str, identity_id: str) -> bool:
    with db.db() as conn:
        return bool(conn.execute(
            "DELETE FROM platform_identity WHERE id=? AND learner_id=?",
            (identity_id, learner_id),
        ).rowcount)


def aliases(learner_id: str, platform: str | None = None) -> list[str]:
    try:
        rows = db.query(
        "SELECT username FROM platform_identity WHERE learner_id=?"
        + (" AND platform=?" if platform else ""),
        (learner_id, _platform(platform)) if platform else (learner_id,),
        )
    except sqlite3.OperationalError as exc:
        if 'no such table' not in str(exc):
            raise
        return []  # Legacy database, before the additive application migration.
    return [row["username"] for row in rows]


def _matches(value: str | None, names: set[str]) -> bool:
    return bool(value) and value.casefold() in names


def match_game(headers: dict, learner_id: str, platform: str | None = None,
               extra_names: list[str] | None = None) -> dict:
    names = {name.casefold() for name in aliases(learner_id, platform)}
    names.update(name.casefold() for name in (extra_names or []) if name)
    white_user = headers.get("White") or ""
    black_user = headers.get("Black") or ""
    white_match = _matches(white_user, names)
    black_match = _matches(black_user, names)
    if white_match and black_match:
        status, color = "ambiguous", None
    elif white_match:
        status, color = "matched", "white"
    elif black_match:
        status, color = "matched", "black"
    else:
        status, color = "unmatched", None
    return {
        "status": status,
        "color": color,
        "white_user": white_user,
        "black_user": black_user,
        "white_match": white_match,
        "black_match": black_match,
        "method": "casefold_alias_match",
        "platform": _platform(platform),
    }


def resolve_player(headers: dict, requested: str, learner_id: str,
                   platform: str | None = None, extra_names: list[str] | None = None) -> dict:
    if requested in ("white", "black"):
        return {"status": "matched", "color": requested, "method": "explicit",
                "white_user": headers.get("White") or "", "black_user": headers.get("Black") or "",
                "white_match": False, "black_match": False, "platform": _platform(platform)}
    if requested != "auto":
        raise ValueError("执子颜色必须是 auto、white 或 black")
    return match_game(headers, learner_id, platform, extra_names)


def record_resolution(learner_id: str, game_id: str, platform: str,
                      white_user: str, black_user: str, color: str | None,
                      status: str, resolved_by: str = "user") -> None:
    if color not in (None, "white", "black"):
        raise ValueError("颜色必须是 white、black 或 null")
    db.execute(
        "INSERT OR REPLACE INTO game_identity_resolution"
        "(game_id,learner_id,platform,white_user,black_user,color,status,resolved_by,updated_at)"
        " VALUES(?,?,?,?,?,?,?,?,?)",
        (game_id, learner_id, _platform(platform), white_user, black_user, color,
         status, resolved_by, time.time()),
    )


def get_resolution(learner_id: str, game_id: str) -> dict | None:
    row = db.one(
        "SELECT * FROM game_identity_resolution WHERE game_id=? AND learner_id=?",
        (game_id, learner_id),
    )
    return dict(row) if row else None

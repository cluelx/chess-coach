"""Public game downloads and mixed-colour imports for the local learner."""
import io
import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request

import chess.pgn
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from . import db, identity, personal

router = APIRouter(prefix="/api/game-import", tags=["game-import"])
REMOTE_LOCK = threading.Lock()
MAX_BYTES = 8_000_000


class DownloadIn(BaseModel):
    platform: str
    username: str = Field(default="", max_length=50)
    count: int = Field(default=100, ge=1, le=100)


class ImportIn(BaseModel):
    pgn: str = Field(min_length=1, max_length=2_000_000)
    username: str = Field(default="", max_length=50)
    player: str = "white"
    platform: str = "lichess"
    resolutions: dict[str, str] = Field(default_factory=dict)


def get(url, accept="application/json"):
    request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "chess-coach/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("平台响应过大，请缩小导入范围")
        return raw.decode("utf-8-sig")
    except urllib.error.HTTPError as exc:
        message = {404: "未找到该用户或公开棋谱", 429: "平台请求频繁，请稍后重试", 403: "平台拒绝访问，请稍后重试或上传 PGN"}.get(exc.code, "棋谱平台暂时不可用")
        raise ValueError(message) from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ValueError("连接棋谱平台超时或失败，请稍后重试") from exc


def download(body):
    username = body.username.strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,50}", username):
        raise ValueError("请输入用户名，不要填写个人主页链接")
    name = urllib.parse.quote(username, safe="")
    if body.platform == "lichess":
        params = urllib.parse.urlencode(dict(max=body.count, clocks="true", evals="true", opening="true", sort="dateDesc", ongoing="false", perfType="ultraBullet,bullet,blitz,rapid,classical,correspondence"))
        return get(f"https://lichess.org/api/games/user/{name}?{params}", "application/x-chess-pgn")
    if body.platform != "chesscom":
        raise ValueError("请选择 Lichess 或 Chess.com")
    root = f"https://api.chess.com/pub/player/{name.lower()}/games"
    archives = json.loads(get(root + "/archives")).get("archives", [])
    games = []
    # Rebuild URLs from validated month suffixes; never follow arbitrary archive URLs.
    for archive in reversed(sorted(archives)):
        match = re.search(r"/(\d{4})/(0[1-9]|1[0-2])$", archive)
        if not match:
            continue
        data = json.loads(get(root + "/" + match[1] + "/" + match[2]))
        games.extend(g["pgn"] for g in sorted(data.get("games", []), key=lambda g: g.get("end_time", 0), reverse=True)
                     if g.get("pgn") and g.get("rules", "chess") == "chess")
        if len(games) >= body.count:
            break
    return "\n\n".join(games[:body.count])


def prepare(text, username="", player="white", *, learner_id=None, platform="lichess"):
    games, errors = personal.parse_batch(text, player if player in ("white", "black") else "white")
    learner_id = learner_id or db.local_learner_id()
    accepted = []
    for game in games:
        if game["headers"].get("Variant", "Standard").lower() not in ("standard", "chess", "normal"):
            errors.append({"error": "目前仅支持标准国际象棋，已跳过变体棋局"})
            continue
        # Explicit colour is authoritative.  Auto/match mode uses aliases only;
        # Elo is never consulted.  Ambiguous or unmatched games stay visible
        # for per-game manual resolution instead of being silently assigned.
        if player in ("white", "black") and not username:
            match = {"status": "explicit", "color": player, "white_match": False,
                     "black_match": False, "white_user": game["headers"].get("White", ""),
                     "black_user": game["headers"].get("Black", "")}
        else:
            match = identity.match_game(
                game["headers"], learner_id, None if platform in ("local","other") else platform,
                extra_names=[username] if username else None,
            )
        if match.get("color") is None:
            try: previous=identity.get_resolution(learner_id,game["fingerprint"])
            except __import__('sqlite3').OperationalError: previous=None
            if previous and previous.get("color") in ("white","black"):
                match={**match,"status":"matched","color":previous["color"],"method":"saved_manual_resolution"}
        game["identity"] = match
        game["identity_status"] = "explicit" if match.get("status") == "explicit" else match["status"]
        game["player"] = match.get("color")
        game["needs_resolution"] = game["player"] is None
        accepted.append(game)
    return accepted, errors


@router.post("/download")
def download_games(body: DownloadIn):
    if not REMOTE_LOCK.acquire(blocking=False):
        raise HTTPException(409, "另一个平台导入正在进行，请稍后重试")
    try:
        text = download(body)
        if not text.strip():
            return {"pgn": "", "games": [], "errors": [], "needs_resolution": []}
        games, errors = prepare(text, body.username, platform=body.platform,
                                learner_id=db.local_learner_id())
        return {
            "pgn": "\n\n".join(g["pgn"] for g in games),
            "games": [{"headers": g["headers"], "pgn": g["pgn"], "player": g["player"],
                       "fingerprint": g["fingerprint"], "identity": g.get("identity"),
                       "needs_resolution": g.get("needs_resolution", False)} for g in games],
            "needs_resolution": [{"headers": g["headers"], "pgn": g["pgn"],
                                  "fingerprint": g["fingerprint"], "identity": g.get("identity")}
                                 for g in games if g.get("needs_resolution")],
            "errors": errors,
        }
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        REMOTE_LOCK.release()


@router.post("/preview")
def preview_games(body: ImportIn):
    games, errors = prepare(body.pgn, body.username, body.player, platform=body.platform)
    return {"games":games,"errors":errors,"needs_resolution":[g for g in games if g.get("needs_resolution")]}


@router.post("/save")
def save_games(body: ImportIn):
    try:
        games, errors = prepare(body.pgn, body.username, body.player,
                                platform=body.platform)
        result = {"imported": 0, "duplicates": 0, "errors": errors, "games": [],
                  "unresolved": []}
        for game in games:
            color = game.get("player")
            if game.get("needs_resolution"):
                color = body.resolutions.get(game["fingerprint"]) or body.resolutions.get(game["pgn"])
                if color not in ("white", "black"):
                    result["unresolved"].append({
                        "headers": game["headers"], "pgn": game["pgn"],
                        "fingerprint": game["fingerprint"], "identity": game.get("identity"),
                    })
                    continue
                game["player"] = color
                identity.record_resolution(
                    db.local_learner_id(), game["fingerprint"], body.platform,
                    game["headers"].get("White", ""), game["headers"].get("Black", ""),
                    color, "manual", "user")
            saved = personal.import_games(db.local_learner_id(), game["pgn"], color)
            for key in ("imported", "duplicates"):
                result[key] += saved[key]
            result["errors"].extend(saved["errors"])
            result["games"].append({"headers": game["headers"], "pgn": game["pgn"],
                                    "player": color, "fingerprint": game["fingerprint"]})
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

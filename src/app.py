"""chess-coach 本地服务：本地档案 + 教程 + 题库 + PGN 复盘。

纯前后端。复盘里的「更优走法」由本地 Stockfish 引擎给出（传统搜索引擎，不是语言模型）；
没有引擎文件时会自动退回纯规则检测。
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import time
from logging.handlers import RotatingFileHandler
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from .static_files import WebStaticFiles
from pydantic import BaseModel, Field

from . import coach, db, demos, engine, knowledge, motifs, openings, puzzles, review, similar
from . import learning, move_explanation, identity, analysis_board, decode_saved, engine_service

from . import paths

ROOT = str(paths.app_root())
WEB = str(paths.resource_path("web"))


def _configure_logging():
    """Agent 排错日志写到 data/logs，按大小滚动，避免无限增长。"""
    log_dir = os.environ.get("CHESS_COACH_LOG_DIR", str(paths.logs_dir()))
    os.makedirs(log_dir, exist_ok=True)
    logger = logging.getLogger("chess_coach")
    if any(getattr(handler, "_chess_coach_handler", False) for handler in logger.handlers):
        return
    handler = RotatingFileHandler(os.path.join(log_dir, "agent.log"),
                                  maxBytes=2 * 1024 * 1024, backupCount=3,
                                  encoding="utf-8")
    handler._chess_coach_handler = True
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


_configure_logging()


@asynccontextmanager
async def lifespan(application):
    from .coach_extensions import extensions
    previous_extensions=(extensions.openings,extensions.terms,extensions.tutorials)
    from .learning_adapters import initialize
    initialize()
    if paths.is_desktop():
        try:
            from . import model_manager

            model_manager.ensure_seeded()
        except Exception:
            logging.getLogger("chess_coach").exception("模型种子初始化失败")
    unified_runtime.recover()
    unified_resources.init()
    unified_plans.init()
    unified_media.init()
    anchor=db.connect()
    try:
        yield
    finally:
        await unified_runtime.shutdown()
        await unified_media.shutdown()
        anchor.close()
    from . import coach_auth
    await coach_auth.shutdown()
    from . import desktop_media
    await desktop_media.shutdown()
    from .coach_api import JOBS
    import asyncio
    tasks=list(JOBS.values())
    for task in tasks:task.cancel()
    if tasks:await asyncio.gather(*tasks,return_exceptions=True)
    sessions=list(engine_service.REALTIME.sessions.values())
    for session in sessions:session.stop()
    if sessions:
        await asyncio.gather(*(asyncio.to_thread(session.thread.join,3) for session in sessions if session.thread))
    engine_service.REALTIME.sessions.clear()
    engine.shutdown()
    extensions.openings,extensions.terms,extensions.tutorials=previous_extensions


app = FastAPI(title="chess-coach",lifespan=lifespan)

# The renderer never receives a reusable credential. Electron injects this
# header into requests for one exact origin in a private session only.
_LOCAL_TOKEN = os.environ.pop("CHESS_COACH_TOKEN", "").strip()
if paths.is_desktop() and len(_LOCAL_TOKEN) < 32:
    raise RuntimeError("Desktop sidecar requires a private session token")


@app.middleware("http")
async def local_token_guard(request, call_next):
    from fastapi.responses import JSONResponse

    if not _LOCAL_TOKEN:
        if os.environ.get("CHESS_COACH_PORT"):
            port=int(os.environ["CHESS_COACH_PORT"])
            host=request.headers.get("host","").lower()
            origin=request.headers.get("origin")
            if host not in {f"127.0.0.1:{port}",f"localhost:{port}"} or (origin and origin!="http://"+host):
                return JSONResponse({"detail":"仅限本机同源访问"},status_code=403)
            if request.method not in {"GET","HEAD"} and not origin:
                return JSONResponse({"detail":"缺少同源确认"},status_code=403)
            if request.headers.get("sec-fetch-site")=="cross-site" and request.url.path not in {"/","/login"}:
                return JSONResponse({"detail":"仅限本机访问"},status_code=403)
        response=await call_next(request)
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["X-Frame-Options"]="DENY"
        response.headers["X-Content-Type-Options"]="nosniff"
        return response
    port = request.scope.get("server", (None, None))[1]
    host = request.headers.get("host", "").lower()
    if host not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
        return JSONResponse({"detail": "Invalid host"}, status_code=400)
    if request.url.path == "/health" and request.method == "GET":
        return await call_next(request)
    origin = request.headers.get("origin")
    if origin and origin != "http://" + host:
        return JSONResponse({"detail": "Invalid origin"}, status_code=403)
    supplied = request.headers.get("x-chess-coach-token", "")
    if not hmac.compare_digest(supplied.encode(), _LOCAL_TOKEN.encode()):
        return JSONResponse({"detail": "Unauthorized local client"}, status_code=401)
    if request.url.path.startswith("/api/desktop/") and request.method != "GET":
        proof = hmac.new(_LOCAL_TOKEN.encode(), b"desktop-control", "sha256").hexdigest()
        if not hmac.compare_digest(request.headers.get("x-chess-coach-control", "").encode(), proof.encode()):
            return JSONResponse({"detail": "Main process required"}, status_code=403)
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self'; "
        "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


from . import unified_runtime, unified_resources, unified_media, unified_plans
from .unified_tools import Rejected
from fastapi.responses import JSONResponse

@app.exception_handler(Rejected)
async def rejection(request, exc):
    return JSONResponse({"detail":exc.detail},status_code=409 if "CONFLICT" in exc.detail["code"] else 422)

for service in (unified_runtime,unified_resources,unified_media,unified_plans):
    app.include_router(service.router)
for route in learning.router.routes:
    if route.path.rsplit("/",1)[-1] in {"position","image","review-matches","favorites"}:
        app.router.routes.append(route)

@app.get("/api/learning/settings")
def source_settings():
    return {"desktop":paths.is_desktop(),"provider":"codebuddy","model":unified_runtime.MODEL}

@app.get("/login")
def login():
    return FileResponse(paths.resource_path("web","login.html"),media_type="text/html")

@app.get("/login.js")
def loginjs():
    return FileResponse(paths.resource_path("web","login.js"),media_type="text/javascript")

from .academy_progress import router as academy_progress_router
app.include_router(academy_progress_router)
from .academy_assignments import router as academy_assignments_router
app.include_router(academy_assignments_router)
from .tutorial_routes import router as tutorial_router
app.include_router(tutorial_router)
db.init_db()
coach.init()
db.ensure_learner(db.local_learner_id())
from . import personal
personal.migrate()
from .coach_api import router as coach_v1_router
app.include_router(coach_v1_router)
from .coach_auth import router as coach_auth_router
app.include_router(coach_auth_router)
from .training_api import router as training_router
from . import training
app.include_router(training_router)
from .game_import import router as game_import_router
app.include_router(game_import_router)
app.include_router(analysis_board.router)
from .learning_api import router as learning_v5_router
app.include_router(learning_v5_router)
from . import academy_growth  # register growth before copying routes
from .academy import router as academy_router
app.include_router(academy_router)
from .academy_plans import router as academy_plan_router
for route in academy_plan_router.routes:
    if "GET" in route.methods or route.path.endswith("/tasks/{tid}"):
        app.router.routes.append(route)
from .academy_works import router as academy_works_router
app.include_router(academy_works_router)
from .academy_play import router as academy_play_router
app.include_router(academy_play_router)
from .desktop_api import router as desktop_router
if paths.is_desktop():
    app.include_router(desktop_router)
    from .desktop_media import router as desktop_media_router
    app.include_router(desktop_media_router)
else:
    from .browser_media import router as browser_media_router
    app.include_router(browser_media_router)


class AttemptIn(BaseModel):
    puzzle_id: str
    correct: bool
    ms: int = Field(default=0,ge=0,le=86_400_000)
    kp_ids: list[str] = []


class LevelIn(BaseModel):
    level: int


class ReviewIn(BaseModel):
    pgn: str
    color: str = "auto"
    depth: int = Field(default_factory=lambda: engine_service.settings()["review_depth"], ge=1, le=40)


# ---------------------------------------------------------------- 学员画像


@app.get("/api/bootstrap")
def bootstrap():
    learner_id = db.local_learner_id()
    learner = db.ensure_learner(learner_id)
    progress = db.kp_progress(learner_id)
    read_lessons = {r["lesson_id"] for r in db.query("SELECT lesson_id FROM lesson_read WHERE learner_id=?", (learner_id,))}
    lessons = []
    for lv in knowledge.LEVELS:
        lessons.append(
            {
                **lv,
                "lessons": [
                    {
                        "id": l["id"],
                        "title": l["title"],
                        "order": l["order"],
                        "kps": l["kps"],
                        "intro": l["intro"],
                        "done": l["id"] in read_lessons,
                    }
                    for l in knowledge.lessons_for_level(lv["id"])
                ],
            }
        )
    return {
        "learner": learner,
        "tutorials_published": knowledge.TUTORIALS_PUBLISHED,
        "practice_themes": [row["theme"] for row in db.query(
            "SELECT DISTINCT theme FROM puzzle_theme ORDER BY theme"
        )],
        "levels": lessons,
        "progress": progress,
        "stats": db.stats(learner_id),
        "kps": [
            {k: v for k, v in kp.items() if k in ("id", "name", "level", "group", "summary", "prereq", "themes")}
            for kp in knowledge.VISIBLE_KPS
        ],
        "puzzle_total": (db.one("SELECT COUNT(*) c FROM puzzle") or {"c": 0})["c"],
        "engine": engine.info(),
    }


@app.post("/api/level")
def set_level(body: LevelIn):
    if body.level not in (1, 2, 3):
        raise HTTPException(400, "level 必须是 1/2/3")
    lid = db.local_learner_id()
    db.ensure_learner(lid)
    db.set_level(lid, body.level)
    return {"learner": db.ensure_learner(lid, body.level)}


# ---------------------------------------------------------------- 课程


@app.get("/api/lessons/{lesson_id}")
def lesson(lesson_id: str):
    meta = knowledge.LESSON_BY_ID.get(lesson_id)
    if not meta:
        raise HTTPException(404, "没有这一课")
    lid = db.local_learner_id()
    learner = db.ensure_learner(lid)
    level = learner["level"]

    demo = None if lesson_id in {"l1-7","l2-7","l3-2","l3-3","l3-4"} else demos.for_lesson(lesson_id)
    out_meta = dict(meta)
    if demo:
        out_meta["example"] = demo

    quiz_spec = meta.get("quiz") or {}
    quiz = []
    if quiz_spec.get("count"):
        # 同一课、同一档的验收题是固定的，讲解与题目才对得上
        skip = [demo["source"]["puzzle_id"]] if demo else []
        quiz = puzzles.pick(
            quiz_spec.get("kps") or meta["kps"],
            level,
            limit=quiz_spec["count"],
            exclude=skip,
            seed=f"{lesson_id}:{level}",
        )
    return {
        "lesson": out_meta,
        "kps": [knowledge.KP_BY_ID[k] for k in meta["kps"]],
        "quiz": quiz,
        "level": level,
    }


@app.get("/api/practice")
def practice(level: int = 1, kp: str = "", count: int = 8):
    lid = db.local_learner_id()
    kp_ids = [k for k in kp.split(",") if k] or [k["id"] for k in knowledge.kps_for_level(level)]
    if not kp_ids:
        raise HTTPException(400, "没有可用的知识点")
    studied = db.studied_puzzles(lid)
    items = puzzles.pick(kp_ids, level, limit=count, exclude=studied if count < 12 else ())
    return {"puzzles": items, "kp_ids": kp_ids, "level": level}


@app.get("/api/puzzles/{puzzle_id}")
def get_puzzle(puzzle_id: str):
    item = puzzles.by_id(puzzle_id)
    if not item:
        raise HTTPException(404, "没有这道题")
    kp_ids = []
    for t in item["themes"]:
        kp_ids.extend(knowledge.THEME_TO_KPS.get(t, []))
    item["kp_ids"] = sorted(set(kp_ids))
    return item


@app.post("/api/attempt")
def attempt(body: AttemptIn):
    lid = db.local_learner_id()
    kp_ids = body.kp_ids
    if not kp_ids:
        item = puzzles.by_id(body.puzzle_id)
        if item:
            for t in item["themes"]:
                kp_ids.extend(knowledge.THEME_TO_KPS.get(t, []))
    progress,attempt_id = db.record_attempt(lid, body.puzzle_id, body.correct, body.ms, sorted(set(kp_ids)),return_id=True)
    personal.event(lid,"practice",str(attempt_id),
                   {"puzzle_id":body.puzzle_id,"correct":body.correct,"ms":body.ms,"kp_ids":kp_ids,"source":"client_reported"})
    training.record_legacy(lid,attempt_id,body.puzzle_id,body.correct,body.ms)
    training.reconcile(lid,'legacy_practice_finished')
    return {"ok": True, "progress": progress, "stats": db.stats(lid)}


# ---------------------------------------------------------------- 复盘


@app.post("/api/review")
def do_review(body: ReviewIn):
    lid = db.local_learner_id()
    learner = db.ensure_learner(lid)
    if not body.pgn.strip():
        raise HTTPException(400, "PGN 是空的")
    depth = max(1, min(40, body.depth))
    try:
        result = review.analyze_pgn(
            body.pgn,
            body.color,
            lid,
            learner["level"],
            engine_depth=depth,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"解析失败：{exc}")

    focus = result["focus"]
    for slot in ("review", "new"):
        entry = focus.get(slot)
        if not entry:
            continue
        entry["kp"] = knowledge.VISIBLE_KP_BY_ID.get(entry["kp_id"])
        entry["puzzles"] = puzzles.sample_for_review(entry["kp_id"], learner["level"], lid, 3)

    for f in result["findings"]:
        f["kp_name"] = knowledge.KP_BY_ID[f["kp_id"]]["name"]
    for t in result["turning_points"]:
        query = t.get("similar_query")
        if not query and t.get("best"):
            best = t["best"]
            query = {"fen": t["fen"], "uci": best["uci"], "pv": best.get("pv_uci")}
        t["similar_puzzles"] = similar.recommend(**query) if query else []
        if t.get("kp_id") and t["kp_id"] in knowledge.KP_BY_ID:
            t["kp_name"] = knowledge.KP_BY_ID[t["kp_id"]]["name"]
        else:
            t["kp_name"] = None

    review_id = db.save_review(lid, {
        "headers": result["headers"],
        "result": result["result"],
        "stats": result["stats"],
        "opening": openings.identify(result["moves"]),
        "player": result["player"],
        "player_resolution": result.get("player_resolution"),
        "analysis_version": result.get("analysis_version"),
        "classifier_version": result.get("classifier_version"),
        "verified_topics": sorted({f["kp_id"] for f in result["findings"]}),
        "focus": [f.get("kp_id") for f in [result["focus"].get("review"), result["focus"].get("new")] if f],
    }, body.pgn, body.color, depth, result)
    result["id"] = review_id
    if result.get("player_unknown"):
        result["personal_import"] = {
            "imported": False,
            "reason": "auto 执子颜色未匹配到平台用户名，未写入个人画像；可在设置添加用户名或手动选择执白/执黑后重新导入。",
        }
    else:
        result["personal_import"] = personal.import_games(
            lid, body.pgn, result["player"], review_id=review_id, analysis=result)
    result['training_feedback']=training.reconcile(lid,'review_finished')
    return result


@app.get("/api/review/recent")
def recent():
    lid = db.local_learner_id()
    return {"items": db.recent_reviews(lid, 8)}


@app.get("/api/review/saved")
def saved_reviews():
    return {"items": db.saved_reviews(db.local_learner_id())}


@app.get("/api/review/saved/{review_id}")
def saved_review(review_id: int):
    entry = db.saved_review(db.local_learner_id(), review_id)
    if entry is None:
        raise HTTPException(404, "没有这盘复盘")
    if not knowledge.TUTORIALS_PUBLISHED:
        for focus in (entry["res"].get("focus") or {}).values():
            if isinstance(focus, dict):
                focus.pop("kp", None)
    result = entry["res"]
    result.setdefault("analysis_version", "legacy")
    result["legacy_analysis"] = result.get("analysis_version") == "legacy"
    return entry


class ReviewPlyIn(BaseModel):
    ply: int = Field(ge=0)


@app.post("/api/review/saved/{review_id}/position")
def save_review_position(review_id: int, body: ReviewPlyIn):
    if not db.update_review_ply(db.local_learner_id(), review_id, body.ply):
        raise HTTPException(404, "没有这盘复盘")
    return {"ok": True}


@app.delete("/api/review/saved/{review_id}")
def delete_review(review_id: int):
    if not db.delete_review(db.local_learner_id(), review_id):
        raise HTTPException(404, "没有这盘复盘")
    personal.remove_review(db.local_learner_id(),review_id)
    return {"ok": True}


# ---------------------------------------------------------------- 杂项


@app.get("/api/engine")
def engine_info():
    return engine.info()


class IdentityIn(BaseModel):
    platform: str = "lichess"
    username: str = Field(min_length=1, max_length=50)


@app.get("/api/settings/identities")
def identities():
    lid = db.local_learner_id()
    return {"items": identity.list_identities(lid),
            "matching": "case_insensitive_alias_only", "elo_used": False}


@app.post("/api/settings/identities")
def add_identity(body: IdentityIn):
    try:
        return identity.add_identity(db.local_learner_id(), body.platform, body.username)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.delete("/api/settings/identities/{identity_id}")
def remove_identity(identity_id: str):
    if not identity.delete_identity(db.local_learner_id(), identity_id):
        raise HTTPException(404, "用户名不存在")
    return {"ok": True}


class IdentityResolutionIn(BaseModel):
    game_id: str = Field(min_length=1, max_length=64)
    platform: str = "lichess"
    white_user: str = ""
    black_user: str = ""
    color: str = Field(pattern="^(white|black)$")
    confirmed: bool = False


@app.post("/api/settings/identities/resolve")
def resolve_identity(body: IdentityResolutionIn):
    if not body.confirmed:
        raise HTTPException(409, "需要用户逐盘确认执子颜色")
    lid=db.local_learner_id()
    game=db.one("SELECT * FROM personal_game WHERE id=? AND learner_id=?",(body.game_id,lid))
    if not game: raise HTTPException(404,"棋局不存在或不属于当前档案")
    import json
    headers=json.loads(game["headers"])
    identity.record_resolution(lid, body.game_id, body.platform,
                               headers.get("White",""),headers.get("Black",""),body.color,"manual","user")
    db.execute("UPDATE personal_game SET player=? WHERE id=? AND learner_id=?",(body.color,body.game_id,lid))
    if game["analysis"]:
        result=json.loads(game["analysis"])
        result["player"]=body.color;result["player_unknown"]=False
        result["player_resolution"]={"status":"matched","color":body.color,"method":"manual","resolved":True}
        for move in result.get("moves",[]):move["is_player"]=move.get("side")==body.color
        result["findings"]=[f for f in result.get("all_findings",result.get("findings",[])) if f.get("side")==body.color]
        for turn in result.get("turning_points",[]):turn["is_player"]=turn.get("side")==body.color
        personal.store_analysis(lid,body.game_id,result,game["analysis_depth"] or 20)
        # Keep the dedup identity in sync with an explicit correction.
        import hashlib
        parsed,_=personal.parse_batch(game["pgn"],body.color)
        fingerprint=hashlib.sha256(json.dumps([game["initial"],parsed[0]["moves"],body.color,False]).encode()).hexdigest()
        with db.db() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS review_identity(learner_id TEXT,fingerprint TEXT,review_id INTEGER,PRIMARY KEY(learner_id,fingerprint))")
            conn.execute("DELETE FROM review_identity WHERE learner_id=? AND review_id=?",(lid,result["id"]))
            conn.execute("INSERT OR REPLACE INTO review_identity VALUES(?,?,?)",(lid,fingerprint,result["id"]))

    return {"ok":True,"game_id":body.game_id,"color":body.color,"engine_searches":0}



@app.get("/api/health")
def health():
    total = db.one("SELECT COUNT(*) c FROM puzzle")
    return {"ok": True, "puzzles": total["c"], "engine": engine.info()["available"], "time": time.time()}


class BranchIn(BaseModel):
    initial: str = Field(max_length=120)
    history: list[str] = Field(max_length=800)
    depth: int = Field(default=20, ge=1, le=30)


@app.post("/api/analysis/position")
def position(body: BranchIn):
    try:
        result = engine_service.analyse_position(
            None, initial=body.initial, history=body.history,
            depth=body.depth, multipv=1, priority="realtime")
        result.update(uci=result.get("best_uci"), san=result.get("best_san"),
                      pv=result.get("pv_san") or [])
        return result
    except ValueError as exc:
        raise HTTPException(400, "局面或变化走法非法") from exc


class MoveExplanationIn(BaseModel):
    fen: str = Field(max_length=120)
    recommended: str = Field(min_length=4, max_length=5)
    played: str = Field(min_length=4, max_length=5)
    initial: str | None = Field(default=None, max_length=120)
    history: list[str] = Field(default_factory=list, max_length=800)
    depth: int = Field(default=20, ge=1, le=30)
    reply_counts: tuple[int, int] = (3, 2)
    review_id: int | None = None
    ply: int | None = Field(default=None,ge=1,le=800)


@app.post("/api/analysis/explain-move")
def explain_move(body: MoveExplanationIn):
    try:
        if body.review_id is not None:
            # Saved-review Decode is strictly replay-only: no branch
            # generation, extension or engine search is allowed here.
            from .coach_api import owned_review, save_comparison
            if body.ply is None:
                raise ValueError("已保存复盘 Decode 需要 ply")
            saved = owned_review(body.review_id)
            if body.ply > len(saved["res"]["moves"]):
                raise ValueError("棋步非法")
            selected = saved["res"]["moves"][body.ply - 1]
            if selected["fen"] != body.fen or selected["uci"] != body.played:
                raise ValueError("比较与历史复盘不一致")
            decoded = decode_saved.decode_review(body.review_id, body.ply)
            result = {
                "status": decoded.get("status", "ok"),
                "source": "saved_review_pv_only",
                "generation": "stored_pv_no_search",
                "standard": decoded,
                "decode": decoded,
                "reused_actual_pv": True,
                "searches": 0,
            }
            result["analysis_record_id"] = save_comparison(
                body.review_id, body.ply, body.model_dump(), result)
            return result
        return move_explanation.explain(
            body.fen, body.recommended, body.played, initial=body.initial, history=body.history,
            depth=body.depth, reply_counts=body.reply_counts
        )
    except ValueError as exc:
        raise HTTPException(400, "局面、走法、棋步历史或搜索参数非法") from exc


class PositionDecodeIn(BranchIn):
    candidate: str | None = Field(default=None, max_length=16)
    reply_counts: tuple[int, int] = (3, 2)


@app.post("/api/analysis/decode-position")
def decode_position(body: PositionDecodeIn):
    try:
        return decode_saved.decode_path(body.initial, body.history)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc



class StabilityIn(MoveExplanationIn):
    depths: list[int] = Field(default_factory=lambda: [10, 12], min_length=1, max_length=4)
    reply_profiles: list[tuple[int, int]] = Field(default_factory=lambda: [(1, 1), (3, 2)], min_length=1, max_length=4)


@app.post("/api/analysis/concept-stability")
def concept_stability(body: StabilityIn):
    from .concept_stability import experiment
    try:
        return experiment(body.fen, body.recommended, body.played, depths=body.depths,
                          reply_profiles=body.reply_profiles, initial=body.initial, history=body.history)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class StaticFeaturesIn(BaseModel):
    fen: str = Field(max_length=120)


@app.post("/api/static-features")
def static_review_features(body: StaticFeaturesIn):
    from .review_features import inspect_static
    try:
        return inspect_static(body.fen)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class SimilarIn(BaseModel):
    fen: str = Field(max_length=120)
    uci: str = Field(max_length=5)
    pv: list[str] = Field(default_factory=list,max_length=8)


@app.post("/api/analysis/similar")
def similar_positions(body: SimilarIn):
    try:
        return {"puzzles": similar.recommend(body.fen, body.uci, body.pv)}
    except ValueError as exc:
        raise HTTPException(400, "局面或走法非法") from exc


@app.get("/api/openings")
def opening_list():
    return openings.PUBLISHED_OPENINGS


@app.get("/api/library")
def library(kp: str = "", theme: str = "",
            opening: str = "", studied: str = "", lo: int = 0, hi: int = 4000,
            after: str = "", limit: int = Query(24, ge=1, le=80)):
    filters = ["p.rating BETWEEN ? AND ?"]
    args = [lo, hi]
    if kp:
        tags = puzzles.themes_for_kps([kp])
        if not tags:
            return {"items": [], "next": None, "total": 0}
        marks = ",".join("?" for _ in tags)
        filters.append(f"EXISTS (SELECT 1 FROM puzzle_theme t WHERE t.puzzle_id=p.id AND t.theme IN ({marks}))")
        args.extend(tags)
    if theme:
        filters.append("EXISTS (SELECT 1 FROM puzzle_theme t WHERE t.puzzle_id=p.id AND t.theme=?)")
        args.append(theme)
    if opening.strip():
        filters.append("instr(lower(p.opening_tags), lower(?))>0")
        args.append(opening.strip())
    if studied in ("seen", "new"):
        prefix = "NOT " if studied == "new" else ""
        filters.append(prefix + "EXISTS (SELECT 1 FROM attempt a WHERE a.puzzle_id=p.id AND a.learner_id=?)")
        args.append(db.local_learner_id())
    where = " AND ".join(filters)
    total = db.one(f"SELECT COUNT(*) c FROM puzzle p WHERE {where}", args)["c"]
    rows = db.query(f"SELECT p.* FROM puzzle p WHERE {where} AND p.id>? ORDER BY p.id LIMIT ?",
                    (*args, after, limit+1))
    return {"items": [{k: r[k] for k in ("id","rating","themes","opening_tags")} for r in rows[:limit]],
            "next": rows[limit-1]["id"] if len(rows)>limit else None,"total":total}


@app.get("/api/knowledge/{kp_id}")
def concept(kp_id: str):
    item = knowledge.VISIBLE_KP_BY_ID.get(kp_id)
    if not item:
        raise HTTPException(404, "没有这个知识点")
    return {"kp": item, "lessons": [l for l in coach.catalog() if kp_id in l["kps"]]}


@app.post("/api/lessons/{lesson_id}/read")
def mark_read(lesson_id: str, body: LevelIn):
    if lesson_id not in knowledge.LESSON_BY_ID:
        raise HTTPException(404,"没有这一课")
    lid = db.local_learner_id()
    db.execute("INSERT OR IGNORE INTO lesson_read VALUES(?,?,?)", (lid,lesson_id,time.time()))
    return {"ok":True}


INDEX = os.path.join(WEB, "index.html")


@app.get("/health")
def healthz(challenge: str = Query(default="", max_length=64)):
    """Electron 启动等待与存活探针；不暴露用户数据。"""
    result = {"ok": True, "app": "chess-coach", "version": paths.app_version()}
    if _LOCAL_TOKEN and challenge:
        result["proof"] = hmac.new(_LOCAL_TOKEN.encode(), b"health:" + challenge.encode(), "sha256").hexdigest()
    return result


@app.get("/")
def index():
    return FileResponse(INDEX, media_type="text/html")


app.mount("/static", WebStaticFiles(directory=WEB), name="static")

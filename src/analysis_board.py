"""Shared analysis-board contract and API.

The source tree is immutable.  User moves and engine previews are separate
node origins and can never mutate the imported source.  Puzzle sources never
expose the hidden solution unless the user explicitly confirms a reveal.
"""

from __future__ import annotations

import hashlib
import io
import json
import time

import chess
import chess.pgn
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import engine_service, puzzles, db

router = APIRouter(prefix="/api/analysis-board", tags=["analysis-board"])
SESSION_VERSION = "analysis-board-v1"


class ReturnContext(BaseModel):
    route: str = Field(default="", max_length=300)
    review_id: int | None = None
    ply: int | None = Field(default=None, ge=0, le=800)
    source_id: str | None = Field(default=None, max_length=200)
    label: str = Field(default="", max_length=200)
    orientation: str | None = None
    analysis_perspective: str | None = None
    node_id: str | None = None


class SessionIn(BaseModel):
    type: str = Field(default="fen", pattern="^(fen|pgn|puzzle|tree)$")
    tree: dict | None = None
    fen: str | None = Field(default=None, max_length=120)
    pgn: str | None = Field(default=None, max_length=2_000_000)
    puzzle_id: str | None = Field(default=None, max_length=150)
    orientation: str = Field(default="white", pattern="^(white|black)$")
    return_context: ReturnContext = Field(default_factory=ReturnContext)
    exploration_history: list[str] = Field(default_factory=list, max_length=800)
    selected_history: list[str] = Field(default_factory=list, max_length=800)
    selected_ply: int = Field(default=0, ge=0, le=800)
    reveal: bool = False
    confirmed: bool = False


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _node_id(source_hash: str, parent_id: str, uci: str | None, index: int) -> str:
    return _hash(f"{source_hash}|{parent_id}|{uci}|{index}")[:24]


def _walk(game_node, board: chess.Board, parent_id: str, source_hash: str,
          nodes: dict, ply: int) -> list[str]:
    if ply > 800 or len(nodes) > 8000:
        raise ValueError("棋谱树超过支持的节点或深度上限")
    children = []
    for index, child in enumerate(game_node.variations):
        if not child.move or child.move not in board.legal_moves:
            raise ValueError("棋谱分支含非法或空着")
        try:
            san = board.san(child.move)
        except (ValueError, AssertionError) as exc:
            raise ValueError("棋谱分支非法") from exc
        if not child.move or child.move not in board.legal_moves:
            raise ValueError("棋谱分支含非法或空着")
        next_board = board.copy()
        next_board.push(child.move)
        node_id = _node_id(source_hash, parent_id, child.move.uci(), index)
        child_ids = _walk(child, next_board, node_id, source_hash, nodes, ply + 1)
        nodes[node_id] = {
            "id": node_id,
            "parent_id": parent_id,
            "ply": ply + 1,
            "san": san,
            "uci": child.move.uci(),
            "fen": next_board.fen(),
            "origin": "source",
            "mainline": index == 0,
            "comments": [child.comment] if child.comment else [],
            "nags": sorted(child.nags),
            "children": child_ids,
        }
        children.append(node_id)
    return children


def _pgn_session(pgn: str, source_hash: str) -> dict:
    from .personal import parse_batch
    parsed, errors = parse_batch(pgn, "white")
    if errors or len(parsed)!=1:
        import re
        text=re.sub(r'(?m)^\s*\[.*?\]\s*$', '', pgn)
        text=re.sub(r'\{[^}]*\}|;[^\n]*', '', text).strip()
        if text not in ('','*','1-0','0-1','1/2-1/2'):
            raise ValueError("需要一盘合法完整 PGN；包含未知符号或非法变化")
    game = chess.pgn.read_game(io.StringIO(pgn))
    if game is None:
        raise ValueError("无法解析 PGN")
    if game.errors:
        raise ValueError("PGN 含有非法或无法识别的棋步")
    board = game.board()
    if not board.is_valid():
        raise ValueError("PGN 起始局面非法")
    nodes = {
        "root": {
            "id": "root", "parent_id": None, "ply": 0, "san": None, "uci": None,
            "fen": board.fen(), "origin": "source", "mainline": True,
            "comments": [game.comment] if game.comment else [], "nags": [], "children": [],
        }
    }
    nodes["root"]["children"] = _walk(game, board, "root", source_hash, nodes, 0)
    return {"root_id": "root", "nodes": nodes, "headers": dict(game.headers)}


def _fen_session(fen: str, source_hash: str) -> dict:
    board = chess.Board(fen)
    if not board.is_valid():
        raise ValueError("局面非法")
    nodes = {"root": {
        "id": "root", "parent_id": None, "ply": 0, "san": None, "uci": None,
        "fen": board.fen(), "origin": "source", "mainline": True,
        "comments": [], "nags": [], "children": [],
    }}
    return {"root_id": "root", "nodes": nodes, "headers": {}}


def validate_tree(tree):
    nodes = tree.get("nodes", {})
    if not nodes or len(nodes) > 8000: raise ValueError("棋谱树节点数量非法")
    root = tree.get("root_id") or tree.get("root") or next((k for k,v in nodes.items() if not(v.get("parent_id") or v.get("parentId"))), None)
    if root not in nodes: raise ValueError("缺少根节点")
    first = chess.Board(nodes[root]["fen"])
    if not first.is_valid(): raise ValueError("根局面非法")
    validated, visited = {}, set()
    def visit(key, parent, board, ply):
        if key in visited or ply > 800: raise ValueError("棋谱树包含循环或超过800半步")
        visited.add(key)
        n = nodes[key]
        move = None
        if parent is not None:
            move_uci = n.get("uci") or n.get("move_uci")
            move = board.parse_uci(move_uci) if move_uci else board.parse_san(n["san"])
            if not move or move not in board.legal_moves: raise ValueError("分支走法非法")
            san = board.san(move); board = board.copy(); board.push(move)
        else: san = None
        if n.get("fen") and chess.Board(n["fen"]).board_fen() != board.board_fen(): raise ValueError("分支局面与走法不符")
        children = n.get("children", [])
        validated[key] = {"id":key,"parent_id":parent,"fen":board.fen(),"uci":move.uci() if move else None,
                          "san":san,"ply":ply,"children":children,"origin":n.get("origin","source"),
                          "comments":n.get("comments",[]),"nags":n.get("nags",[]),"mainline":n.get("mainline",True)}
        for child in children: visit(child,key,board,ply+1)
    visit(root,None,first,0)
    if len(visited)!=len(nodes): raise ValueError("棋谱树有未连接节点")
    return {"root_id":root,"nodes":validated,"headers":tree.get("headers",{})}


@router.post("/session")
def create_session(body: SessionIn):
    if body.type == "puzzle":
        if not body.puzzle_id:
            raise HTTPException(400, "需要题目 ID")
        if body.puzzle_id.startswith("personal:"):
            from .training import exercise
            try: item = exercise(db.local_learner_id(), body.puzzle_id)
            except ValueError: item = None
        else:
            item = puzzles.by_id(body.puzzle_id)
        if not item:
            raise HTTPException(404, "没有这道题")
        if body.reveal and not body.confirmed:
            raise HTTPException(403, "公开题目解答需要明确确认")
        board = chess.Board(item["fen"])
        if item.get("pre"):
            board.push_uci(item["pre"])
        source_hash = _hash(f"puzzle|{body.puzzle_id}|{board.fen()}")
        session = _fen_session(board.fen(), source_hash)
        session["headers"] = {"Event": "Puzzle", "PuzzleId": body.puzzle_id}
        session["source"] = {"type": "puzzle", "puzzle_id": body.puzzle_id,
                             "immutable": True, "hash": source_hash,
                             "fen": board.fen(),
                             "solution_visibility": "revealed" if body.reveal else "hidden"}
        if body.reveal:
            game = chess.pgn.Game();game.setup(board);node=game
            for uci in item["solution"]:
                move=node.board().parse_uci(uci);node=node.add_variation(move)
            parsed=_pgn_session(str(game),source_hash)
            session.update(parsed)
        session["solution"] = list(item["solution"]) if body.reveal else None
        session["solution_message"] = ("已由用户明确揭示" if body.reveal
                                       else "未揭示：前端和 Agent 都不会收到隐藏解答")
    elif body.type == "tree":
        try:
            session = validate_tree(body.tree or {})
        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(400, str(exc)) from exc
        source_hash = _hash(json.dumps(session, sort_keys=True))
        session["source"] = {"type": "tree", "immutable": True, "hash": source_hash, "tree": body.tree}
    elif body.type == "pgn":
        if not body.pgn or not body.pgn.strip():
            raise HTTPException(400, "PGN 为空")
        source_hash = _hash("pgn|" + body.pgn.strip())
        try:
            parsed = _pgn_session(body.pgn, source_hash)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        session = parsed
        session["source"] = {"type": "pgn", "immutable": True, "hash": source_hash,
                             "pgn_size": len(body.pgn), "pgn": body.pgn
                             if len(body.pgn) <= 200_000 else None}
        session["solution"] = None
        session["solution_message"] = "无隐藏解答"
    else:
        if not body.fen:
            raise HTTPException(400, "需要 FEN")
        source_hash = _hash("fen|" + body.fen.strip())
        try:
            session = _fen_session(body.fen, source_hash)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        session["source"] = {"type": "fen", "immutable": True, "hash": source_hash,
                             "fen": body.fen}
        session["solution"] = None
        session["solution_message"] = "无隐藏解答"
    selected = session["root_id"]
    for uci in body.selected_history:
        child = next((c for c in session["nodes"][selected]["children"] if session["nodes"][c]["uci"] == uci), None)
        if child is None: raise HTTPException(400, "选中节点不在来源棋谱树中")
        selected = child
    if not body.selected_history:
        for _ in range(body.selected_ply):
            children = session["nodes"][selected]["children"]
            if not children: break
            selected = children[0]
    if body.exploration_history:
        selected = session["root_id"]
        probe = chess.Board(session["nodes"][selected]["fen"])
        for index, uci in enumerate(body.exploration_history):
            try: move = probe.parse_uci(uci)
            except ValueError as exc: raise HTTPException(400,"探索路径包含非法着法") from exc
            child = next((c for c in session["nodes"][selected]["children"] if session["nodes"][c]["uci"] == uci), None)
            san = probe.san(move); probe.push(move)
            if child is None:
                child = _node_id(source_hash, selected, uci, 999)
                session["nodes"][child] = {"id":child,"parent_id":selected,"ply":index+1,"fen":probe.fen(),
                    "san":san,"uci":uci,"origin":"user","children":[],"mainline":False,"comments":[],"nags":[]}
                session["nodes"][selected]["children"].append(child)
            selected = child
    return {
        "selected_id": selected,
        "schema_version": SESSION_VERSION,
        "source": session["source"],
        "root_id": session["root_id"],
        "nodes": session["nodes"],
        "headers": session.get("headers", {}),
        "orientation": body.orientation,
        "return_context": body.return_context.model_dump(),
        "solution": session.get("solution"),
        "solution_message": session.get("solution_message"),
        "immutable": True,
        "created_at": time.time(),
    }


class MoveIn(BaseModel):
    fen: str = Field(max_length=120)
    uci: str | None = Field(default=None, max_length=5)
    san: str | None = Field(default=None, max_length=12)
    initial: str | None = Field(default=None, max_length=120)
    history: list[str] = Field(default_factory=list, max_length=800)
    origin: str = Field(default="user", pattern="^(user|engine|source)$")
    parent_id: str | None = Field(default=None, max_length=64)


@router.post("/move")
def make_move(body: MoveIn):
    try:
        board = engine_service.replay(body.initial, body.history, body.fen)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    move = None
    if body.uci:
        try:
            candidate = chess.Move.from_uci(body.uci)
            if candidate in board.legal_moves:
                move = candidate
        except ValueError:
            pass
    if move is None and body.san:
        try:
            move = board.parse_san(body.san)
        except ValueError:
            move = None
    if move is None or move not in board.legal_moves:
        raise HTTPException(400, "走法非法")
    san = board.san(move)
    board.push(move)
    return {
        "schema_version": SESSION_VERSION,
        "node": {
            "id": _node_id(_hash(body.fen), body.parent_id or "root", move.uci(), 0),
            "parent_id": body.parent_id,
            "ply": len(body.history) + 1,
            "san": san, "uci": move.uci(), "fen": board.fen(),
            "origin": body.origin, "mainline": False,
            "comments": [], "nags": [], "children": [],
        },
        "status": "ok",
        "legal_moves": sorted(item.uci() for item in board.legal_moves),
        "terminal": engine_service._terminal(board),
    }


class AnalyseIn(BaseModel):
    fen: str | None = Field(default=None, max_length=120)
    initial: str | None = Field(default=None, max_length=120)
    history: list[str] = Field(default_factory=list, max_length=800)
    depth: int = Field(default=engine_service.DEFAULT_REVIEW_DEPTH, ge=1,
                       le=engine_service.MAX_DEPTH)
    multipv: int = Field(default=1, ge=1, le=1)
    use_cache: bool = True


@router.post("/analyse")
def analyse(body: AnalyseIn):
    try:
        return engine_service.analyse_position(
            body.fen, initial=body.initial, history=body.history,
            depth=body.depth, multipv=body.multipv, use_cache=body.use_cache,
            priority="realtime",
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class RealtimeIn(BaseModel):
    client_id: str = Field(default="default", max_length=80)
    request_id: int | None = Field(default=None, ge=1)
    session_id: str | None = Field(default=None, max_length=64)
    fen: str | None = Field(default=None, max_length=120)
    initial: str | None = Field(default=None, max_length=120)
    history: list[str] = Field(default_factory=list, max_length=800)
    target: int = Field(default_factory=lambda: engine_service.settings()["realtime_depth"], ge=1,
                        le=engine_service.MAX_DEPTH)


@router.post("/realtime/start")
def realtime_start(body: RealtimeIn):
    try:
        board = engine_service.replay(body.initial, body.history, body.fen)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    result = engine_service.REALTIME.start(
        body.request_id, client_id=body.client_id, session_id=body.session_id,
        fen=None if body.initial else board.fen(),
        initial=body.initial, history=body.history,
        target=body.target, multipv=1,
    )
    if result.get("status") == "stale":
        return result
    return result


@router.post("/realtime/{session_id}/stop")
def realtime_stop(session_id: str):
    return engine_service.REALTIME.stop(session_id)


@router.post("/realtime/{session_id}/resume")
def realtime_resume(session_id: str, target: int | None = None):
    return engine_service.REALTIME.resume(session_id, target)


@router.get("/realtime/{session_id}")
def realtime_status(session_id: str):
    return engine_service.REALTIME.status(session_id)


@router.post("/reveal")
def reveal(body: SessionIn):
    body.reveal = True
    if not body.confirmed:
        raise HTTPException(403, "需要明确查看解法")
    return create_session(body)


class DecodeIn(BaseModel):
    initial: str = Field(max_length=120)
    history: list[str] = Field(default_factory=list, max_length=800)
    node_ids: list[str] = Field(default_factory=list, max_length=801)


@router.post("/decode")
def decode_existing(body: DecodeIn):
    from .decode_saved import decode_path
    try:
        result = decode_path(body.initial, body.history, body.node_ids)
        db.execute("CREATE TABLE IF NOT EXISTS analysis_node_decode(id TEXT PRIMARY KEY,payload TEXT NOT NULL,updated_at REAL NOT NULL)")
        db.execute("INSERT OR REPLACE INTO analysis_node_decode VALUES(?,?,?)",
                   (result["decision_id"], json.dumps(result, ensure_ascii=False), time.time()))
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/source/{kind}/{source_id}")
def source_session(kind: str, source_id: str, ply: int = 0, tree_id: str | None = None):
    lid = db.local_learner_id()
    if kind == "video":
        import re
        from .tutorial_page import PAGES
        if not re.fullmatch(r"[a-f0-9]{24}",source_id):raise HTTPException(400,"视频产物ID非法")
        path=PAGES/source_id/'tutorial-data.json'
        if not path.is_file():raise HTTPException(404,"视频棋谱尚未生成")
        data=json.loads(path.read_text(encoding='utf8'))
        key=tree_id or str(data['tree_order'][0])
        tree=data['trees'].get(key)
        if tree is None:raise HTTPException(404,"棋谱树不存在")
        nodes={i:{**n,'uci':n.get('move_uci'),'parent_id':n.get('parentId')} for i,n in tree['nodes'].items()}
        return create_session(SessionIn(type="tree",tree={"root_id":tree['root'],"nodes":nodes},selected_ply=ply,
            return_context=ReturnContext(route='/tutorial/'+source_id,source_id=key,label='返回视频棋谱')))
    if kind == "history":
        row = db.one("SELECT pgn,player FROM personal_game WHERE id=? AND learner_id=?", (source_id,lid))
        if not row: raise HTTPException(404, "棋局不存在")
        return create_session(SessionIn(type="pgn", pgn=row["pgn"], orientation=row["player"], selected_ply=ply))
    if kind == "review":
        row = db.saved_review(lid, int(source_id))
        if not row: raise HTTPException(404, "复盘不存在")
        return create_session(SessionIn(type="pgn", pgn=row["pgn"], orientation=row["res"]["player"], selected_ply=ply))
    raise HTTPException(400, "不支持的来源")


class EngineSettings(BaseModel):
    review_depth: int = Field(default=20, ge=1, le=40)
    realtime_depth: int = Field(default=30, ge=1, le=40)
    threads: int = Field(default=1, ge=1, le=32)
    hash_mb: int = Field(default=128, ge=16, le=4096)
    concurrency: int = Field(default=1, ge=1, le=8)


@router.get("/settings")
def get_settings():
    return engine_service.settings()


@router.post("/settings")
def set_settings(body: EngineSettings):
    if body.threads * body.concurrency > max(1, __import__("os").cpu_count() or 1):
        raise HTTPException(400, "线程数乘并发数不能超过逻辑 CPU 数")
    import os
    memory=None
    if os.name=='nt':
        import ctypes
        class Memory(ctypes.Structure):
            _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong),*[(n,ctypes.c_ulonglong) for n in ('total','available','page_total','page_available','virtual_total','virtual_available','extended')]]
        status=Memory();status.length=ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):memory=status.total
    if memory and body.hash_mb*body.concurrency*1024**2>memory*.5:
        raise HTTPException(400,"总 Hash 预算不能超过物理内存的一半，请减少 Hash 或并发")
    engine_service.settings()  # additive table
    db.execute("INSERT OR REPLACE INTO engine_settings VALUES(1,?)", (body.model_dump_json(),))
    return engine_service.settings()

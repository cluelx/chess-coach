"""Read-only scanner and local search prototype for existing chess tutorials."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

try:
    import chess
except ImportError:
    chess = None


VERSION = "tutorial-index-v1"
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_ROOT = SCRIPT_DIR.parents[1]
DEFAULT_DB = DEFAULT_ROOT / "data" / "tutorial-index-v1.sqlite3"
DEFAULT_REPORT = DEFAULT_ROOT / "data" / "tutorial-index-coverage.md"

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS tutorials (
  tutorial_id TEXT PRIMARY KEY,
  title TEXT,
  platform TEXT,
  video_id TEXT,
  source_url TEXT,
  author TEXT,
    author_status TEXT NOT NULL,
  local_url TEXT,
  generated_at TEXT,
  board_verified INTEGER,
  recognition_status TEXT,
  completeness_status TEXT,
  quality_status TEXT NOT NULL,
  warnings_json TEXT NOT NULL,
  pending_json TEXT NOT NULL,
  metadata_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS segments (
  tutorial_id TEXT NOT NULL REFERENCES tutorials(tutorial_id) ON DELETE CASCADE,
  segment_id TEXT NOT NULL,
  ordinal INTEGER NOT NULL,
  start_s REAL,
  end_s REAL,
  text TEXT NOT NULL,
  source_path TEXT NOT NULL,
  PRIMARY KEY(tutorial_id, segment_id)
);
CREATE TABLE IF NOT EXISTS nodes (
  tutorial_id TEXT NOT NULL REFERENCES tutorials(tutorial_id) ON DELETE CASCADE,
  tree_id TEXT NOT NULL,
  node_id TEXT NOT NULL,
  parent_id TEXT,
  fen TEXT,
  fen_valid INTEGER,
  exact_fen TEXT,
  position_key TEXT,
  board_key TEXT,
  ply INTEGER,
  state_status TEXT,
  issues_json TEXT NOT NULL,
  inferred INTEGER,
  source_path TEXT NOT NULL,
  quality_json TEXT NOT NULL,
  PRIMARY KEY(tutorial_id, tree_id, node_id)
);
CREATE INDEX IF NOT EXISTS idx_segments_time ON segments(tutorial_id,start_s,end_s);
CREATE INDEX IF NOT EXISTS idx_nodes_position ON nodes(position_key);
CREATE INDEX IF NOT EXISTS idx_nodes_board ON nodes(board_key);
CREATE TABLE IF NOT EXISTS segment_nodes (
  tutorial_id TEXT NOT NULL,
  segment_id TEXT NOT NULL,
  tree_id TEXT NOT NULL,
  node_id TEXT NOT NULL,
  time_s REAL,
  status TEXT,
  relationship TEXT,
  confidence TEXT,
  inferred INTEGER,
  evidence_json TEXT NOT NULL,
  source_path TEXT NOT NULL,
  PRIMARY KEY(tutorial_id, segment_id, tree_id, node_id, source_path),
  FOREIGN KEY(tutorial_id,segment_id) REFERENCES segments(tutorial_id,segment_id) ON DELETE CASCADE,
  FOREIGN KEY(tutorial_id,tree_id,node_id) REFERENCES nodes(tutorial_id,tree_id,node_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS source_files (
  path TEXT PRIMARY KEY,
  size_bytes INTEGER NOT NULL,
  mtime_ns INTEGER NOT NULL,
  sha256 TEXT NOT NULL,
  parse_status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS failures (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_path TEXT NOT NULL,
  error TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS search_fts USING fts5(
  tutorial_id UNINDEXED, segment_id UNINDEXED, start_s UNINDEXED, end_s UNINDEXED,
  kind UNINDEXED, source_path UNINDEXED, text, tokenize='unicode61'
);
"""


def _json_file(path: Path) -> tuple[Any | None, str | None]:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig")), None
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def _source_record(path: Path, root: Path, status: str) -> dict[str, Any]:
    data = path.read_bytes()
    stat = path.stat()
    return {"path": path.relative_to(root).as_posix(), "size_bytes": stat.st_size,
            "mtime_ns": stat.st_mtime_ns, "sha256": hashlib.sha256(data).hexdigest(), "parse_status": status}


def _safe_int(value: Any) -> int | None:
    return int(bool(value)) if value is not None else None


def _fen_info(fen: Any) -> dict[str, Any]:
    result = {"fen": fen if isinstance(fen, str) else None, "fen_valid": None,
              "exact_fen": None, "position_key": None, "board_key": None}
    if not isinstance(fen, str) or not fen.strip() or chess is None:
        return result
    try:
        board = chess.Board(fen)
        result["fen_valid"] = int(board.is_valid())
        if not board.is_valid():
            return result
        result["exact_fen"] = board.fen()
        ep = chess.square_name(board.ep_square) if board.ep_square is not None and board.has_legal_en_passant() else "-"
        result["position_key"] = " ".join((board.board_fen(), "w" if board.turn else "b", board.castling_xfen(), ep))
        result["board_key"] = board.board_fen()
    except (ValueError, TypeError):
        result["fen_valid"] = 0
    return result


def _load_all_json(path: Path, root: Path, files: dict[str, dict[str, Any]], failures: list[dict[str, str]]) -> Any | None:
    if not path.is_file():
        return None
    data, error = _json_file(path)
    relative = path.relative_to(root).as_posix()
    files[relative] = _source_record(path, root, "error" if error else "ok")
    if error:
        failures.append({"source_path": relative, "error": error})
        return None
    return data


def _source_map(root: Path, failures: list[dict[str, str]], data_dir: Path | None = None) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    source_files: dict[str, dict[str, Any]] = {}
    intake: dict[str, dict[str, Any]] = {}
    data_dir = data_dir or root / "data"
    intake_dir = data_dir / "video-intake"
    if intake_dir.is_dir():
        for folder in sorted(path for path in intake_dir.iterdir() if path.is_dir() and re.fullmatch(r"[a-f0-9]{24}", path.name)):
            intake_id = folder.name
            media_path, transcript_path = folder / "media.json", folder / "transcript.json"
            for expected in (media_path, transcript_path):
                if not expected.is_file():
                    failures.append({"source_path": expected.relative_to(root).as_posix(), "error": "required intake JSON is missing"})
            media = _load_all_json(media_path, root, source_files, failures)
            transcript = _load_all_json(transcript_path, root, source_files, failures)
            intake[intake_id] = {"media": media if isinstance(media, dict) else None,
                                 "transcript": transcript if isinstance(transcript, dict) else None,
                                 "media_path": media_path, "transcript_path": transcript_path}

    pages: dict[str, dict[str, Any]] = {}
    page_dir = data_dir / "tutorial-pages"
    if page_dir.is_dir():
        for folder in sorted(path for path in page_dir.iterdir() if path.is_dir() and re.fullmatch(r"[a-f0-9]{24}", path.name)):
            tutorial_id = folder.name
            if not (folder / "tutorial-data.json").is_file():
                failures.append({"source_path": (folder / "tutorial-data.json").relative_to(root).as_posix(), "error": "generated tutorial data is missing"})
            page_data = _load_all_json(folder / "tutorial-data.json", root, source_files, failures)
            alignment = _load_all_json(folder / "alignment.json", root, source_files, failures)
            meta = _load_all_json(folder / "meta.json", root, source_files, failures)
            pages[tutorial_id] = {"data": page_data if isinstance(page_data, dict) else None,
                                  "alignment": alignment if isinstance(alignment, dict) else None,
                                  "meta": meta if isinstance(meta, dict) else None,
                                  "folder": folder}

    parse_by_sha: dict[str, dict[str, Any]] = {}
    parse_dir = data_dir / "video-parses"
    if parse_dir.is_dir():
        for folder in sorted(path for path in parse_dir.iterdir() if path.is_dir() and re.fullmatch(r"[a-f0-9]{64}", path.name)):
            sha = folder.name
            if not (folder / "manifest.json").is_file():
                failures.append({"source_path": (folder / "manifest.json").relative_to(root).as_posix(), "error": "parser manifest is missing"})
            manifest = _load_all_json(folder / "manifest.json", root, source_files, failures)
            graph_path = folder / "result" / "graph.json"
            if not graph_path.is_file():
                failures.append({"source_path": graph_path.relative_to(root).as_posix(), "error": "parser graph is missing"})
            graph = _load_all_json(graph_path, root, source_files, failures)
            parse_by_sha[sha] = {"manifest": manifest if isinstance(manifest, dict) else None,
                                 "graph": graph if isinstance(graph, dict) else None,
                                 "graph_path": graph_path, "manifest_path": folder / "manifest.json",
                                 "review_exists": (folder / "result" / "review.html").is_file()}
    return source_files, {"data_dir": data_dir, "intake": intake, "pages": pages, "parse_by_sha": parse_by_sha}


def _collect_pending(manifest: dict[str, Any] | None) -> list[Any] | None:
    if manifest is None:
        return None
    summary = manifest.get("summary") or {}
    pending = summary.get("pending_deep_ambiguities")
    decisions = manifest.get("review_decisions")
    result = []
    if pending:
        result.extend(pending if isinstance(pending, list) else [pending])
    if isinstance(decisions, list):
        result.extend(item for item in decisions if isinstance(item, dict) and item.get("status") == "pending")
    return result


def _tutorial_bundle(root: Path, tutorial_id: str, parts: dict[str, Any]) -> dict[str, Any]:
    intake = parts["intake"].get(tutorial_id, {})
    page = parts["pages"].get(tutorial_id, {})
    media = intake.get("media") or {}
    transcript = intake.get("transcript") or {}
    page_data = page.get("data") or {}
    page_video = page_data.get("video") or {}
    meta = page.get("meta") or {}
    media_sha = media.get("sha256") or meta.get("media_sha256") or page_video.get("sha256")
    parsed = parts["parse_by_sha"].get(media_sha, {}) if media_sha else {}
    manifest = parsed.get("manifest")
    graph = parsed.get("graph")

    page_dir = page.get("folder")
    page_available = bool(page_data and meta)
    completeness = (media.get("media_completeness") or {}).get("status")
    can_build_page = bool(media and transcript and graph and completeness == "duration_verified")
    local_url = f"/tutorial/{tutorial_id}" if page_available or can_build_page else None
    segments = page_data.get("segments") if page_data else transcript.get("segments", [])
    segments = segments if isinstance(segments, list) else []
    source_transcript = (parts.get("data_dir", root / "data") / "video-intake" / tutorial_id / "transcript.json").relative_to(root).as_posix()
    segment_rows = []
    for ordinal, segment in enumerate(segments):
        if not isinstance(segment, dict):
            continue
        segment_rows.append({"segment_id": str(segment.get("id", f"segment-{ordinal}")), "ordinal": ordinal,
                             "start_s": segment.get("start_s"), "end_s": segment.get("end_s"),
                             "text": str(segment.get("text") or ""),
                             "source_path": f"{source_transcript}#/segments/{ordinal}"})

    nodes: dict[tuple[str, str], dict[str, Any]] = {}
    raw_nodes = graph.get("nodes", []) if isinstance(graph, dict) else []
    graph_path = parsed.get("graph_path")
    graph_source = graph_path.relative_to(root).as_posix() if graph_path and graph_path.is_file() else ""
    if isinstance(raw_nodes, list):
        for ordinal, raw in enumerate(raw_nodes):
            if not isinstance(raw, dict) or raw.get("id") is None:
                continue
            node_id = str(raw["id"])
            tree_id = str(raw.get("tree", "0"))
            path = f"{graph_source}#/nodes/{ordinal}" if graph_source else ""
            nodes[(tree_id, node_id)] = {"tree_id": tree_id, "node_id": node_id,
                "parent_id": str(raw.get("parent")) if raw.get("parent") is not None else None,
                "fen": raw.get("fen"), "ply": raw.get("ply"), "state_status": raw.get("state_status"),
                "issues": raw.get("issues") or [], "inferred": raw.get("bridge_assumption"),
                "source_path": path, "quality": {"state_status": raw.get("state_status"), "issues": raw.get("issues"),
                    "bridge_assumption": raw.get("bridge_assumption"), "sources": raw.get("sources")}} 

    page_trees = page_data.get("trees") if isinstance(page_data, dict) else None
    if isinstance(page_trees, dict):
        page_source = (page_dir / "tutorial-data.json").relative_to(root).as_posix() if page_dir else ""
        for tree_id, tree in page_trees.items():
            for node_id, node in (tree.get("nodes") or {}).items():
                identity = (str(tree_id), str(node_id))
                path = f"{page_source}#/trees/{tree_id}/nodes/{node_id}"
                existing = nodes.get(identity)
                if existing:
                    existing["source_path"] = json.dumps([existing["source_path"], path], ensure_ascii=False)
                    existing["quality"]["page_node"] = node
                    for field, page_field in (("parent_id", "parentId"), ("fen", "fen"), ("ply", "ply"),
                                              ("state_status", "state_status"), ("inferred", "inferred")):
                        if existing.get(field) is None and node.get(page_field) is not None:
                            existing[field] = node[page_field]
                    if not existing.get("issues") and node.get("issues"):
                        existing["issues"] = node["issues"]
                else:
                    nodes[identity] = {"tree_id": str(tree_id), "node_id": str(node_id),
                        "parent_id": str(node.get("parentId")) if node.get("parentId") is not None else None,
                        "fen": node.get("fen"), "ply": node.get("ply"), "state_status": node.get("state_status"),
                        "issues": node.get("issues") or [], "inferred": node.get("inferred"), "source_path": path,
                        "quality": {"page_node": node}}

    node_rows = []
    node_errors = []
    invalid_nodes = 0
    for node in nodes.values():
        fen = _fen_info(node.get("fen"))
        invalid_nodes += fen["fen_valid"] == 0
        if fen["fen_valid"] == 0:
            node_errors.append({"source_path": node["source_path"], "error": f"invalid FEN for node {node['node_id']}"})
        node_rows.append({**node, **fen})

    warnings: list[Any] = []
    for source in (media, transcript, meta):
        value = source.get("warnings") if isinstance(source, dict) else None
        if value:
            warnings.extend(value if isinstance(value, list) else [value])
    board_verified = media.get("board_verified") if isinstance(media, dict) else page_video.get("board_verified")
    if board_verified is False and not any(str(warning).startswith("board_verified=false") for warning in warnings):
        warnings.append("board_verified=false")
    if not intake.get("media"):
        warnings.append("media.json missing or unreadable")
    if not intake.get("transcript"):
        warnings.append("transcript.json missing or unreadable")
    recognition_status = manifest.get("status") if isinstance(manifest, dict) else None
    pending = _collect_pending(manifest)
    if recognition_status and recognition_status != "completed" and not pending:
        pending = [{"status": recognition_status}]
    if invalid_nodes:
        warnings.append(f"invalid_fen_nodes={invalid_nodes}")
    if not warnings:
        warnings = []
    if warnings or pending:
        quality_status = "needs_review"
    elif recognition_status == "completed" and board_verified is True:
        quality_status = "reported_complete_unverified"
    else:
        quality_status = "unknown"

    title = media.get("title") or page_video.get("title")
    platform = media.get("platform") or page_video.get("platform")
    video_id = media.get("video_id") or page_video.get("video_id")
    source_url = media.get("source_url") or page_video.get("source_url")
    author = media.get("author") or page_video.get("author")
    local_url_status = "page_data_present" if page_available else "build_prerequisites_met" if can_build_page else "unavailable_missing_local_artifacts"
    built_at = meta.get("built_at") if isinstance(meta, dict) else None
    if author is None:
        author_state = "missing"
    else:
        author_state = "present_in_source"
    return {
        "tutorial": {"tutorial_id": tutorial_id, "title": title, "platform": platform, "video_id": video_id,
            "source_url": source_url, "author": author, "author_status": author_state, "local_url": local_url,
            "generated_at": built_at, "board_verified": _safe_int(board_verified), "recognition_status": recognition_status,
            "completeness_status": completeness, "quality_status": quality_status,
            "warnings": warnings, "pending": pending,
            "metadata": {"media": media, "transcript": {key: transcript.get(key) for key in ("source", "model", "language", "language_probability", "completeness", "timestamp_basis", "warnings")} if transcript else None,
                         "page_stats": meta.get("stats") if isinstance(meta, dict) else None,
                         "recognition_summary": manifest.get("summary") if isinstance(manifest, dict) else None,
                         "review_html_available": parsed.get("review_exists"), "local_url_status": local_url_status,
                         "external_source_probe": "not_performed"}},
        "segments": segment_rows, "nodes": node_rows, "node_errors": node_errors, "page_data": page_data,
    }


def _position_links(tutorial_id: str, bundle: dict[str, Any], failures: list[dict[str, str]]) -> list[dict[str, Any]]:
    page_data = bundle["page_data"]
    if not isinstance(page_data, dict):
        return []
    links = []
    segments = page_data.get("segments", [])
    nodes = {(node["tree_id"], node["node_id"]): node for node in bundle["nodes"]}
    segments_source = "data/tutorial-pages/" + tutorial_id + "/tutorial-data.json"
    for ordinal, segment in enumerate(segments):
        if not isinstance(segment, dict):
            continue
        for position_index, position in enumerate(segment.get("positions", []) or []):
            if not isinstance(position, dict):
                continue
            tree_id, node_id = str(position.get("tree", "0")), str(position.get("node_id", ""))
            if not node_id or (tree_id, node_id) not in nodes:
                failures.append({"source_path": f"{segments_source}#/segments/{ordinal}/positions/{position_index}",
                                 "error": "alignment references missing node; retained as source failure"})
                continue
            links.append({"tutorial_id": tutorial_id, "segment_id": str(segment.get("id", f"segment-{ordinal}")),
                "tree_id": tree_id, "node_id": node_id, "time_s": position.get("time_s"),
                "status": position.get("status"), "relationship": position.get("relationship"),
                "confidence": position.get("confidence"), "inferred": position.get("inferred"),
                "evidence": position.get("evidence") or [],
                "source_path": f"{segments_source}#/segments/{ordinal}/positions/{position_index}"})
    return links


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def build_index(root: Path | str = DEFAULT_ROOT, db_path: Path | str = DEFAULT_DB, *, data_dir: Path | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    root, db_path = Path(root).resolve(), Path(db_path).resolve()
    failures: list[dict[str, str]] = []
    source_files, parts = _source_map(root, failures, data_dir)
    tutorial_ids = sorted(set(parts["intake"]) | set(parts["pages"]))
    bundles = [_tutorial_bundle(root, tutorial_id, parts) for tutorial_id in tutorial_ids]
    for bundle in bundles:
        failures.extend(bundle["node_errors"])
    links_by_tutorial = {bundle["tutorial"]["tutorial_id"]: _position_links(bundle["tutorial"]["tutorial_id"], bundle, failures) for bundle in bundles}

    conn = _connect(db_path)
    try:
        previous = {row["path"]: row["sha256"] for row in conn.execute("SELECT path,sha256 FROM source_files")}
        old_tutorials = {row["tutorial_id"] for row in conn.execute("SELECT tutorial_id FROM tutorials")}
        old_source_paths = set(previous)
        new_source_paths = set(source_files)
        changed = sorted(path for path, item in source_files.items() if previous.get(path) != item["sha256"])
        removed = sorted(old_source_paths - new_source_paths)
        unchanged = sorted(path for path, item in source_files.items() if previous.get(path) == item["sha256"])

        with conn:
            for table in ("search_fts", "segment_nodes", "nodes", "segments", "tutorials", "source_files", "failures"):
                conn.execute(f"DELETE FROM {table}")
            for bundle in bundles:
                tutorial = bundle["tutorial"]
                conn.execute("INSERT INTO tutorials VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                    tutorial["tutorial_id"], tutorial["title"], tutorial["platform"], tutorial["video_id"],
                    tutorial["source_url"], tutorial["author"], "present_in_source" if tutorial["author"] is not None else "missing",
                    tutorial["local_url"], tutorial["generated_at"],
                    tutorial["board_verified"], tutorial["recognition_status"], tutorial["completeness_status"],
                    tutorial["quality_status"], json.dumps(tutorial["warnings"], ensure_ascii=False),
                    json.dumps(tutorial["pending"], ensure_ascii=False), json.dumps(tutorial["metadata"], ensure_ascii=False)))
                for segment in bundle["segments"]:
                    conn.execute("INSERT OR REPLACE INTO segments VALUES(?,?,?,?,?,?,?)", (
                        tutorial["tutorial_id"], segment["segment_id"], segment["ordinal"], segment["start_s"],
                        segment["end_s"], segment["text"], segment["source_path"]))
                    if segment["text"].strip():
                        conn.execute("INSERT INTO search_fts(tutorial_id,segment_id,start_s,end_s,kind,source_path,text) VALUES(?,?,?,?,?,?,?)", (
                            tutorial["tutorial_id"], segment["segment_id"], segment["start_s"], segment["end_s"],
                            "subtitle", segment["source_path"], segment["text"]))
                if tutorial["title"]:
                    conn.execute("INSERT INTO search_fts(tutorial_id,segment_id,start_s,end_s,kind,source_path,text) VALUES(?,?,?,?,?,?,?)", (
                        tutorial["tutorial_id"], None, None, None, "title", f"data/video-intake/{tutorial['tutorial_id']}/media.json#/title", tutorial["title"]))
                for node in bundle["nodes"]:
                    conn.execute("INSERT OR REPLACE INTO nodes VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                        tutorial["tutorial_id"], node["tree_id"], node["node_id"], node["parent_id"], node["fen"],
                        node["fen_valid"], node["exact_fen"], node["position_key"], node["board_key"], node["ply"],
                        node["state_status"], json.dumps(node["issues"], ensure_ascii=False),
                        int(bool(node["inferred"])) if node["inferred"] is not None else None,
                        node["source_path"], json.dumps(node["quality"], ensure_ascii=False)))
                for link in links_by_tutorial[tutorial["tutorial_id"]]:
                    conn.execute("INSERT OR IGNORE INTO segment_nodes VALUES(?,?,?,?,?,?,?,?,?,?,?)", (
                        link["tutorial_id"], link["segment_id"], link["tree_id"], link["node_id"], link["time_s"],
                        link["status"], link["relationship"], link["confidence"],
                        int(bool(link["inferred"])) if link["inferred"] is not None else None,
                        json.dumps(link["evidence"], ensure_ascii=False), link["source_path"]))
            conn.executemany("INSERT INTO source_files VALUES(?,?,?,?,?)", [
                (item["path"], item["size_bytes"], item["mtime_ns"], item["sha256"], item["parse_status"])
                for item in source_files.values()])
            conn.executemany("INSERT INTO failures(source_path,error) VALUES(?,?)", [(item["source_path"], item["error"]) for item in failures])

        counts = {table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                  for table in ("tutorials", "segments", "nodes", "segment_nodes", "source_files", "failures")}
        invalid_fens = conn.execute("SELECT COUNT(*) FROM nodes WHERE fen_valid=0").fetchone()[0]
        result = {"version": VERSION, "root": str(root), "database": str(db_path), "counts": counts,
            "source_changes": {"changed_or_new": changed, "removed_since_previous_build": removed, "unchanged": unchanged,
                               "stale_tutorial_ids_removed": sorted(old_tutorials - {b["tutorial"]["tutorial_id"] for b in bundles})},
            "quality": {"invalid_fen_nodes": invalid_fens,
                        "author_missing_tutorials": conn.execute("SELECT COUNT(*) FROM tutorials WHERE author IS NULL").fetchone()[0],
                        "tutorials_needing_review": conn.execute("SELECT COUNT(*) FROM tutorials WHERE quality_status='needs_review'").fetchone()[0],
                        "linked_subtitle_node_pairs": counts["segment_nodes"],
                        "tutorials_with_local_url": conn.execute("SELECT COUNT(*) FROM tutorials WHERE local_url IS NOT NULL").fetchone()[0],
                        "readable_media_metadata": sum(path.endswith("/media.json") and item["parse_status"] == "ok" for path, item in source_files.items()),
                        "readable_transcripts": sum(path.endswith("/transcript.json") and item["parse_status"] == "ok" for path, item in source_files.items()),
                        "generated_tutorial_pages": sum(path.endswith("/tutorial-data.json") and item["parse_status"] == "ok" for path, item in source_files.items()),
                        "alignment_rule": "Only explicit tutorial-data segment.positions are linked; no inferred subtitle-node matches are created."},
            "orphan_parse_graphs": sorted(sha for sha in parts["parse_by_sha"] if sha not in {((v.get("media") or {}).get("sha256")) for v in parts["intake"].values()}),
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 3)}
        return result
    finally:
        conn.close()


def _fts_query(text: str) -> str:
    phrase = text.strip().replace('"', '""')
    if not phrase:
        raise ValueError("search text must not be empty")
    return f'"{phrase}"'


def search_text(db_path: Path | str, query: str, tutorial_id: str | None = None,
                start_s: float | None = None, end_s: float | None = None, limit: int = 20) -> list[dict[str, Any]]:
    conn = _connect(Path(db_path))
    try:
        sql = """SELECT f.tutorial_id,f.segment_id,f.start_s,f.end_s,f.kind,f.source_path,f.text,
                         t.title,t.platform,t.video_id,t.source_url,t.author,t.author_status,t.local_url,t.quality_status,
                         t.warnings_json,t.pending_json
                  FROM search_fts f JOIN tutorials t ON t.tutorial_id=f.tutorial_id
                  WHERE search_fts MATCH ?"""
        params: list[Any] = [_fts_query(query)]
        if tutorial_id:
            sql += " AND f.tutorial_id=?"; params.append(tutorial_id)
        if start_s is not None:
            sql += " AND (f.end_s IS NULL OR CAST(f.end_s AS REAL)>=?)"; params.append(start_s)
        if end_s is not None:
            sql += " AND (f.start_s IS NULL OR CAST(f.start_s AS REAL)<=?)"; params.append(end_s)
        sql += " ORDER BY CASE f.kind WHEN 'subtitle' THEN 0 ELSE 1 END,f.tutorial_id,f.start_s LIMIT ?"
        params.append(limit)
        rows = []
        for row in conn.execute(sql, params):
            item = dict(row)
            if item["segment_id"]:
                linked = conn.execute("SELECT tree_id,node_id,time_s,status,relationship,confidence,inferred,evidence_json,source_path FROM segment_nodes WHERE tutorial_id=? AND segment_id=? ORDER BY time_s,tree_id,node_id",
                                      (item["tutorial_id"], item["segment_id"])).fetchall()
                item["positions"] = [{**dict(link), "evidence": json.loads(link["evidence_json"])} for link in linked]
            else:
                item["positions"] = []
            item["warnings"] = json.loads(item.pop("warnings_json"))
            item["pending"] = json.loads(item.pop("pending_json"))
            rows.append(item)
        return rows
    finally:
        conn.close()


def search_fen(db_path: Path | str, fen: str, tutorial_id: str | None = None, limit: int = 100) -> dict[str, Any]:
    if chess is None:
        raise RuntimeError("python-chess is required for FEN search")
    try:
        board = chess.Board(fen)
    except ValueError as exc:
        raise ValueError(f"invalid FEN: {exc}") from exc
    if not board.is_valid():
        raise ValueError("FEN is syntactically valid but position is not legal")
    canonical = board.fen()
    ep = chess.square_name(board.ep_square) if board.ep_square is not None and board.has_legal_en_passant() else "-"
    key = " ".join((board.board_fen(), "w" if board.turn else "b", board.castling_xfen(), ep))
    board_key = board.board_fen()
    conn = _connect(Path(db_path))
    try:
        clauses, params = [], []
        if tutorial_id:
            clauses.append("n.tutorial_id=?"); params.append(tutorial_id)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = conn.execute(f"""SELECT n.*,t.title,t.platform,t.video_id,t.source_url,t.author,t.local_url,t.quality_status,
                                   t.warnings_json,t.pending_json
                            FROM nodes n JOIN tutorials t ON t.tutorial_id=n.tutorial_id{where}""", params).fetchall()
        exact, same_position, board_only = [], [], []
        for row in rows:
            item = dict(row)
            if item["fen_valid"] != 1:
                continue
            if item["exact_fen"] == canonical:
                match_kind = "exact_fen"
                exact.append((match_kind, item))
            elif item["position_key"] == key:
                match_kind = "same_position_ignoring_move_counters"
                same_position.append((match_kind, item))
            elif item["board_key"] == board_key:
                match_kind = "same_piece_placement_different_turn_or_rights"
                board_only.append((match_kind, item))
        matches = exact + same_position + board_only
        matches = matches[:limit]
        for _kind, item in matches:
            item["warnings"] = json.loads(item.pop("warnings_json"))
            item["pending"] = json.loads(item.pop("pending_json"))
        return {"query_fen": canonical, "match_semantics": {
                    "exact_fen": "all six normalized FEN fields equal", "same_position_ignoring_move_counters": "same piece placement, turn, castling rights and legally effective en-passant state; clocks ignored",
                    "same_piece_placement_different_turn_or_rights": "board arrangement only; not an identical position and not a similarity search"},
                "counts": {"exact_fen": len(exact), "same_position_ignoring_move_counters": len(same_position),
                           "same_piece_placement_different_turn_or_rights": len(board_only)},
                "matches": [{"match_kind": kind, **item} for kind, item in matches]}
    finally:
        conn.close()


def list_tutorials(db_path: Path | str, tutorial_id: str | None = None) -> list[dict[str, Any]]:
    conn = _connect(Path(db_path))
    try:
        if tutorial_id:
            rows = conn.execute("SELECT * FROM tutorials WHERE tutorial_id=?", (tutorial_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM tutorials ORDER BY tutorial_id").fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["warnings"] = json.loads(item.pop("warnings_json"))
            item["pending"] = json.loads(item.pop("pending_json"))
            item["metadata"] = json.loads(item.pop("metadata_json"))
            result.append(item)
        return result
    finally:
        conn.close()


def render_coverage(result: dict[str, Any]) -> str:
    counts = result["counts"]
    quality = result["quality"]
    changes = result["source_changes"]
    return "\n".join([
        "# Tutorial Index Coverage", "", f"Root: `{result['root']}`  ", f"Database: `{result['database']}`  ",
        f"Build time (elapsed): {result['elapsed_ms']} ms", "", "## Actual Index Counts", "",
        "| Item | Count |", "|---|---:|", *[f"| {key} | {value} |" for key, value in counts.items()],
        f"| Invalid FEN nodes | {quality['invalid_fen_nodes']} |", f"| Tutorials missing author metadata | {quality['author_missing_tutorials']} |",
        f"| Tutorials marked needs_review | {quality['tutorials_needing_review']} |", "",
        f"Readable media metadata: {quality['readable_media_metadata']}; readable transcripts: {quality['readable_transcripts']}; generated page datasets: {quality['generated_tutorial_pages']}; records with local URL: {quality['tutorials_with_local_url']}", "",
        "Source changes this build: " + f"{len(changes['changed_or_new'])} new/changed, {len(changes['unchanged'])} unchanged, {len(changes['removed_since_previous_build'])} removed.",
        "", "## Coverage and Limits", "", "The scanner reads intake JSON, generated tutorial page JSON, parser graph JSON, and parser manifests. It never opens the referenced video files or launches subtitle/board recognition.",
        "", "Subtitle-node links are copied only from generated tutorial-data segment `positions`; no subtitle text is heuristically aligned by this prototype.",
        "", "Author is null unless a source JSON explicitly supplies it. Recognition status, warnings, pending items, board_verified and timestamps are source facts; absent values remain null/unknown.",
        "", "A local URL means source artifacts are present or satisfy the existing page builder's prerequisites; no HTTP/browser request was made. External source URL reachability is not checked.",
        "", "FEN exact matching compares normalized six-field FEN. Same-position matching ignores halfmove/fullmove counters but keeps side, castling and legal en-passant. Same board placement with different state is returned separately and is not similarity search.",
        "", "Malformed or missing input files are listed in SQLite `failures` and do not stop the rest of the scan. A rebuild replaces the index transactionally, so updates and deleted sources cannot leave stale rows; repeated builds remain idempotent.",
        "", "## Failed Inputs", "", *(f"- `{row['source_path']}`: {row['error']}" for row in result.get("failures", [])),
        "" if result.get("failures") else "- None recorded.", "",
    ])


def _write_coverage(result: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(result["database"])
    try:
        result["failures"] = [dict(source_path=row[0], error=row[1]) for row in conn.execute("SELECT source_path,error FROM failures ORDER BY source_path")]
    finally:
        conn.close()
    path.write_text(render_coverage(result), encoding="utf-8")


def _ensure_isolated(path: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(SCRIPT_DIR):
        raise ValueError(f"outputs must remain inside {SCRIPT_DIR}")
    return resolved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    build = subparsers.add_parser("build", help="scan local tutorial artifacts and rebuild the isolated SQLite index")
    build.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    build.add_argument("--db", type=Path, default=DEFAULT_DB)
    build.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    search = subparsers.add_parser("search", help="full-text search in titles and subtitles")
    search.add_argument("query")
    search.add_argument("--db", type=Path, default=DEFAULT_DB)
    search.add_argument("--tutorial-id")
    search.add_argument("--from", dest="start_s", type=float)
    search.add_argument("--to", dest="end_s", type=float)
    search.add_argument("--limit", type=int, default=20)
    fen = subparsers.add_parser("fen", help="exact/position-key FEN lookup, not similarity search")
    fen.add_argument("fen")
    fen.add_argument("--db", type=Path, default=DEFAULT_DB)
    fen.add_argument("--tutorial-id")
    fen.add_argument("--limit", type=int, default=100)
    listing = subparsers.add_parser("list", help="list indexed tutorial records")
    listing.add_argument("--db", type=Path, default=DEFAULT_DB)
    listing.add_argument("--tutorial-id")
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            db_path, report_path = _ensure_isolated(args.db), _ensure_isolated(args.report)
            result = build_index(args.root, db_path)
            _write_coverage(result, report_path)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif args.command == "search":
            print(json.dumps(search_text(_ensure_isolated(args.db), args.query, args.tutorial_id, args.start_s, args.end_s, args.limit), ensure_ascii=False, indent=2))
        elif args.command == "fen":
            print(json.dumps(search_fen(_ensure_isolated(args.db), args.fen, args.tutorial_id, args.limit), ensure_ascii=False, indent=2))
        else:
            print(json.dumps(list_tutorials(_ensure_isolated(args.db), args.tutorial_id), ensure_ascii=False, indent=2))
        return 0
    except (OSError, sqlite3.Error, ValueError, RuntimeError) as exc:
        print(f"tutorial index error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

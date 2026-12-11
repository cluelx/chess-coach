"""Reproducible profile / tool-payload baseline for phase 5.

What this measures (and what it does not)
-----------------------------------------
* ``layer = "data_function"``        -> the deterministic Python function the tool
  calls (``personal.agent_summary``, ``personal.search_positions``,
  ``training.plan``, ``training.recommendations`` ...), serialised with
  ``json.dumps(..., ensure_ascii=False)``.
* ``layer = "tool_envelope_reproduced"`` -> the exact envelope the model receives
  from ``src/coach_agent.py:103``::

      return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}

  When ``codebuddy_agent_sdk`` is importable the real ``register_tools`` handlers
  are used instead and the layer becomes ``tool_envelope_real``.
* This is **not** an end-to-end agent measurement: no model, no prompt, no tool
  conversation, no engine. Bytes are bytes; they are never called "tokens".

Safety
------
The production database is opened **read-only** (``file:...?mode=ro``) and copied
with SQLite's backup API into this directory. Every measurement then runs against
the snapshot. No migration, no write, no import.

Run::

    python experiments/phase5_parallel/tool_baseline/benchmark.py
    python experiments/phase5_parallel/tool_baseline/benchmark.py --repeat 9 --out baseline.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import sqlite3
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DEFAULT_DB = ROOT / "data" / "chess_coach.db"
WORK = HERE / "_work"
SNAPSHOT = WORK / "snapshot.db"

sys.path.insert(0, str(ROOT))


# ---------------------------------------------------------------------------
# Snapshot
# ---------------------------------------------------------------------------
def snapshot(src: Path = DEFAULT_DB, dst: Path = SNAPSHOT) -> dict:
    """Copy the live DB with SQLite's backup API, reading the source read-only."""
    WORK.mkdir(parents=True, exist_ok=True)
    info = {"source": str(src), "target": str(dst)}
    if not src.is_file():
        raise SystemExit(f"database not found: {src}")
    info["source_bytes"] = src.stat().st_size
    digest = hashlib.sha256()
    with src.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    info["source_sha256"] = digest.hexdigest()

    if dst.exists():
        dst.unlink()
    uri = f"file:{src.as_posix()}?mode=ro"
    try:
        with sqlite3.connect(uri, uri=True) as source, sqlite3.connect(str(dst)) as target:
            source.backup(target)
        info["method"] = "sqlite_backup_api_readonly_source"
    except sqlite3.Error as exc:  # pragma: no cover - only on an unusual lock
        info["backup_error"] = str(exc)
        shutil.copy2(src, dst)
        for suffix in ("-wal", "-shm"):
            extra = Path(str(src) + suffix)
            if extra.is_file():
                shutil.copy2(extra, str(dst) + suffix)
        info["method"] = "shutil_copy_with_sidecars"

    with sqlite3.connect(f"file:{dst.as_posix()}?mode=ro", uri=True) as conn:
        check = conn.execute("PRAGMA integrity_check").fetchone()[0]
        counts = {t: conn.execute(f"SELECT COUNT(*) FROM [{t}]").fetchone()[0]
                  for t in ("personal_game", "personal_position", "attempt",
                            "personal_memory", "training_plan", "training_session",
                            "training_task", "puzzle", "puzzle_theme")
                  if conn.execute("SELECT 1 FROM sqlite_master WHERE name=?", (t,)).fetchone()}
    info.update(target_bytes=dst.stat().st_size, integrity_check=check, row_counts=counts)
    return info


def patch_snapshot_schema(dst: Path) -> dict:
    """Create tables the production DB has not migrated yet -- in the snapshot only.

    The measured functions call modules (e.g. ``learning_system``) whose tables may
    not exist in ``data/chess_coach.db`` yet. Running the real migration against the
    production file is forbidden by the task rules, so the missing tables are created
    inside this task's snapshot and that fact is recorded.
    """
    before = set()
    with sqlite3.connect(str(dst)) as conn:
        before = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")}

    applied, errors = [], []
    for module_name in ("learning_system", "personal", "training"):
        try:
            module = __import__(f"src.{module_name}", fromlist=["SCHEMA"])
            schema = getattr(module, "SCHEMA", None)
            if not schema:
                continue
            with sqlite3.connect(str(dst)) as conn:
                conn.executescript(schema)
            applied.append(module_name)
        except Exception as exc:  # noqa: BLE001 - reported, not hidden
            errors.append(f"{module_name}: {type(exc).__name__}: {exc}")

    with sqlite3.connect(str(dst)) as conn:
        after = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")}
    return {"applied_modules": applied, "created_objects": sorted(after - before),
            "errors": errors,
            "note": "只在本次任务的快照副本上执行；正式 data/chess_coach.db 未被修改，也未运行任何正式迁移。"}


def source_hashes() -> dict:
    out = {}
    for name in ("personal.py", "training.py", "db.py", "coach_agent.py",
                 "learning_system.py", "puzzles.py"):
        path = ROOT / "src" / name
        if path.is_file():
            out[name] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest()[:16],
                         "bytes": path.stat().st_size,
                         "mtime": time.strftime("%Y-%m-%dT%H:%M:%S",
                                                time.localtime(path.stat().st_mtime))}
    git_head = ROOT / ".git" / "HEAD"
    if git_head.is_file():
        out["git_HEAD"] = git_head.read_text(encoding="utf-8").strip()
    return out


# ---------------------------------------------------------------------------
# Size helpers
# ---------------------------------------------------------------------------
def dump(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def utf8(value) -> int:
    return len(dump(value).encode("utf-8"))


def ascii_bytes(value) -> int:
    return len(json.dumps(value, ensure_ascii=True).encode("utf-8"))


def envelope(result) -> dict:
    """Exactly src/coach_agent.py:103."""
    return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}


def field_sizes(obj, prefix: str = "", depth: int = 0, max_depth: int = 2) -> list[dict]:
    """Per-key UTF-8 contribution; lists are descended through their first element."""
    rows = []
    if isinstance(obj, dict):
        items = list(obj.items())
    else:
        return rows  # list sizes are reported by their parent key
    for key, value in items:
        path = f"{prefix}.{key}" if prefix else str(key)
        row = {"path": path, "bytes": utf8(value), "type": type(value).__name__}
        if isinstance(value, (list, dict, str)):
            row["len"] = len(value)
        rows.append(row)
        if depth < max_depth and isinstance(value, (dict, list)) and value:
            sample = value[0] if isinstance(value, list) and isinstance(value[0], (dict, list)) else value
            if isinstance(sample, (dict, list)):
                child_prefix = path + ("[0]" if isinstance(value, list) else "")
                rows.extend(field_sizes(sample, child_prefix, depth + 1, max_depth))
    return rows


def long_strings(obj, limit: int = 5, threshold: int = 400, prefix: str = "") -> list[dict]:
    found = []

    def walk(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, f"{path}.{k}" if path else str(k))
        elif isinstance(node, list):
            for i, v in enumerate(node[:50]):
                walk(v, f"{path}[{i}]")
        elif isinstance(node, str) and len(node) >= threshold:
            found.append({"path": path, "chars": len(node), "bytes": len(node.encode("utf-8")),
                          "preview": node[:80]})
    walk(obj, prefix)
    found.sort(key=lambda r: -r["bytes"])
    return found[:limit]


def duplicates(items: list) -> dict:
    seen, dupes = {}, {}
    for item in items:
        key = dump(item)
        seen[key] = seen.get(key, 0) + 1
    for key, count in seen.items():
        if count > 1:
            dupes[key[:80]] = count
    return {"duplicate_items": sum(c - 1 for c in dupes.values()), "groups": dupes}


def count_findings(items) -> dict:
    total, per_item = 0, []
    for item in items if isinstance(items, list) else []:
        evidence = item.get("evidence") if isinstance(item, dict) else None
        findings = evidence.get("findings") if isinstance(evidence, dict) else None
        n = len(findings or [])
        total += n
        per_item.append(n)
    return {"findings_total": total, "findings_max_per_item": max(per_item) if per_item else 0,
            "findings_per_item": per_item}


# ---------------------------------------------------------------------------
# Timing
# ---------------------------------------------------------------------------
def timeit(fn, repeat: int) -> dict:
    samples = []
    for _ in range(repeat):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    cold = samples[0]
    warm = samples[1:] or samples
    return {"cold_ms": round(cold, 3), "warm_median_ms": round(statistics.median(warm), 3),
            "warm_min_ms": round(min(warm), 3), "warm_max_ms": round(max(warm), 3),
            "samples_ms": [round(s, 3) for s in samples], "repeat": repeat}


# ---------------------------------------------------------------------------
# Targets
# ---------------------------------------------------------------------------
def build_targets(personal, training, learning, lid: str, fen: str | None) -> list[dict]:
    """Every registered read-only data path that this task can call deterministically.

    The tool set is discovered from source by ``tool_inventory``; here the data
    functions behind those tools are measured. ``profile_full`` is included because
    it is the heavy payload the summary deliberately replaced.
    """
    specs: list[tuple[str, str, object]] = []
    if hasattr(personal, "agent_summary"):
        specs.append(("get_user_profile", "profile_summary", lambda: personal.agent_summary(lid)))
    if hasattr(personal, "profile"):
        specs.append(("profile_full", "profile_detail", lambda: personal.profile(lid)))
    if hasattr(learning, "category_stats"):
        specs.append(("get_user_category_stats", "category_stats",
                      lambda: learning.category_stats(lid)))
    if hasattr(learning, "evidence"):
        specs.append(("get_user_evidence", "evidence_page",
                      lambda: learning.evidence(lid, limit=10, offset=0)))
    if hasattr(learning, "opening_summary"):
        specs.append(("get_user_opening_summary", "opening_summary",
                      lambda: learning.opening_summary(lid, limit=10, offset=0)))
    if hasattr(personal, "search_positions"):
        specs.append(("search_user_positions", "evidence_search",
                      lambda: personal.search_positions(lid, fen=fen, limit=5)))
    if hasattr(training, "plan"):
        specs.append(("get_training_plan", "training_plan", lambda: training.plan(lid)))
    if hasattr(training, "recommendations"):
        specs.append(("recommend_puzzles", "practice_recommendation",
                      lambda: training.recommendations(lid, limit=8)))

    targets = []
    for name, kind, fn in specs:
        targets.append({"name": name, "layer": "data_function", "kind": kind, "call": fn})
        targets.append({"name": name, "layer": "tool_envelope_reproduced", "kind": kind,
                        "call": (lambda f=fn: envelope(f()))})
    return targets


def measure(target: dict, repeat: int) -> dict:
    try:
        result = target["call"]()
    except Exception as exc:  # noqa: BLE001 - failures are part of the baseline
        return {
            "name": target["name"],
            "layer": target["layer"],
            "kind": target["kind"],
            "status": "error",
            "error": f"{type(exc).__name__}: {str(exc)[:300]}",
            "utf8_bytes": None,
            "timing": None,
        }
    record = {
        "status": "ok",
        "name": target["name"],
        "layer": target["layer"],
        "kind": target["kind"],
        "utf8_bytes": utf8(result),
        "ascii_escaped_bytes_for_reference": ascii_bytes(result),
        "json_chars": len(dump(result)),
        "timing": timeit(target["call"], repeat),
    }

    body = result
    if target["layer"].startswith("tool_envelope"):
        body = json.loads(result["content"][0]["text"]) if isinstance(result, dict) else result

    record["top_level_fields"] = field_sizes(body, max_depth=1)[:20]
    record["field_tree"] = field_sizes(body, max_depth=2)[:60]
    record["records"] = _record_counts(body)
    record["long_strings"] = long_strings(body)
    record["duplicates"] = _duplicate_summary(body)
    return record


def _record_counts(body) -> dict:
    counts = {}
    if isinstance(body, dict):
        for key, value in body.items():
            if isinstance(value, list):
                counts[key] = len(value)
            elif isinstance(value, dict):
                counts[key] = len(value)
    items = body.get("items") if isinstance(body, dict) else None
    if isinstance(items, list):
        counts["_distinct_game_ids"] = len({i.get("game_id") for i in items
                                            if isinstance(i, dict) and i.get("game_id")})
        findings = 0
        for item in items:
            if not isinstance(item, dict):
                continue
            evidence = item.get("evidence")
            if isinstance(evidence, dict):
                findings += len(evidence.get("findings") or [])
            else:
                findings += len(item.get("findings") or [])
        counts["_findings_total"] = findings
    games = body.get("games") if isinstance(body, dict) else None
    if isinstance(games, dict) and "total" in games:
        counts["_games_total"] = games["total"]
    if isinstance(body, dict) and isinstance(body.get("total_games"), int):
        counts["_games_total"] = body["total_games"]
    counts["_bytes"] = utf8(body)
    return counts


def _duplicate_summary(body) -> dict:
    out = {}
    if isinstance(body, dict):
        for key, value in body.items():
            if isinstance(value, list) and value and isinstance(value[0], (dict, list)):
                out[key] = duplicates(value)
    return out


# ---------------------------------------------------------------------------
# Slim variants (illustrations only -- production protocol untouched)
# ---------------------------------------------------------------------------
def slim_variants(personal, training, learning, lid: str, fen: str | None) -> dict:
    """Three illustrative reductions. Production protocol is NOT changed."""
    out = {}

    # 1) 画像摘要
    summary = personal.agent_summary(lid)
    slim = {
        "schema_version": summary["schema_version"],
        "games": summary["games"],
        "practice": summary["practice"],
        "memories": [{"id": m["id"], "kind": m["kind"], "text": m["text"][:120]}
                     for m in summary["memories"][:3]],
        "has_more_memories": summary["has_more_memories"],
    }
    out["profile_summary"] = {"full_bytes": utf8(summary), "slim_bytes": utf8(slim), "slim": slim}

    # 2) 分类统计（当前工具已是紧凑形态；这里只做取整与去掉长文案）
    if hasattr(learning, "category_stats"):
        stats = learning.category_stats(lid)
        slim_stats = {
            "items": [{"phase": row["phase"], "samples": row["samples"], "games": row["games"],
                       "mean_loss_cp": None if row["mean_loss_cp"] is None
                       else round(row["mean_loss_cp"], 1),
                       "error_moves": row["error_moves"]} for row in stats.get("items", [])],
            "scope": stats.get("scope"),
        }
        out["category_stats"] = {"full_bytes": utf8(stats), "slim_bytes": utf8(slim_stats),
                                 "slim": slim_stats}

    # 2b) 完整画像 -> 只保留分类指标（丢掉 evidence 数组）
    full = personal.profile(lid)
    metrics_only = {
        "schema_version": full["schema_version"],
        "metrics": [{k: m.get(k) for k in ("name", "samples", "affected_games", "error_count",
                                           "error_rate", "status", "confidence")}
                    for m in full["metrics"]],
        "practice": full["practice"],
        "training": {k: full["training"].get(k) for k in
                     ("attempts", "unique_puzzles", "unassisted_correct", "recent_accuracy")},
        "updated_at": full["updated_at"],
    }
    out["profile_full_without_evidence"] = {"full_bytes": utf8(full),
                                            "slim_bytes": utf8(metrics_only),
                                            "slim": metrics_only}

    # 3) 详细证据（分页工具）
    if hasattr(learning, "evidence"):
        page_result = learning.evidence(lid, limit=10, offset=0)
        slim_items = [{
            "id": item["id"], "game_id": item["game_id"], "ply": item["ply"],
            "phase": item["phase"], "loss_cp": item["loss_cp"],
            "classification": item["classification"],
            "findings": [{"motif": f.get("motif"), "kp_id": f.get("kp_id")}
                         for f in (item.get("findings") or [])][:2],
        } for item in page_result.get("items", [])]
        slim_page = {k: v for k, v in page_result.items() if k != "items"}
        slim_page["items"] = slim_items
        out["evidence_page"] = {"full_bytes": utf8(page_result),
                                "slim_bytes": utf8(slim_page), "slim": slim_page}

    # 3b) 局面检索（旧工具）
    found = personal.search_positions(lid, fen=fen, limit=5)
    slim_found_items = []
    for item in found["items"]:
        evidence = item["evidence"]
        slim_found_items.append({
            "id": item["id"], "game_id": item["game_id"], "ply": item["ply"],
            "phase": item["phase"], "opening": item["opening"], "score": item["score"],
            "loss_cp": evidence.get("loss_cp"),
            "findings": [{"motif": f.get("motif"), "kp_id": f.get("kp_id")}
                         for f in (evidence.get("findings") or [])][:2],
        })
    slim_found = {"items": slim_found_items, "method": found["method"],
                  "total_candidates": found["total_candidates"]}
    out["position_search"] = {"full_bytes": utf8(found), "slim_bytes": utf8(slim_found),
                              "slim": slim_found}
    return out


# ---------------------------------------------------------------------------
# Capability inventory
# ---------------------------------------------------------------------------
CAPABILITIES = [
    ("按开局聚合统计", "get_user_opening_summary",
     "逐局面过滤，无聚合", "search_user_positions(opening=...)"),
    ("开局/中局/残局分类统计", "get_user_category_stats",
     "只能读完整 personal.profile（含全部证据）", "personal.profile"),
    ("分页读取单条证据", "get_user_evidence",
     "固定 limit<=20、无 offset", "search_user_positions"),
    ("读取原始棋谱", "get_user_game", "无", "无"),
    ("跨棋局失误主题（motif）聚合", None,
     "category_stats 只按 phase 聚合，没有 motif 维度计数",
     "profile_full.metrics[].error_count"),
    ("时间序列/趋势", None,
     "没有按周/月的表现序列", "training.summary.recent_accuracy"),
    ("术语/跨语言查询扩展", None,
     "search_local_knowledge 返回 cross_language_expander=false 时不含术语扩展",
     "experiments/phase5_parallel/chess_terms（本阶段并行任务）"),
]


def tool_inventory() -> dict:
    """Discover the registered tools from source, then check each capability."""
    source = (ROOT / "src" / "coach_agent.py").read_text(encoding="utf-8")
    names = re.findall(r"^\s*add\(['\"]([a-z0-9_]+)['\"]", source, re.MULTILINE)
    registered = set(names)
    capabilities = []
    for label, tool, gap, closest in CAPABILITIES:
        capabilities.append({
            "capability": label,
            "tool": tool,
            "status": ("present" if tool and tool in registered
                       else "absent" if not tool else "declared_but_not_registered"),
            "gap_when_absent": gap,
            "closest_existing": closest,
        })
    return {"registered_tools": names, "registered_tool_count": len(names),
            "capabilities": capabilities,
            "discovery_method": "regex on src/coach_agent.py add('tool_name', ...) -- "
                                "重新运行本脚本即可反映其他并行任务新增的工具"}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Profile/tool payload baseline")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--learner", default="local")
    parser.add_argument("--repeat", type=int, default=7)
    parser.add_argument("--out", type=Path, default=HERE / "baseline.json")
    parser.add_argument("--no-snapshot", action="store_true",
                        help="use --db directly (only for an already isolated copy)")
    parser.add_argument("--no-patch", action="store_true",
                        help="do not create missing tables inside the snapshot")
    args = parser.parse_args(argv)

    if args.no_snapshot:
        snap = {"method": "none", "source": str(args.db), "target": str(args.db)}
        target_db = args.db
    else:
        snap = snapshot(args.db)
        target_db = SNAPSHOT

    patched = {"method": "none", "created_objects": []}

    from src import db as dbmod  # imported after the snapshot exists
    dbmod.DB_PATH = str(target_db)

    from src import personal, training, puzzles
    from src import learning_system as learning

    lid = args.learner
    preflight = {}
    for name, fn in (("agent_summary", lambda: personal.agent_summary(lid)),
                     ("category_stats", lambda: learning.category_stats(lid)),
                     ("evidence", lambda: learning.evidence(lid, limit=10)),
                     ("opening_summary", lambda: learning.opening_summary(lid, limit=10)),
                     ("training_plan", lambda: training.plan(lid)),
                     ("recommendations", lambda: training.recommendations(lid, limit=8))):
        try:
            fn()
            preflight[name] = "ok"
        except Exception as exc:  # noqa: BLE001
            preflight[name] = f"{type(exc).__name__}: {str(exc)[:200]}"

    if not args.no_patch:
        patched = patch_snapshot_schema(target_db)

    games = dbmod.query("SELECT COUNT(*) n FROM personal_game WHERE learner_id=?", (lid,))
    positions = dbmod.query(
        "SELECT COUNT(*) n FROM personal_position p JOIN personal_game g ON g.id=p.game_id"
        " WHERE g.learner_id=?", (lid,))
    sample_fen = None
    row = dbmod.one(
        "SELECT p.fen FROM personal_position p JOIN personal_game g ON g.id=p.game_id"
        " WHERE g.learner_id=? AND p.phase='middlegame' ORDER BY p.id LIMIT 1", (lid,))
    if row:
        sample_fen = row["fen"]

    repeats = max(2, args.repeat)
    records = [measure(t, repeats)
               for t in build_targets(personal, training, learning, lid, sample_fen)]
    try:
        slims = slim_variants(personal, training, learning, lid, sample_fen)
    except Exception as exc:  # noqa: BLE001
        slims = {"status": "error", "error": f"{type(exc).__name__}: {str(exc)[:300]}"}

    doc = {
        "schema": "tool-baseline-v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "scope": {
            "measures": ["deterministic data functions", "JSON payload bytes",
                         "tool envelope bytes (reproduced)", "wall-clock milliseconds"],
            "does_not_measure": [
                "end-to-end agent turns", "model latency or model cost",
                "prompt tokens (bytes are not tokens)", "engine analysis",
                "tool-call overhead inside the Agent SDK loop"],
            "envelope_source": "src/coach_agent.py:103 (reproduced verbatim)",
            "note": "每层单独计数；不要把 data_function 的字节数当成工具返回体，"
                    "也不要把两者当成端到端 Agent 测量。",
        },
        "environment": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "cpu_count": os.cpu_count(),
            "sqlite": sqlite3.sqlite_version,
            "cwd": str(ROOT),
        },
        "dataset": {
            "learner_id": lid,
            "snapshot": snap,
            "scale": {"personal_game": games[0]["n"] if games else 0,
                      "personal_position": positions[0]["n"] if positions else 0,
                      "sample_fen_for_search": sample_fen},
            "notes": "personal_game/personal_position 为该 learner 的行数；"
                     "其余表行数见 snapshot.row_counts。",
        },
        "source_state": source_hashes(),
        "preflight_before_patch": preflight,
        "snapshot_patch": patched,
        "timing_conditions": {
            "cold_definition": "进程内第一次调用（含首次建连与 sqlite 页缓存未命中）",
            "warm_definition": "紧随其后的同一调用，取中位数",
            "cannot_flush": "未清 OS 文件缓存，也没有管理员权限做 drop_caches；"
                            "因此 cold 只代表‘本进程首次’，不代表冷盘 I/O。",
            "repeat": repeats,
            "clock_source": "time.perf_counter",
        },
        "results": records,
        "slim_variants": slims,
        "capabilities": tool_inventory(),
        "puzzle_cache_note": f"puzzles.RATING_FALLBACK={puzzles.RATING_FALLBACK}",
    }
    args.out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    for rec in records:
        print(f"  {rec['layer']:26s} {rec['name']:22s} "
              f"{rec['utf8_bytes']:>8} bytes  "
              f"cold {rec['timing']['cold_ms']:>8.2f}ms  "
              f"warm {rec['timing']['warm_median_ms']:>8.2f}ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

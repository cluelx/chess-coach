"""Turn an alignment document into the tutorial page dataset and serve-ready files.

Promoted from design-experiments/tutorial-prototype/build.py. The pipeline is fully
deterministic: alignment (src.tutorial_align) -> page data -> HTML template injection.
Nothing here asks a model to write markup, so a generated page is reproducible from the
same intake artifact + parser graph.

Outputs live outside the repo's web root, one folder per intake artifact:
  data/tutorial-pages/<intake_id>/alignment.json
  data/tutorial-pages/<intake_id>/tutorial-data.json
  data/tutorial-pages/<intake_id>/meta.json
"""
import hashlib
import json
import re
import time
from collections import defaultdict
from pathlib import Path

from . import paths
from .tutorial_align import (INTAKE_DIR, PARAMS, PARSE_DIR, ROOT, SCHEMA as ALIGNMENT_SCHEMA,
                             build_alignment)

PAGES = paths.data_root() / "tutorial-pages"
PAGE_SCHEMA = "tutorial-page-v1"
BUILD_VERSION = "tutorial-page-build-v1"
START_BOARD = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"
TEMPLATE = paths.resource_path("web", "tutorial", "index.html")
DATA_TOKEN = "__TUTORIAL_DATA__"


def node_label(node):
    """Roots that are not the initial position carry no recorded move into them."""
    if node["san"]:
        return node["san"]
    return "起始" if node["fen"].split(" ")[0] == START_BOARD else "树根·无着法"


def timestamp_url(source_url, time_s):
    if not source_url:
        return None
    sep = "&" if "?" in source_url else "?"
    return f"{source_url}{sep}t={int(time_s)}"


def build_trees(alignment):
    """VariationTree expects a Record keyed by node id with parentId/children/ply/san."""
    trees = defaultdict(lambda: {"nodes": {}, "root": None, "node_count": 0, "selected": False})
    for node_id, node in alignment["nodes"].items():
        tree = trees[str(node["tree"])]
        tree["node_count"] += 1
        tree["selected"] = bool(node.get("selected"))
        tree["nodes"][node_id] = {
            "san": node_label(node),
            "fen": node["fen"],
            "ply": node["ply"],
            "abs_ply": node.get("abs_ply"),
            "parentId": str(node["parent"]) if node["parent"] is not None else None,
            "children": [],
            "move_uci": node["move_uci"],
            "inferred": node["inferred"],
            "issues": node.get("issues", []),
            "selected": bool(node.get("selected")),
            "state_status": node["state_status"],
            "san_path": node["san_path"],
            "occurrence_times": [t for t in node["occurrence_times"] if t is not None],
        }
        if node["parent"] is None:
            tree["root"] = node_id
    for tree in trees.values():
        for node_id, node in tree["nodes"].items():
            if node["parentId"]:
                tree["nodes"][node["parentId"]]["children"].append(node_id)
        for node in tree["nodes"].values():
            node["children"].sort(key=lambda i: tree["nodes"][i]["ply"])
    return dict(trees)


def build_data(alignment):
    media = alignment["inputs"]["media"]
    source_url = media.get("source_url")
    trees = build_trees(alignment)

    positions_by_segment = defaultdict(list)
    for entry in alignment["entries"]:
        if entry["status"] == "unattached":
            continue                      # no owning segment: reported in stats, not rendered inline
        positions_by_segment[entry["segment_index"]].append({
            "node_id": str(entry["node_id"]),
            "occurrence_id": entry["occurrence_id"],
            "tree": str(entry["tree"]),
            "time_s": entry["time_s"],
            # Same label the tree and the board panel show, so chip and board never disagree.
            "san": trees[str(entry["tree"])]["nodes"][str(entry["node_id"])]["san"],
            "abs_ply": entry.get("abs_ply"),
            "selected": bool(entry.get("selected")),
            "issues": entry.get("issues", []),
            "relationship": entry["relationship"],
            "status": entry["status"],
            "confidence": entry.get("confidence"),
            "evidence_kinds": entry.get("evidence_kinds", []),
            "evidence": entry["evidence"],
            "inferred": entry["inferred"],
            "tree_switch": bool(entry.get("tree_switch")),
            "attach_gap_s": entry["attach_gap_s"],
            "video_url": timestamp_url(source_url, entry["time_s"]),
        })

    segments = []
    for row in alignment["segments"]:
        positions = sorted(positions_by_segment.get(row["index"], []),
                           key=lambda p: (p["time_s"], trees[p["tree"]]["nodes"][p["node_id"]]["ply"]))
        segments.append({"index": row["index"], "id": row["id"], "start_s": row["start_s"],
                         "end_s": row["end_s"], "text": row["text"], "positions": positions})

    flipped = {str(t) for t in alignment["stats"].get("flip_sanity", {})
               .get("suspected_flipped_trees", [])}
    for name, tree in trees.items():
        tree["suspected_flip"] = name in flipped
    # Selected trees first so the default view stays the curated one.
    tree_order = ([str(t) for t in alignment["selected_trees"] if str(t) in trees]
                  + sorted((n for n in trees if not trees[n]["selected"]), key=lambda x: int(x)))

    data = {
        "schema": PAGE_SCHEMA,
        "method": alignment["method"],
        "params": alignment["params"],
        "graph_revision": alignment["graph_revision"],
        "video": {**{k: media.get(k) for k in ("platform", "video_id", "title", "source_url",
                                               "duration_s", "board_verified", "sha256")},
                  "transcript": alignment["inputs"]["transcript"],
                  "transcript_segments": alignment["inputs"]["transcript"]["segments"]},
        "trees": trees,
        "tree_order": tree_order,
        "selected_trees": [str(t) for t in alignment["selected_trees"]],
        "excluded_trees": alignment["excluded_trees"],
        "segments": segments,
        "unattached_entries": [e for e in alignment["entries"] if e["status"] == "unattached"],
        "stats": alignment["stats"],
    }

    total_positions = sum(len(s["positions"]) for s in segments)
    assert total_positions == len(alignment["entries"]) - len(data["unattached_entries"])
    for seg in segments:
        for pos in seg["positions"]:
            node = trees[pos["tree"]]["nodes"][pos["node_id"]]
            assert node["fen"] and node["ply"] >= 0, pos
    return data


def cache_key(alignment):
    payload = {
        "page_schema": PAGE_SCHEMA,
        "build_version": BUILD_VERSION,
        "alignment_schema": ALIGNMENT_SCHEMA,
        "subtitles":alignment.get("segments",[]),
        "graph_revision": alignment["graph_revision"],
        "media_sha256": alignment["inputs"]["media"].get("sha256"),
        "params": PARAMS,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def parse_manifest(media_sha256):
    path = PARSE_DIR / media_sha256 / "manifest.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {"status": data.get("status"), "summary": data.get("summary") or {}}


def collect_warnings(alignment, manifest):
    media = alignment["inputs"]["media"]
    stats = alignment["stats"]
    warnings = []
    if not media.get("board_verified"):
        warnings.append("board_verified=false：二维棋盘属性未经严格核验")
    status = manifest.get("status")
    if status and status != "completed":
        warnings.append(f"识谱状态 {status}：存在待复核项，不代表识谱全部正确")
    flipped = stats.get("flip_sanity", {}).get("suspected_flipped_trees") or []
    if flipped:
        warnings.append(f"{len(flipped)} 棵树疑似画面方向读反（启发式标注，需人工确认）")
    if stats.get("unattached"):
        warnings.append(f"{stats['unattached']} 个画面时刻没有可归属的字幕段")
    if stats.get("flagged_distant_jump"):
        warnings.append(f"{stats['flagged_distant_jump']} 个画面时刻因同树远跳未被接受")
    if not stats.get("confidence_counts", {}).get("text+time"):
        warnings.append("没有任何局面带字幕文本证据，对齐仅由画面时间戳锚定")
    return warnings


def ensure_page(intake_id):
    """Build (or reuse) the tutorial page dataset for one intake artifact.

    Returns a compact result suitable for a tool response. Raises ValueError on bad
    input and FileNotFoundError when the parser graph for this media is missing.
    """
    started = time.monotonic()
    if not re.fullmatch(r"[a-f0-9]{24}", str(intake_id)):
        raise ValueError("无效媒体产物ID")
    media_path = INTAKE_DIR / str(intake_id) / "media.json"
    if not media_path.is_file():
        raise FileNotFoundError(f"未找到媒体产物：{intake_id}；请先调用 acquire_video_transcript")
    media = json.loads(media_path.read_text(encoding="utf-8"))
    completeness = (media.get("media_completeness") or {}).get("status")
    if completeness != "duration_verified":
        raise ValueError(f"媒体完整性未通过（{completeness or 'unknown'}），不能生成教程页")

    alignment = build_alignment(intake_id)
    key = cache_key(alignment)
    folder = PAGES / str(intake_id)
    data_path = folder / "tutorial-data.json"
    meta_path = folder / "meta.json"

    hit = False
    if meta_path.is_file() and data_path.is_file():
        try:
            hit = json.loads(meta_path.read_text(encoding="utf-8")).get("cache_key") == key
        except (OSError, ValueError):
            hit = False

    if hit:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        stats = meta["stats"]
        warnings = meta["warnings"]
    else:
        data = build_data(alignment)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "alignment.json").write_text(
            json.dumps(alignment, ensure_ascii=False, indent=1), encoding="utf-8")
        data_path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")),
                             encoding="utf-8")
        scope = alignment["stats"].get("scope", {})
        stats = {
            "positions_total": alignment["stats"]["occurrences_total"],
            "positions_selected": scope.get("occurrences_selected"),
            "positions_unattached": alignment["stats"]["unattached"],
            "trees_total": scope.get("trees_total"),
            "trees_selected": scope.get("trees_selected"),
            "trees_excluded": scope.get("trees_excluded"),
            "nodes_total": scope.get("nodes_total"),
            "nodes_with_issues": alignment["stats"]["nodes_with_issues"],
            "segments_total": alignment["stats"]["segments_total"],
            "segments_with_positions": alignment["stats"]["segments_narrating_a_position"],
            "issue_counts": alignment["stats"]["issue_counts"],
            "suspected_flipped_trees": len(
                alignment["stats"].get("flip_sanity", {}).get("suspected_flipped_trees") or []),
        }
        warnings = collect_warnings(alignment, parse_manifest(media["sha256"]))
        meta = {"cache_key": key, "page_schema": PAGE_SCHEMA, "build_version": BUILD_VERSION,
                "intake_id": str(intake_id), "media_sha256": media["sha256"],
                "video_id": media.get("video_id"), "title": media.get("title"),
                "graph_revision": alignment["graph_revision"], "params": PARAMS,
                "stats": stats, "warnings": warnings,
                "built_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "data_bytes": data_path.stat().st_size}
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    return {
        "artifact_id": str(intake_id),
        "url": f"/tutorial/{intake_id}",
        "video_id": media.get("video_id"),
        "title": media.get("title"),
        "stats": stats,
        "warnings": warnings,
        "artifacts": {
            "video_page": f"/tutorial/{intake_id}",
            "review_html": f"/api/sdk/video-parses/{media['sha256']}/review",
            "alignment": str(folder / "alignment.json"),
            "data": str(data_path),
        },
        "cache": {"hit": hit, "key": key[:16], "built_at": meta.get("built_at")},
        "duration_s": round(time.monotonic() - started, 3),
    }


def render_page(intake_id):
    """HTML for GET /tutorial/<id>: the shared template with this page's data inlined."""
    meta_path = PAGES / str(intake_id) / "meta.json"
    data_path = PAGES / str(intake_id) / "tutorial-data.json"
    if not meta_path.is_file() or not data_path.is_file():
        return None
    template = TEMPLATE.read_text(encoding="utf-8")
    if DATA_TOKEN not in template:
        raise RuntimeError("教程页模板缺少数据占位符")
    payload = data_path.read_text(encoding="utf-8").replace("</", "<\\/")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    from .tutorial_routes import media_path
    available = media_path(str(intake_id)) is not None
    metadata = json.dumps({"intake_id": str(intake_id), "local_media": available,
                           **{k: meta.get(k) for k in ("built_at", "cache_key")}}, ensure_ascii=False)
    values = {DATA_TOKEN: payload, "__TUTORIAL_META__": metadata}
    html = re.sub(r"__TUTORIAL_(?:DATA|META)__",
                  lambda match: values[match[0]].replace("<", r"\u003c"), template)
    return html

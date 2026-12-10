"""Prototype: turn alignment.json into tutorial-data.js for the standalone page.

No chapters (user decision): the narration stream stays whole and every aligned
position hangs off the subtitle segment that owns its frame time.

Usage: python build.py [--alignment alignment.json] [--out tutorial-data.js]
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
START_BOARD = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"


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


def build(alignment, out_name="tutorial-data.js"):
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
        "schema": "tutorial-prototype-v2",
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

    out = HERE / out_name
    out.write_text("/* Generated by build.py from alignment.json - do not edit by hand. */\n"
                   "window.TUTORIAL_DATA = "
                   + json.dumps(data, ensure_ascii=False, separators=(",", ":"))
                   + ";\n", encoding="utf-8")
    scope = alignment["stats"].get("scope", {})
    print(json.dumps({"trees": len(trees),
                      "trees_selected": len([t for t in trees.values() if t["selected"]]),
                      "tree_sizes": {k: v["node_count"] for k, v in trees.items()},
                      "segments": len(segments),
                      "segments_with_positions": sum(bool(s["positions"]) for s in segments),
                      "positions": total_positions,
                      "positions_selected": scope.get("occurrences_selected"),
                      "positions_excluded": scope.get("occurrences_excluded"),
                      "issue_counts": alignment["stats"].get("issue_counts"),
                      "unattached": len(data["unattached_entries"]),
                      "output": str(out), "bytes": out.stat().st_size}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Build tutorial-data.js from an alignment JSON.")
    cli.add_argument("--alignment", default="alignment.json")
    cli.add_argument("--out", default="tutorial-data.js")
    opts = cli.parse_args()
    build(json.loads((HERE / opts.alignment).read_text(encoding="utf-8")), opts.out)

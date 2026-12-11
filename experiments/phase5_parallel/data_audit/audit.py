"""Read-only audit of a collected chess knowledge ZIP; never extracts to disk."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Iterable, Iterator

try:
    import chess
    import chess.pgn
except ImportError:
    chess = None


VERSION = "knowledge-zip-audit-v1"
SAMPLE_ROWS = 100
ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ARCHIVE = ROOT / "chess_kb_collection.zip"
OUT_DIR = Path(__file__).resolve().parent
REPORT_NAME = "数据采集报告.md"


def normalize_member(name: str) -> str:
    return name.replace("\\", "/").lstrip("./")


def manifest_path(path: str) -> str:
    path = normalize_member(path)
    marker = "/raw/"
    return "raw/" + path.split(marker, 1)[1] if marker in path else path


def unsafe_path(name: str) -> bool:
    normalized = name.replace("\\", "/")
    return (normalized.startswith("/") or bool(re.match(r"^[A-Za-z]:", normalized))
            or ".." in PurePosixPath(normalized).parts)


def source_group(path: str) -> str:
    path = path.lower()
    for part, label in (("/openings/", "ECO"), ("/praxis/", "Praxis"), ("/wiki/", "Wiki"),
                        ("/qa/", "Stack Exchange"), ("/books/", "Books"),
                        ("/commentary/", "Annotated games"), ("/puzzles/", "Tactical puzzles"),
                        ("/themes/", "Puzzle themes")):
        if part in path:
            return label
    return "Other"


def detected_type(name: str, stream: BinaryIO | None = None) -> str:
    suffix = PurePosixPath(name).suffix.lower()
    head = b""
    if stream is not None:
        try:
            head = stream.read(8)
            stream.seek(0)
        except (OSError, AttributeError):
            pass
    if head.startswith(b"PK\x03\x04"):
        return "ZIP"
    if head.startswith(b"\x1f\x8b"):
        return "GZIP"
    if head.startswith(b"(\xb5/\xfd"):
        return "Zstandard"
    return {".json": "JSON", ".jsonl": "JSONL", ".tsv": "TSV", ".csv": "CSV",
            ".pgn": "PGN", ".fen": "FEN", ".xml": "XML", ".md": "Markdown",
            ".txt": "Text", ".rst": "Text", ".py": "Python", ".html": "HTML",
            ".htm": "HTML", ".pdf": "PDF", ".tex": "TeX", ".png": "Image",
            ".jpg": "Image", ".jpeg": "Image", ".gif": "Image", ".gz": "GZIP",
            ".zst": "Zstandard", ".log": "Log"}.get(suffix, "Unknown")


def position_key(board: Any) -> str:
    ep = chess.square_name(board.ep_square) if board.ep_square is not None and board.has_legal_en_passant() else "-"
    return " ".join((board.board_fen(), "w" if board.turn else "b", board.castling_xfen(), ep))


def validate_fen(fen: Any) -> tuple[bool | None, str | None, str | None]:
    if chess is None:
        return None, None, "python-chess unavailable"
    if not isinstance(fen, str) or not fen.strip():
        return False, None, "missing FEN"
    try:
        board = chess.Board(fen)
        if not board.is_valid():
            return False, None, "python-chess reports an invalid position"
        return True, position_key(board), None
    except (ValueError, TypeError) as exc:
        return False, None, str(exc)


def validate_pgn(text: str) -> tuple[bool | None, str | None, int, str | None]:
    if chess is None:
        return None, None, 0, "python-chess unavailable"
    try:
        game = chess.pgn.read_game(io.StringIO(text))
        if game is None:
            return False, None, 0, "no PGN game parsed"
        if game.errors:
            return False, None, 0, "; ".join(str(error) for error in game.errors[:3])
        comments = sum(bool(node.comment.strip()) for node in game.mainline())
        identity = " ".join(game.headers.get(key, "") for key in ("Event", "Site", "Date", "White", "Black", "Result"))
        moves = " ".join(move.uci() for move in game.mainline_moves())
        game_key = hashlib.sha256((identity + "\n" + moves).encode("utf-8")).hexdigest()
        return True, game_key, comments, None
    except Exception as exc:
        return False, None, 0, str(exc)


def iter_jsonl(archive: zipfile.ZipFile, name: str, full: bool) -> Iterator[tuple[int, Any]]:
    seen = 0
    with io.TextIOWrapper(archive.open(name), encoding="utf-8-sig", errors="replace") as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            seen += 1
            if not full and seen > SAMPLE_ROWS:
                break
            try:
                yield line_no, json.loads(line)
            except json.JSONDecodeError as exc:
                yield line_no, {"__audit_error__": f"{exc.msg} (column {exc.colno})"}


def dedup_by_id(rows: Iterable[dict[str, Any]], id_field: str) -> dict[str, Any]:
    ids = [str(row[id_field]) for row in rows if row.get(id_field) is not None]
    counts = Counter(ids)
    duplicates = [key for key, count in counts.items() if count > 1]
    return {"original_records": len(ids), "deduplicated_records": len(counts),
            "duplicate_id_rows": sum(count - 1 for count in counts.values()),
            "duplicate_ids": len(duplicates), "duplicate_id_examples": duplicates[:30]}


def _json_doc(archive: zipfile.ZipFile, name: str) -> tuple[Any | None, str | None]:
    try:
        return json.loads(archive.read(name).decode("utf-8-sig", errors="replace")), None
    except (json.JSONDecodeError, UnicodeError, OSError, zipfile.BadZipFile) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def _records(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict):
        items = data.get("items")
        return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else [data]
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    return []


def _new_metric(scope: str) -> dict[str, Any]:
    return {"scope": scope, "files": 0, "original_records": 0, "deduplicated_records": None,
            "independent_positions": None, "validation": {"valid": 0, "invalid": 0, "errors": []}}


def _append_error(errors: list[Any], value: Any, cap: int = 30) -> None:
    if len(errors) < cap:
        errors.append(value)


def _manifest(archive: zipfile.ZipFile, names: set[str], full: bool) -> tuple[list[dict[str, Any]], list[str]]:
    name = "raw/manifest.jsonl"
    if name not in names:
        return [], ["raw/manifest.jsonl is missing"]
    rows, errors = [], []
    for line_no, row in iter_jsonl(archive, name, full=True):
        if isinstance(row, dict) and "__audit_error__" not in row:
            rows.append(row)
        else:
            errors.append(f"{name}:{line_no}: {row.get('__audit_error__', 'record is not an object')}")
    return rows, errors


def _inventory(archive: zipfile.ZipFile, manifest: list[dict[str, Any]]) -> list[dict[str, Any]]:
    paths: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in manifest:
        if row.get("path"):
            paths[manifest_path(str(row["path"]))].append(row)
    inventory = []
    for info in archive.infolist():
        if info.is_dir():
            continue
        matches = paths.get(normalize_member(info.filename), [])
        provenance = [{key: row.get(key) for key in ("group", "url", "status", "license", "error", "time")} for row in matches]
        license_values = [str(row.get("license") or "").strip() for row in matches]
        license_state = "missing" if not license_values or not any(license_values) else (
            "needs_review" if any(value.casefold() in {"unverified", "unknown", "check lila translation license"} for value in license_values)
            else "source_declared")
        try:
            with archive.open(info) as stream:
                kind = detected_type(info.filename, stream)
        except (OSError, zipfile.BadZipFile):
            kind = detected_type(info.filename)
        inventory.append({"path": info.filename, "type": kind, "size_bytes": info.file_size,
            "compressed_size_bytes": info.compress_size, "source_group": source_group(info.filename),
            "manifest_status": [row.get("status") for row in matches], "provenance": provenance,
            "provenance_status": "present" if provenance else "missing", "license_status": license_state})
    return inventory


def audit_formats(archive: zipfile.ZipFile, inventory: list[dict[str, Any]], full: bool) -> dict[str, Any]:
    checks, errors = [], []
    for entry in inventory:
        name, kind = entry["path"], entry["type"]
        if kind not in {"JSON", "JSONL", "TSV", "XML", "GZIP"}:
            continue
        count, file_errors = 0, []
        try:
            if kind == "JSON":
                data, error = _json_doc(archive, name)
                count = 1 if error is None else 0
                if error:
                    file_errors.append(error)
            elif kind == "XML":
                import xml.etree.ElementTree as ET
                with archive.open(name) as stream:
                    ET.parse(stream)
                count = 1
            elif kind == "TSV":
                with io.TextIOWrapper(archive.open(name), encoding="utf-8-sig", errors="replace", newline="") as stream:
                    reader = csv.reader(stream, delimiter="\t")
                    width = None
                    for line_no, row in enumerate(reader, 1):
                        if not full and line_no > SAMPLE_ROWS + 1:
                            break
                        if not row or all(not cell for cell in row):
                            continue
                        if width is None:
                            width = len(row)
                        elif len(row) != width:
                            _append_error(file_errors, f"line {line_no}: expected {width} fields, got {len(row)}")
                        count += 1
            else:
                is_gzip_jsonl = name.lower().endswith(".jsonl.gz") or name.lower().endswith(".gz")
                if is_gzip_jsonl:
                    with archive.open(name) as raw, gzip.GzipFile(fileobj=raw) as gz, io.TextIOWrapper(gz, encoding="utf-8", errors="replace") as stream:
                        for line_no, line in enumerate(stream, 1):
                            if not line.strip():
                                continue
                            if not full and count >= SAMPLE_ROWS:
                                break
                            try:
                                json.loads(line)
                                count += 1
                            except json.JSONDecodeError as exc:
                                _append_error(file_errors, f"line {line_no}: {exc.msg}")
                else:
                    for line_no, row in iter_jsonl(archive, name, full):
                        count += 1
                        if "__audit_error__" in row:
                            _append_error(file_errors, f"line {line_no}: {row['__audit_error__']}")
        except Exception as exc:
            _append_error(file_errors, f"{type(exc).__name__}: {exc}")
        checks.append({"path": name, "type": kind, "scope": "full" if full or kind == "JSON" else "sampled",
            "records_or_documents_checked": count, "valid": not file_errors, "errors": file_errors[:10]})
        if file_errors:
            errors.append({"path": name, "errors": file_errors[:10]})
    return {"scope": "full" if full else f"JSON documents complete; JSONL/TSV first {SAMPLE_ROWS} rows per file",
            "files_checked": len(checks), "valid_files": sum(item["valid"] for item in checks),
            "invalid_files": sum(not item["valid"] for item in checks), "checks": checks, "errors": errors}


def audit_eco(archive: zipfile.ZipFile, names: list[str], full: bool) -> dict[str, Any]:
    metric = _new_metric("full" if full else f"first {SAMPLE_ROWS} records/file validated; total rows counted")
    records, positions, total_rows = [], set(), 0
    errors = []
    paths = sorted(name for name in names if re.search(r"/openings/[a-e]\.tsv$", name, re.I))
    for name in paths:
        metric["files"] += 1
        with io.TextIOWrapper(archive.open(name), encoding="utf-8-sig", errors="replace", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            for line_no, row in enumerate(reader, 2):
                total_rows += 1
                if not full and line_no > SAMPLE_ROWS + 1:
                    continue
                metric["original_records"] += 1
                item = (row.get("eco", "").strip(), row.get("name", "").strip(), row.get("pgn", "").strip())
                records.append(item)
                valid, key, _comments, error = validate_pgn(item[2])
                if valid:
                    metric["validation"]["valid"] += 1
                    game = chess.pgn.read_game(io.StringIO(item[2])) if chess else None
                    if game:
                        positions.add(position_key(game.end().board()))
                else:
                    metric["validation"]["invalid"] += 1
                    _append_error(errors, {"file": name, "line": line_no, "error": error})
    distinct = set(records)
    metric["observed_total_rows"] = total_rows
    metric["deduplicated_records"] = len(distinct) if full else None
    metric["sample_deduplicated_records"] = len(distinct)
    metric["duplicate_rows"] = len(records) - len(distinct)
    metric["independent_positions"] = {"count": len(positions) if full else None,
        "sample_count": len(positions), "basis": "unique final board position (placement, turn, castling, legal EP); clocks excluded"}
    metric["validation"]["errors"] = errors
    return metric


def _fen_key_validity(fen_key: Any) -> bool | None:
    if chess is None or not isinstance(fen_key, str):
        return None
    parts = fen_key.split()
    if len(parts) != 2 or parts[1] not in {"w", "b"}:
        return False
    try:
        chess.Board(f"{fen_key} - - 0 1")
        return True
    except ValueError:
        return False


def audit_praxis(archive: zipfile.ZipFile, names: list[str], full: bool) -> dict[str, Any]:
    base = "/praxis/praxis-chess-evidence-graphs/"
    jsonl_files = sorted(name for name in names if base in name and name.lower().endswith(".jsonl"))
    representations: dict[str, dict[str, Any]] = {}
    representation_ids: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    canonical = {"files": 0, "original_records": 0, "ids": [], "fen_positions": set(),
                "fen_valid": 0, "fen_invalid": 0, "errors": []}
    result_files = {"outputs": 0, "verified": 0}
    files = {}
    for name in jsonl_files:
        is_rep = re.search(r"/data/(R[0-3])/(train|validation)\.jsonl$", name, re.I)
        is_graph = "/data/graphs/" in name or "/data/test/" in name
        is_result = "/results/" in name
        level, split = (is_rep.group(1).upper(), is_rep.group(2).lower()) if is_rep else (None, None)
        if level:
            bucket = representations.setdefault(level, {"files": 0, "train": {"original_records": 0, "source_ids": set(), "fen_keys": set()},
                "validation": {"original_records": 0, "source_ids": set(), "fen_keys": set()}, "duplicate_id_rows": 0,
                "scope": "full" if full else f"first {SAMPLE_ROWS} rows/file"})
            bucket["files"] += 1
        file_rows, ids, errors = 0, [], []
        for line_no, row in iter_jsonl(archive, name, full):
            file_rows += 1
            if "__audit_error__" in row:
                _append_error(errors, {"line": line_no, "error": row["__audit_error__"]})
                continue
            if not isinstance(row, dict):
                _append_error(errors, {"line": line_no, "error": "JSONL row is not an object"})
                continue
            meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
            if level:
                bucket[split]["original_records"] += 1
                source_id = meta.get("source_id")
                if source_id:
                    bucket[split]["source_ids"].add(str(source_id))
                    ids.append(str(source_id))
                    representation_ids[split][level].add(str(source_id))
                fen_key = meta.get("fen_key")
                if fen_key:
                    bucket[split]["fen_keys"].add(str(fen_key))
            if is_graph:
                canonical["files"] += 0
                identifier = row.get("id")
                if identifier:
                    canonical["ids"].append(str(identifier))
                graph = row.get("graph") if isinstance(row.get("graph"), dict) else {}
                header = graph.get("header") if isinstance(graph.get("header"), dict) else {}
                fen = header.get("fen")
                if fen:
                    valid, key, error = validate_fen(fen)
                    if valid:
                        canonical["fen_valid"] += 1
                        canonical["fen_positions"].add(key)
                    else:
                        canonical["fen_invalid"] += 1
                        _append_error(canonical["errors"], {"file": name, "line": line_no, "error": f"invalid FEN: {error}"})
                elif row.get("fen_key"):
                    validity = _fen_key_validity(row["fen_key"])
                    canonical["fen_valid" if validity else "fen_invalid"] += 1
            if is_result:
                if "/outputs." in name:
                    result_files["outputs"] += 1
                elif "/verified." in name:
                    result_files["verified"] += 1
        if level:
            bucket["duplicate_id_rows"] += len(ids) - len(set(ids))
        files[name] = {"rows_scanned": file_rows, "scope": "full" if full else "sampled", "errors": errors[:10]}

    by_level = {}
    for level, bucket in representations.items():
        by_level[level] = {"files": bucket["files"], "train": {"original_records": bucket["train"]["original_records"],
            "deduplicated_source_ids": len(bucket["train"]["source_ids"]), "unique_fen_keys": len(bucket["train"]["fen_keys"])},
            "validation": {"original_records": bucket["validation"]["original_records"],
            "deduplicated_source_ids": len(bucket["validation"]["source_ids"]), "unique_fen_keys": len(bucket["validation"]["fen_keys"])},
            "duplicate_id_rows": bucket["duplicate_id_rows"], "scope": bucket["scope"]}
    intersections = {}
    for split, levels in representation_ids.items():
        sets = list(levels.values())
        intersections[split] = {"levels": sorted(levels), "ids_in_every_present_level": len(set.intersection(*sets)) if sets else 0,
                                "union_ids": len(set.union(*sets)) if sets else 0,
                                "per_level_id_counts": {level: len(ids) for level, ids in sorted(levels.items())}}
    id_counts = Counter(canonical["ids"])
    return {"scope": "full" if full else f"first {SAMPLE_ROWS} rows per JSONL file",
        "jsonl_files": len(jsonl_files), "representation_rows_by_level": by_level,
        "representation_id_overlap": intersections,
        "representation_warning": "R0-R3 are alternate renderings of the same source examples; do not sum their records or IDs as independent knowledge.",
        "canonical_graph_test": {"files": sum("/data/graphs/" in name or "/data/test/" in name for name in jsonl_files),
            "original_records": len(canonical["ids"]), "deduplicated_ids": len(set(canonical["ids"])),
            "duplicate_id_rows": len(canonical["ids"]) - len(set(canonical["ids"])),
            "duplicate_id_examples": [key for key, count in id_counts.items() if count > 1][:20],
            "independent_positions": len(canonical["fen_positions"]), "full_fen_valid": canonical["fen_valid"],
            "full_fen_invalid": canonical["fen_invalid"], "errors": canonical["errors"][:30],
            "basis": "unique canonical graph/test FEN key; distinct from representation rows"},
        "result_records": result_files, "file_rows": files}


def _wiki_pages(data: Any) -> list[dict[str, Any]]:
    if not isinstance(data, dict):
        return []
    if data.get("pageid") is not None:
        return [data]
    pages = (data.get("query") or {}).get("pages", {})
    values = pages.values() if isinstance(pages, dict) else pages if isinstance(pages, list) else []
    return [page for page in values if isinstance(page, dict)]


def audit_wiki(archive: zipfile.ZipFile, names: list[str], full: bool) -> dict[str, Any]:
    paths = sorted(name for name in names if "/wiki/" in name and name.lower().endswith(".json"))
    ids, missing, contents, errors = [], Counter(), [], []
    page_count = 0
    for name in paths:
        data, error = _json_doc(archive, name)
        if error:
            _append_error(errors, {"file": name, "error": error})
            continue
        for page in _wiki_pages(data):
            page_count += 1
            if page.get("pageid") is not None:
                ids.append(str(page["pageid"]))
            revision = (page.get("revisions") or [{}])[0]
            revision = revision if isinstance(revision, dict) else {}
            missing["author"] += not bool(revision.get("user") or revision.get("userid"))
            missing["original_link"] += not bool(page.get("fullurl") or page.get("canonicalurl"))
            missing["revision_time"] += not bool(revision.get("timestamp"))
            missing["license_metadata"] += not bool(page.get("content_license") or page.get("license"))
            main_slot = (revision.get("slots") or {}).get("main", {})
            content = main_slot.get("content", revision.get("*", revision.get("content"))) if isinstance(main_slot, dict) else revision.get("*", revision.get("content"))
            if content:
                contents.append(hashlib.sha256(str(content).encode("utf-8")).hexdigest())
    counts = Counter(ids)
    hosts = Counter(PurePosixPath(path).parent.name for path in paths)
    return {"scope": "all JSON page files", "files": len(paths), "original_records": page_count,
        "files_by_host": dict(hosts),
        "deduplicated_records": len(counts), "duplicate_id_rows": sum(count - 1 for count in counts.values()),
        "duplicate_ids": sum(count > 1 for count in counts.values()), "duplicate_content_rows": len(contents) - len(set(contents)),
        "independent_positions": None, "missing_metadata_counts": dict(missing),
        "metadata_status": "needs_review" if any(missing.values()) else "present", "errors": errors}


def audit_qa(archive: zipfile.ZipFile, names: list[str]) -> dict[str, Any]:
    paths = sorted(name for name in names if "/qa/" in name and name.lower().endswith(".json"))
    questions, answers, errors = [], [], []
    for name in paths:
        data, error = _json_doc(archive, name)
        if error:
            _append_error(errors, {"file": name, "error": error})
            continue
        for row in _records(data):
            if row.get("question_id") is not None and row.get("answer_id") is None:
                questions.append(row)
            if row.get("answer_id") is not None:
                answers.append(row)

    def summarize(rows: list[dict[str, Any]], id_key: str, is_answer: bool) -> dict[str, Any]:
        stats = dedup_by_id(rows, id_key)
        missing, content_by_id = Counter(), defaultdict(set)
        for row in rows:
            identifier = str(row.get(id_key))
            owner = row.get("owner") if isinstance(row.get("owner"), dict) else {}
            missing["author"] += not bool(owner.get("user_id") or owner.get("display_name"))
            missing["original_link"] += not bool(row.get("link"))
            missing["creation_time"] += not bool(row.get("creation_date"))
            missing["license"] += not bool(row.get("content_license"))
            content = str(row.get("body") or row.get("title") or "")
            content_by_id[identifier].add(hashlib.sha256(content.encode("utf-8")).hexdigest())
        stats["same_id_different_content"] = [key for key, values in content_by_id.items() if len(values) > 1][:30]
        stats["missing_metadata_counts"] = dict(missing)
        stats["metadata_status"] = "needs_review" if any(missing.values()) else "present"
        stats["independent_positions"] = None
        return stats

    return {"scope": "all saved JSON response files", "files": len(paths),
        "question_files": sum("/questions/" in name for name in paths),
        "answer_files": sum("/answers/" in name for name in paths),
        "questions": summarize(questions, "question_id", False), "answers": summarize(answers, "answer_id", True),
        "errors": errors, "embedded_board_notation": {"status": "not_extracted_or_validated",
        "note": "Q&A bodies are HTML with nonuniform FEN/PGN fragments; no regex-derived count is treated as validated chess data."}}


class ImageRefs(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.refs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "img":
            src = dict(attrs).get("src")
            if src:
                self.refs.append(src)


def _nested_archive(archive: zipfile.ZipFile, path: str, full: bool) -> dict[str, Any]:
    result: dict[str, Any] = {"archive": path, "status": "needs_review", "unsafe_paths": [], "errors": []}
    try:
        blob = archive.read(path)
        with zipfile.ZipFile(io.BytesIO(blob)) as nested:
            members = [item for item in nested.infolist() if not item.is_dir()]
            result.update({"outer_size_bytes": len(blob), "member_count": len(members),
                           "expanded_size_bytes": sum(item.file_size for item in members)})
            result["unsafe_paths"] = [item.filename for item in members if unsafe_path(item.filename)]
            types = Counter(PurePosixPath(item.filename).suffix.lower() or "[none]" for item in members)
            result["members_by_type"] = dict(types)
            if full:
                bad = nested.testzip()
                result["crc_error_member"] = bad
                if bad:
                    result["errors"].append(f"CRC failure: {bad}")
            result["status"] = "invalid" if result["unsafe_paths"] or result.get("crc_error_member") else "ok" if full else "not_crc_checked"
    except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
        result["status"] = "invalid"
        result["errors"].append(f"{type(exc).__name__}: {exc}")
    return result


def audit_books(archive: zipfile.ZipFile, names: list[str], full: bool) -> dict[str, Any]:
    paths = sorted(name for name in names if "/books/" in name and name.lower().endswith(".zip"))
    books = []
    for path in paths:
        info = _nested_archive(archive, path, full)
        try:
            nested = zipfile.ZipFile(io.BytesIO(archive.read(path)))
            members = [item for item in nested.infolist() if not item.is_dir() and not unsafe_path(item.filename)]
            texts = [item.filename for item in members if PurePosixPath(item.filename).suffix.lower() in {".txt", ".htm", ".html", ".pdf", ".tex"}]
            images = [item.filename for item in members if PurePosixPath(item.filename).suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}]
            license_files = [item.filename for item in members if PurePosixPath(item.filename).name.casefold() in {"license", "license.txt", "copying", "copyright"}]
            refs, text_preview, body_size = [], "", 0
            if full:
                image_lookup = {PurePosixPath(item).name.casefold() for item in images}
                for text_path in texts:
                    suffix = PurePosixPath(text_path).suffix.lower()
                    if suffix not in {".htm", ".html", ".txt"}:
                        continue
                    content = nested.read(text_path)
                    body_size += len(content)
                    text_preview += content[:1_000_000].decode("utf-8", errors="replace")
                    if suffix in {".htm", ".html"}:
                        parser = ImageRefs()
                        parser.feed(content.decode("utf-8", errors="replace"))
                        refs.extend(parser.refs)
                missing = sorted({ref for ref in refs if PurePosixPath(ref).name.casefold() not in image_lookup})
                diagram_hints = len(re.findall(r"\b(?:diagram|figure|fig\.?\s*\d+|position\s+\d+)\b", text_preview, re.I))
            else:
                missing, diagram_hints, body_size = [], None, None
            text_only = bool(texts) and not images and not any(PurePosixPath(item).suffix.lower() == ".pdf" for item in texts)
            if missing:
                diagram_status = "needs_review_missing_referenced_images"
            elif refs:
                diagram_status = "html_image_references_resolve_semantics_unchecked"
            elif diagram_hints:
                diagram_status = "needs_review_text_mentions_diagrams_without_verified_links"
            else:
                diagram_status = "needs_review_no_body_diagram_links_verified"
            books.append({**info, "body_files": texts, "body_file_count": len(texts), "body_bytes_scanned": body_size,
                "image_files": images, "image_file_count": len(images), "other_attachment_count": max(0, info.get("member_count", 0) - len(texts) - len(images)),
                "license_evidence_files": license_files, "html_image_references": len(refs) if full else None,
                "figure_named_images": [image for image in images if re.search(r"(?:fig(?:ure)?|diagram|board)[-_ ]*\d+", PurePosixPath(image).name, re.I)],
                "other_image_files": [image for image in images if not re.search(r"(?:fig(?:ure)?|diagram|board)[-_ ]*\d+", PurePosixPath(image).name, re.I)],
                "missing_image_references": missing, "diagram_keyword_hits": diagram_hints,
                "body_or_diagram_status": diagram_status, "text_only_body": text_only})
            nested.close()
        except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
            books.append({**info, "errors": info.get("errors", []) + [str(exc)]})
    return {"scope": "full nested archive check" if full else "nested member inventory; CRC/body refs not checked",
        "archive_count": len(paths), "body_file_count": sum(book.get("body_file_count", 0) for book in books),
        "image_file_count": sum(book.get("image_file_count", 0) for book in books),
        "other_attachment_count": sum(book.get("other_attachment_count", 0) for book in books), "books": books}


def audit_commentary(archive: zipfile.ZipFile, names: list[str], full: bool) -> dict[str, Any]:
    paths = sorted(name for name in names if "/commentary/" in name and name.lower().endswith(".zip"))
    packages = []
    for path in paths:
        info = _nested_archive(archive, path, full)
        package = {**info, "pgn_files": 0, "original_games": 0, "deduplicated_games": 0,
                   "mainline_comment_count": 0, "independent_positions": 0, "pgn_errors": []}
        try:
            with zipfile.ZipFile(io.BytesIO(archive.read(path))) as nested:
                members = [item for item in nested.infolist() if not item.is_dir() and not unsafe_path(item.filename)]
                pgns = [item for item in members if PurePosixPath(item.filename).suffix.lower() == ".pgn"]
                package["pgn_files"] = len(pgns)
                selected = pgns if full else pgns[:5]
                game_ids, positions = set(), set()
                for member in selected:
                    with nested.open(member) as raw, io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace") as stream:
                        per_file = 0
                        while full or per_file < 20:
                            game = chess.pgn.read_game(stream) if chess else None
                            if game is None:
                                break
                            per_file += 1
                            package["original_games"] += 1
                            if game.errors:
                                _append_error(package["pgn_errors"], {"file": member.filename, "errors": [str(err) for err in game.errors[:3]]})
                            package["mainline_comment_count"] += sum(bool(node.comment.strip()) for node in game.mainline())
                            board = game.end().board()
                            if chess:
                                positions.add(position_key(board))
                            identity = " ".join(game.headers.get(key, "") for key in ("Event", "Site", "Date", "White", "Black", "Result"))
                            moves = " ".join(move.uci() for move in game.mainline_moves())
                            game_ids.add(hashlib.sha256((identity + "\n" + moves).encode()).hexdigest())
                package["deduplicated_games"] = len(game_ids)
                package["independent_positions"] = len(positions)
                package["pgn_scope"] = "full" if full else "first 5 PGN files, first 20 games/file"
        except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
            package["errors"] = package.get("errors", []) + [str(exc)]
        packages.append(package)
    code_archives = [item["archive"] for item in packages if item["pgn_files"] == 0]
    return {"scope": "full" if full else "sampled PGN payloads; all archive member lists", "archive_count": len(paths),
        "archives": packages, "code_archives_not_datasets": code_archives,
        "warning": "ChessCommentaryGeneration is a code repository; its code does not constitute the paper's commentary dataset.",
        "totals": {key: sum(item.get(key, 0) for item in packages) for key in
            ("pgn_files", "original_games", "deduplicated_games", "mainline_comment_count", "independent_positions")}}


def audit_puzzles(names: set[str], full: bool) -> dict[str, Any]:
    paths = sorted(name for name in names if "/puzzles/" in name or name.startswith("raw/puzzles/"))
    return {"scope": "full inventory check", "files": len(paths), "paths": paths,
        "original_records": 0, "deduplicated_records": 0, "independent_positions": 0,
        "status": "missing" if not paths else "present_not_fully_decoded",
        "validation": {"valid": 0, "invalid": 0, "errors": []},
        "note": "The collection report claims a 6,217,718-row Lichess puzzle file, but no raw/puzzles member is present in this ZIP." if not paths else None}


def report_claims(archive: zipfile.ZipFile, names: set[str]) -> list[str]:
    path = next((name for name in names if PurePosixPath(name).name == REPORT_NAME), None)
    if not path:
        return []
    text = archive.read(path).decode("utf-8-sig", errors="replace")
    tokens = ("开局名称", "战术主题", "Praxis", "data/R", "经典书籍", "维基内容", "Stack Exchange", "人工注释", "题库", "Lichess", "补充校验")
    return [line.strip() for line in text.splitlines() if line.strip().startswith("-") and any(token in line for token in tokens)]


def findings(manifest: list[dict[str, Any]], inventory: list[dict[str, Any]], manifest_errors: list[str], sources: dict[str, Any]) -> list[dict[str, Any]]:
    actual = {normalize_member(item["path"]) for item in inventory}
    actual_dirs = {"/".join(path.split("/")[:index]) for path in actual for index in range(1, len(path.split("/")))}
    results, counts = [], Counter()
    for row in manifest:
        path = manifest_path(str(row.get("path") or ""))
        if path:
            counts[path] += 1
        if path and path not in actual and path not in actual_dirs and row.get("status") in {"ok", "complete"}:
            results.append({"kind": "manifest_success_but_missing_file", "path": path, "group": row.get("group"), "status": row.get("status")})
    results.extend({"kind": "manifest_repeated_path", "path": path, "entries": count} for path, count in counts.items() if count > 1)
    results.extend({"kind": "manifest_parse_error", "detail": error} for error in manifest_errors)
    if sources["tactical_puzzles"]["status"] == "missing":
        results.append({"kind": "collection_report_mismatch", "source": "tactical puzzles", "detail": "Report states puzzle data was downloaded; ZIP has no puzzle payload."})
    return results


def _claim_comparisons(claims: list[str], sources: dict[str, Any], full: bool) -> list[dict[str, Any]]:
    text = "\n".join(claims)
    comparisons = []
    eco = re.search(r"五个 TSV 共\s*([\d,]+)\s*条", text)
    if eco:
        actual = sources["eco"]["observed_total_rows"]
        comparisons.append({"source": "ECO", "reported": int(eco.group(1).replace(",", "")), "observed": actual,
            "observed_scope": "all rows counted; PGN validation full" if full else "all row count; PGN validation sampled", "consistent": int(eco.group(1).replace(",", "")) == actual})
    qa = re.search(r"已去重\s*([\d,]+)\s*个问题、\s*([\d,]+)\s*个回答", text)
    if qa:
        for kind, reported, metric in (("questions", int(qa.group(1).replace(",", "")), sources["stack_exchange"]["questions"]),
                                       ("answers", int(qa.group(2).replace(",", "")), sources["stack_exchange"]["answers"])):
            observed = metric["deduplicated_records"]
            comparisons.append({"source": f"Stack Exchange {kind}", "reported": reported, "observed": observed, "consistent": reported == observed})
    for match in re.finditer(r"data/(R[0-3])/(train|validation)\.jsonl:\s*([\d,]+)\s*行", text):
        level, split, declared_text = match.groups()
        declared = int(declared_text.replace(",", ""))
        observed = sources["praxis"]["representation_rows_by_level"].get(level, {}).get(split, {}).get("original_records")
        comparisons.append({"source": f"Praxis {level}/{split}", "reported": declared, "observed": observed,
            "observed_scope": "full" if full else f"sampled {observed} rows", "consistent": declared == observed if full else None})
    wiki_claim = next((claim for claim in claims if "维基内容" in claim), "")
    for host, declared_text in re.findall(r"['\"]([^'\"]+\.org)['\"]\s*:\s*([\d,]+)", wiki_claim):
        declared = int(declared_text.replace(",", ""))
        observed = sources["wiki"]["files_by_host"].get(host, 0)
        comparisons.append({"source": f"Wiki {host}", "reported": declared, "observed": observed, "consistent": declared == observed})
    book_claim = next((claim for claim in claims if "经典书籍" in claim), "")
    if book_claim:
        comparisons.append({"source": "Book archive packages", "reported": "4 named works plus one alternate Chess Fundamentals package", "observed": sources["books"]["archive_count"],
            "consistent": sources["books"]["archive_count"] == 5})
        comparisons.append({"source": "Book ZIP integrity checks", "reported": "all book ZIPs checked", "observed_ok": sum(book.get("status") == "ok" for book in sources["books"]["books"]),
            "observed_total": sources["books"]["archive_count"], "consistent": all(book.get("status") == "ok" for book in sources["books"]["books"]) if full else None})
    game_claim = next((claim for claim in claims if "chess-games" in claim or "PGN 文件" in claim), "")
    if game_claim:
        declared_files = re.search(r"(\d+)\s*个 PGN 文件", game_claim)
        declared_games = re.search(r"解析出\s*(\d+)\s*局", game_claim)
        declared_comments = re.search(r"[、,，]\s*(\d+)\s*处主线文字注释", game_claim)
        if declared_files and declared_games and declared_comments:
            declared_files, declared_games, declared_comments = int(declared_files.group(1)), int(declared_games.group(1)), int(declared_comments.group(1))
            observed = sources["annotated_games"]["totals"]
            comparisons.extend([
                {"source": "Annotated PGN files", "reported": declared_files, "observed": observed["pgn_files"], "consistent": declared_files == observed["pgn_files"]},
                {"source": "Annotated games", "reported": declared_games, "observed": observed["original_games"], "observed_scope": "full" if full else "sampled PGN payloads", "consistent": declared_games == observed["original_games"] if full else None},
                {"source": "Mainline comments", "reported": declared_comments, "observed": observed["mainline_comment_count"], "observed_scope": "full" if full else "sampled PGN payloads", "consistent": declared_comments == observed["mainline_comment_count"] if full else None},
                {"source": "PGN parse errors", "reported": 0, "observed": sum(len(item.get("pgn_errors", [])) for item in sources["annotated_games"]["archives"]), "consistent": sum(len(item.get("pgn_errors", [])) for item in sources["annotated_games"]["archives"]) == 0},
            ])
    if "题库" in text:
        puzzle_claim = re.search(r"题目为\s*([\d,]+)\s*条", text)
        declared = int(puzzle_claim.group(1).replace(",", "")) if puzzle_claim else "payload claimed in report"
        comparisons.append({"source": "Lichess tactical puzzles", "reported": declared, "observed": sources["tactical_puzzles"]["files"], "observed_unit": "files", "consistent": sources["tactical_puzzles"]["files"] > 0})
    return comparisons


def recommendations() -> list[dict[str, str]]:
    return [
        {"dataset": "ECO openings", "decision": "directly processable with source metadata retained", "basis": "TSV rows and legal PGN examples are checked; the source README declares CC0. This is not a legal opinion."},
        {"dataset": "Praxis", "decision": "process only with ID-based deduplication and attribution", "basis": "R0-R3 represent shared source IDs; upstream metadata declares CC BY 4.0. Preserve the upstream README and manifest."},
        {"dataset": "Wikipedia/Wikibooks", "decision": "needs attribution and revision metadata", "basis": "Page/revision author, time, source link or license fields are missing; topic relevance is not audited."},
        {"dataset": "Stack Exchange", "decision": "needs per-post metadata completion", "basis": "Deduplicate by question_id/answer_id and preserve author, permalink, creation time and content_license; missing fields are listed."},
        {"dataset": "Books", "decision": "needs edition, license and diagram review", "basis": "Body, images and attachments vary by package; text-only editions can omit diagrams. No reuse permission is inferred."},
        {"dataset": "Annotated games", "decision": "needs provenance and content-license review", "basis": "PGN repository can be inspected; code repository contents are not treated as the paper's commentary dataset."},
        {"dataset": "Tactical puzzles", "decision": "not processable from this ZIP", "basis": "The report mentions millions of records, but the puzzle payload is absent from the actual archive."},
    ]


def audit_archive(path: str | Path, full: bool = False) -> dict[str, Any]:
    archive_path = Path(path).resolve()
    with zipfile.ZipFile(archive_path) as archive:
        names = {item.filename for item in archive.infolist() if not item.is_dir()}
        manifest, manifest_errors = _manifest(archive, names, full)
        inventory = _inventory(archive, manifest)
        claims = report_claims(archive, names)
        sources = {
            "eco": audit_eco(archive, sorted(names), full),
            "praxis": audit_praxis(archive, sorted(names), full),
            "wiki": audit_wiki(archive, sorted(names), full),
            "stack_exchange": audit_qa(archive, sorted(names)),
            "books": audit_books(archive, sorted(names), full),
            "annotated_games": audit_commentary(archive, sorted(names), full),
            "tactical_puzzles": audit_puzzles(names, full),
        }
        format_results = audit_formats(archive, inventory, full)
        issues = findings(manifest, inventory, manifest_errors, sources)
        comparisons = _claim_comparisons(claims, sources, full)
        issues.extend({"kind": "report_claim_comparison", **item} for item in comparisons if item.get("consistent") is False)
        nested_paths = [item["path"] for item in inventory if item["type"] == "ZIP"]
        nested_archives = [_nested_archive(archive, name, full) for name in nested_paths if name in names]
        if full:
            bad = archive.testzip()
            if bad:
                issues.append({"kind": "outer_zip_crc_error", "member": bad})
        sizes = Counter()
        for item in inventory:
            sizes[item["type"]] += item["size_bytes"]
        by_group = Counter(item["source_group"] for item in inventory)
        manifest_status = Counter(str(row.get("status") or "missing") for row in manifest)
    return {
        "schema_version": 1,
        "audit_version": VERSION,
        "archive": {"path": str(archive_path), "size_bytes": archive_path.stat().st_size, "mode": "full" if full else "quick",
                     "python_chess_available": chess is not None},
        "coverage": {
            "quick": f"Inventory is complete; all JSON documents, report and manifest are parsed. Large JSONL/TSV streams are sampled at {SAMPLE_ROWS} records/file, PGN samples first 5 files and 20 games/file, nested archives are listed without CRC/body validation.",
            "full": "All JSON/JSONL/TSV records and PGN games are checked; nested archive CRCs and book HTML image references are scanned; outer ZIP CRC is checked.",
            "count_semantics": "files, original records, ID-deduplicated records and independent positions are separate. Null or unmeasured fields are not zero.",
        },
        "inventory": inventory,
        "inventory_summary": {"file_count": len(inventory), "files_by_source_group": dict(by_group),
            "uncompressed_bytes_by_type": dict(sizes), "manifest_event_count": len(manifest),
            "manifest_status_counts": dict(manifest_status), "manifest_errors": manifest_errors},
        "manifest_failures": [{key: row.get(key) for key in ("group", "path", "url", "status", "error", "license", "time")}
            for row in manifest if row.get("status") == "failed"],
        "manifest_findings": issues,
        "format_checks": format_results,
        "sources": sources,
        "collection_report_claims": claims,
        "claim_comparisons": comparisons,
        "nested_archives": nested_archives,
        "recommendations": recommendations(),
        "limitations": ["Report is scoped to this ZIP snapshot; it does not prove upstream completeness or legal permission.",
            "Quick mode samples large row streams and PGN files; sampled counts must not be presented as population totals.",
            "Q&A body-embedded FEN/PGN is not extracted because HTML formats are not uniform.",
            "Book diagram references are checked only in full mode; image semantic correctness and PDF content are not OCR-validated.",
            "Wiki topic relevance, page-specific terms and complete attribution require human review."],
    }


def render_report(result: dict[str, Any]) -> str:
    sources = result["sources"]
    eco, praxis, wiki, qa = sources["eco"], sources["praxis"], sources["wiki"], sources["stack_exchange"]
    games, books, puzzles = sources["annotated_games"], sources["books"], sources["tactical_puzzles"]
    lines = ["# Knowledge Collection Audit", "", f"Archive: `{result['archive']['path']}`  ",
        f"Mode: **{result['archive']['mode']}**  ", f"Outer files: **{result['inventory_summary']['file_count']}**", "",
        "## Count Summary", "", "Counts distinguish files, raw records, deduplicated records and independent positions.",
        "Sampled fields are not complete source totals.", "",
        "| Source | Files / packages | Original records | Deduplicated records | Independent positions | Scope |",
        "|---|---:|---:|---:|---:|---|"]
    def add(source: str, files: Any, original: Any, dedup: Any, positions: Any, scope: str) -> None:
        if isinstance(positions, dict):
            positions = positions.get("count") if positions.get("count") is not None else f"sample {positions.get('sample_count')}"
        lines.append(f"| {source} | {files} | {original} | {dedup if dedup is not None else 'not measured'} | {positions if positions is not None else 'n/a'} | {scope} |")
    add("ECO", eco["files"], eco["original_records"], eco["deduplicated_records"], eco["independent_positions"], eco["scope"])
    canonical = praxis["canonical_graph_test"]
    add("Praxis canonical graph/test", canonical["files"], canonical["original_records"], canonical["deduplicated_ids"], canonical["independent_positions"], praxis["scope"])
    add("Wiki pages", wiki["files"], wiki["original_records"], wiki["deduplicated_records"], wiki["independent_positions"], wiki["scope"])
    add("Stack Exchange questions", qa["question_files"], qa["questions"]["original_records"], qa["questions"]["deduplicated_records"], None, qa["scope"])
    add("Stack Exchange answers", qa["answer_files"], qa["answers"]["original_records"], qa["answers"]["deduplicated_records"], None, qa["scope"])
    add("Books", books["archive_count"], "n/a", "n/a", None, books["scope"])
    add("Annotated PGN games", games["totals"]["pgn_files"], games["totals"]["original_games"], games["totals"]["deduplicated_games"], games["totals"]["independent_positions"], games["scope"])
    add("Tactical puzzles", puzzles["files"], puzzles["original_records"], puzzles["deduplicated_records"], puzzles["independent_positions"], puzzles["scope"])
    lines.extend(["", "## Praxis R0-R3 Cross-Reference", "", praxis["representation_warning"], "", "```json",
        json.dumps({"levels": praxis["representation_rows_by_level"], "overlap": praxis["representation_id_overlap"]}, ensure_ascii=False, indent=2), "```", "",
        "## Report Claims vs Actual Files", ""])
    lines.extend(f"- Claim: {claim}" for claim in result["collection_report_claims"])
    if result["claim_comparisons"]:
        lines.extend(["", "| Source | Report claim | Observed | Consistent |", "|---|---:|---:|---|"])
        for item in result["claim_comparisons"]:
            observed = item.get("observed", item.get("observed_files", "n/a"))
            lines.append(f"| {item['source']} | {item.get('reported')} | {observed} | {item.get('consistent')} |")
    lines.extend(["", "## QA Attribution Gaps", ""])
    for label, item in (("Questions", qa["questions"]), ("Answers", qa["answers"])):
        lines.append(f"- {label}: {json.dumps(item['missing_metadata_counts'], ensure_ascii=False, sort_keys=True)}")
        lines.append(f"  Duplicate ID rows: {item['duplicate_id_rows']}; IDs with conflicting content: {len(item['same_id_different_content'])}.")
    lines.extend(["", "## Books and Nested Archives", "", f"Book packages: {books['archive_count']}; body files: {books['body_file_count']}; image files: {books['image_file_count']}; other attachments: {books['other_attachment_count']}.",
        "Books are counted as archive packages, not distinct complete works. Per-package body/images/license evidence is in `audit.json`.",
        "", "| Book package | Body files | Images | Figure-named images | Other attachments | Diagram check |", "|---|---:|---:|---:|---:|---|"])
    for book in books["books"]:
        lines.append(f"| `{book['archive']}` | {book.get('body_file_count', 0)} | {book.get('image_file_count', 0)} | {len(book.get('figure_named_images', []))} | {book.get('other_attachment_count', 0)} | {book.get('body_or_diagram_status', 'unknown')} |")
    lines.extend(["", "| Nested ZIP | Members | Expanded bytes | Status | Unsafe paths | CRC failure |", "|---|---:|---:|---|---:|---|"])
    for item in result["nested_archives"]:
        lines.append(f"| `{item['archive']}` | {item.get('member_count', 'n/a')} | {item.get('expanded_size_bytes', 'n/a')} | {item.get('status')} | {len(item.get('unsafe_paths', []))} | {item.get('crc_error_member', 'not checked')} |")
    lines.extend([
        "", "Nested ZIPs are inspected in memory and never extracted to disk. Path traversal names are reported; this repository's code ZIP is not its associated paper dataset.",
        "", "## Findings", ""])
    if result["manifest_findings"]:
        lines.extend(f"- `{item.get('kind')}`: {json.dumps(item, ensure_ascii=False, sort_keys=True)}" for item in result["manifest_findings"])
    else:
        lines.append("No manifest discrepancies detected.")
    manifest_summary = result["inventory_summary"]
    lines.extend(["", "## Manifest Events", "", f"Recorded events: {manifest_summary['manifest_event_count']}; status counts: `{json.dumps(manifest_summary['manifest_status_counts'], ensure_ascii=False, sort_keys=True)}`.",
        "Repeated paths are repeated collector events and do not by themselves prove duplicate content; source-record duplication is counted separately by dataset IDs."])
    if result["manifest_failures"]:
        lines.extend(["", "Failed collector events:"])
        lines.extend(f"- `{row.get('group')}` `{row.get('path')}`: {row.get('error') or 'no error detail'}" for row in result["manifest_failures"])
    lines.extend(["", "## Import Recommendations", ""])
    lines.extend(f"- **{item['dataset']}**: {item['decision']}. {item['basis']}" for item in result["recommendations"])
    lines.extend(["", "Missing or ambiguous source/license metadata remains `missing`/`needs_review`; this audit makes no rights determination.",
        "", "## Structured Format Checks", "", f"Files checked: {result['format_checks']['files_checked']}; valid: {result['format_checks']['valid_files']}; invalid: {result['format_checks']['invalid_files']}; scope: {result['format_checks']['scope']}.",
        "PGN/FEN validity details and line-level errors are in `audit.json`.", "", "## File Inventory", "",
        "| Path | Type | Size bytes | Source | Data provenance | License state |", "|---|---|---:|---|---|---|"])
    for item in result["inventory"]:
        provenance = "; ".join(f"{p.get('group')}:{p.get('url') or 'no URL'}" for p in item["provenance"]) or "missing"
        lines.append(f"| `{item['path']}` | {item['type']} | {item['size_bytes']} | {item['source_group']} | {provenance} | {item['license_status']} |")
    lines.extend(["", "## Limits", ""])
    lines.extend(f"- {limit}" for limit in result["limitations"])
    return "\n".join(lines) + "\n"


def write_outputs(result: dict[str, Any], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output_dir / "REPORT.md").write_text(render_report(result), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE, help="input archive; read only")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--quick", action="store_true", help="sample long streams (default)")
    mode.add_argument("--full", action="store_true", help="validate all rows/games and archive CRCs")
    parser.add_argument("--output-dir", type=Path, default=OUT_DIR, help="must stay inside this isolated directory")
    args = parser.parse_args(argv)
    output_dir = args.output_dir.resolve()
    if not output_dir.is_relative_to(OUT_DIR.resolve()):
        parser.error(f"output directory must be inside {OUT_DIR}")
    if not args.archive.is_file():
        parser.error(f"archive not found: {args.archive}")
    try:
        result = audit_archive(args.archive, full=args.full)
        write_outputs(result, output_dir)
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        print(f"audit failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"mode": result["archive"]["mode"], "files": result["inventory_summary"]["file_count"],
        "findings": len(result["manifest_findings"]), "format_files_checked": result["format_checks"]["files_checked"],
        "audit_json": str(output_dir / "audit.json"), "report": str(output_dir / "REPORT.md")}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
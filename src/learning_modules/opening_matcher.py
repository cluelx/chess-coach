"""Deterministic ECO opening matcher backed only by the collected TSV records."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
import time
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

import chess
import chess.pgn


VERSION = "opening-matcher-v1"
MIN_MATCH_PLIES = 4
START_FEN = chess.STARTING_FEN
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_ARCHIVE = SCRIPT_DIR.parents[1] / "chess_kb_collection.zip"
TSV_MEMBERS = tuple(f"raw/openings/{letter}.tsv" for letter in "abcde")


def position_key(board: chess.Board) -> str:
    """Position identity excluding clocks but retaining side and legal rights."""
    ep = chess.square_name(board.ep_square) if board.ep_square is not None and board.has_legal_en_passant() else "-"
    return " ".join((board.board_fen(), "w" if board.turn else "b", board.castling_xfen(), ep))


def _read_game(movetext: str) -> tuple[chess.pgn.Game | None, str | None]:
    try:
        game = chess.pgn.read_game(io.StringIO(movetext))
    except Exception as exc:
        return None, str(exc)
    if game is None:
        return None, "no legal PGN movetext parsed"
    if game.errors:
        return game, "; ".join(str(error) for error in game.errors[:3])
    return game, None


class OpeningIndex:
    def __init__(self, records: list[dict[str, Any]], data_version: str, archive_path: str):
        self.records = records
        self.data_version = data_version
        self.archive_path = archive_path
        self.by_position: dict[str, list[tuple[dict[str, Any], int]]] = defaultdict(list)
        self.valid_records = 0
        self.invalid_records: list[dict[str, Any]] = []
        for record in records:
            game, error = _read_game(record["pgn"])
            if error or game is None or game.board().chess960 or not game.board().is_valid():
                self.invalid_records.append({"source_file": record["source_file"], "line": record["line"], "error": error or "invalid initial board"})
                continue
            record["_moves_uci"] = [move.uci() for move in game.mainline_moves()]
            board = game.board()
            self.by_position[position_key(board)].append((record, 0))
            for ply, move in enumerate(game.mainline_moves(), 1):
                if move not in board.legal_moves:
                    error = f"illegal move at ply {ply}"
                    break
                board.push(move)
                self.by_position[position_key(board)].append((record, ply))
            if error:
                self.invalid_records.append({"source_file": record["source_file"], "line": record["line"], "error": error})
                for key in list(self.by_position):
                    self.by_position[key] = [pair for pair in self.by_position[key] if pair[0] is not record]
                continue
            self.valid_records += 1
        for matches in self.by_position.values():
            matches.sort(key=lambda pair: (pair[0]["source_file"], pair[0]["line"], pair[0]["eco"], pair[0]["name"]))

    @classmethod
    def from_zip(cls, archive_path: str | Path) -> "OpeningIndex":
        archive_path = Path(archive_path)
        records: list[dict[str, Any]] = []
        digest = hashlib.sha256()
        with zipfile.ZipFile(archive_path) as archive:
            for member in TSV_MEMBERS:
                if archive.getinfo(member).file_size > 16 * 1024 * 1024:
                    raise ValueError("Opening index is too large")
                raw = archive.read(member)
                digest.update(member.encode("utf-8") + b"\0" + hashlib.sha256(raw).digest())
                text = io.StringIO(raw.decode("utf-8-sig"), newline="")
                for line_no, raw_line in enumerate(text, 1):
                    if line_no == 1:
                        header = next(csv.reader([raw_line], delimiter="\t"), [])
                        if [item.strip().lower() for item in header] != ["eco", "name", "pgn"]:
                            raise ValueError(f"unexpected TSV header in {member}: {header!r}")
                        continue
                    if not raw_line.strip():
                        continue
                    fields = next(csv.reader([raw_line], delimiter="\t"), [])
                    if len(fields) != 3:
                        records.append({"eco": "", "name": "", "pgn": "", "source_file": member, "line": line_no,
                                        "raw_record": raw_line.rstrip("\r\n"), "parse_error": f"expected 3 TSV fields, got {len(fields)}"})
                        continue
                    records.append({"eco": fields[0], "name": fields[1], "pgn": fields[2], "source_file": member,
                                    "line": line_no, "raw_record": raw_line.rstrip("\r\n")})
        return cls(records, digest.hexdigest(), str(archive_path))

    @classmethod
    def from_records(cls, records: Iterable[dict[str, Any]], data_version: str = "test-data") -> "OpeningIndex":
        return cls(list(records), data_version, "<in-memory>")

    def _base_result(self, status: str, initial_fen: str | None = None) -> dict[str, Any]:
        return {
            "status": status,
            "eco": None,
            "opening_name": None,
            "opening_system": None,
            "opening_system_status": "unknown_no_mapping",
            "matched_ply": None,
            "matched_position": None,
            "match_method": None,
            "candidates": [],
            "ambiguous": False,
            "pgn_header": {},
            "header_conflicts": [],
            "initial_fen": initial_fen,
            "recognition_version": VERSION,
            "data_version": self.data_version,
        }

    def _recognize_positions(self, board: chess.Board, moves: list[chess.Move], headers: dict[str, str],
                             initial_fen: str, unsupported_variant: bool = False) -> dict[str, Any]:
        if unsupported_variant:
            return self._base_result("unsupported_variant", initial_fen)
        if board.chess960:
            return self._base_result("unsupported_variant", initial_fen)
        if not board.is_valid():
            return self._base_result("invalid_position", initial_fen)
        if position_key(board) != position_key(chess.Board()):
            return self._base_result("non_standard_initial_position", initial_fen)

        positions: list[tuple[int, str, str]] = [(0, position_key(board), board.fen())]
        for ply, move in enumerate(moves, 1):
            if move not in board.legal_moves:
                result = self._base_result("illegal_moves", initial_fen)
                result["error"] = f"illegal move at ply {ply}"
                result["pgn_header"] = headers
                return result
            board.push(move)
            positions.append((ply, position_key(board), board.fen()))

        matched: dict[int, dict[tuple[str, int, int, str], tuple[dict[str, Any], str, int]]] = {}
        for actual_ply, key, _fen in positions:
            for record, record_ply in self.by_position.get(key, []):
                if record_ply == actual_ply and actual_ply <= len(moves):
                    exact_sequence = all(
                        move.uci() == record["_moves_uci"][index]
                        for index, move in enumerate(moves[:actual_ply])
                    )
                else:
                    exact_sequence = False
                method = "move_sequence" if exact_sequence else "position_transposition"
                identity = (record["source_file"], record["line"], record_ply, method)
                matched.setdefault(actual_ply, {})[identity] = (record, method, record_ply)

        eligible = [ply for ply, candidates in matched.items() if ply >= MIN_MATCH_PLIES and candidates]
        best_ply = max(eligible) if eligible else max((ply for ply, candidates in matched.items() if candidates), default=None)
        if best_ply is None:
            status = "insufficient_moves" if len(moves) < MIN_MATCH_PLIES else "unknown_opening"
            result = self._base_result(status, initial_fen)
            result["pgn_header"] = headers
            return result

        pairs = list(matched[best_ply].values())
        candidates = [
            {"eco": record["eco"], "opening_name": record["name"], "matched_ply": best_ply,
             "record_ply": record_ply,
             "match_method": method, "source_file": record["source_file"], "line": record["line"],
             "raw_record": record["raw_record"]}
            for record, method, record_ply in pairs
        ]
        candidates.sort(key=lambda row: (row["source_file"], row["line"], row["eco"], row["opening_name"], row["match_method"]))
        identities = {(candidate["eco"], candidate["opening_name"]) for candidate in candidates}
        ambiguous = len(identities) > 1
        accepted = best_ply >= MIN_MATCH_PLIES
        status = "ambiguous" if ambiguous and accepted else "matched" if accepted else "insufficient_moves" if len(moves) < MIN_MATCH_PLIES else "unknown_opening"
        result = self._base_result(status, initial_fen)
        result.update({
            "eco": candidates[0]["eco"] if accepted and not ambiguous else None,
            "opening_name": candidates[0]["opening_name"] if accepted and not ambiguous else None,
            "matched_ply": best_ply,
            "matched_position": positions[best_ply][2],
            "match_method": "move_sequence" if any(candidate["match_method"] == "move_sequence" for candidate in candidates) else "position_transposition",
            "candidates": candidates,
            "ambiguous": ambiguous,
            "pgn_header": headers,
        })
        conflicts = []
        if headers.get("ECO") and headers["ECO"] not in {candidate["eco"] for candidate in candidates}:
            conflicts.append({"field": "ECO", "header_value": headers["ECO"], "matched_values": sorted({c["eco"] for c in candidates})})
        if headers.get("Opening") and headers["Opening"].strip().casefold() not in {c["opening_name"].strip().casefold() for c in candidates}:
            conflicts.append({"field": "Opening", "header_value": headers["Opening"], "matched_values": sorted({c["opening_name"] for c in candidates})})
        result["header_conflicts"] = conflicts if accepted else []
        return result

    def recognize_moves(self, moves: Iterable[str], initial_fen: str | None = None) -> dict[str, Any]:
        initial = initial_fen or START_FEN
        try:
            board = chess.Board(initial)
        except ValueError as exc:
            result = self._base_result("invalid_position", initial)
            result["error"] = str(exc)
            return result
        if not board.is_valid():
            return self._base_result("invalid_position", initial)
        parsed: list[chess.Move] = []
        for ply, token in enumerate(moves, 1):
            try:
                move = board.parse_san(token)
            except ValueError:
                try:
                    move = chess.Move.from_uci(token)
                except ValueError:
                    result = self._base_result("illegal_moves", initial)
                    result["error"] = f"unrecognized move at ply {ply}: {token}"
                    return result
                if move not in board.legal_moves:
                    result = self._base_result("illegal_moves", initial)
                    result["error"] = f"illegal move at ply {ply}: {token}"
                    return result
            parsed.append(move)
            board.push(move)
        # Replay from the original position in the shared recognizer.
        return self._recognize_positions(chess.Board(initial), parsed, {}, initial)

    def recognize_pgn(self, pgn: str) -> dict[str, Any]:
        game, error = _read_game(pgn)
        if game is None:
            result = self._base_result("invalid_pgn")
            result["error"] = error
            return result
        headers = dict(game.headers)
        variant = headers.get("Variant", "Standard").strip().casefold()
        unsupported = variant not in {"standard", "chess", ""}
        board = game.board()
        initial = board.fen()
        if error:
            result = self._base_result("illegal_pgn" if "illegal" in error.casefold() else "invalid_pgn", initial)
            result.update({"error": error, "pgn_header": headers})
            return result
        if not board.is_valid():
            result = self._base_result("invalid_position", initial)
            result["pgn_header"] = headers
            return result
        if unsupported:
            result = self._base_result("unsupported_variant", initial)
            result["pgn_header"] = headers
            return result
        return self._recognize_positions(board, list(game.mainline_moves()), headers, initial, unsupported)

    def recognize_batch(self, items: Iterable[dict[str, Any]]) -> dict[str, Any]:
        started = time.perf_counter()
        results = []
        for item in items:
            if "pgn" in item:
                results.append(self.recognize_pgn(str(item["pgn"])))
            else:
                results.append(self.recognize_moves(item.get("moves", []), item.get("initial_fen")))
        elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
        return {"results": results, "statistics": {"items": len(results), "elapsed_ms": elapsed_ms,
                                                     "mean_ms": round(elapsed_ms / len(results), 3) if results else 0}}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--pgn-file", type=Path)
    source.add_argument("--moves", help="space-separated SAN or UCI moves")
    source.add_argument("--batch-json", type=Path, help="JSON array of {pgn} or {initial_fen,moves}")
    parser.add_argument("--initial-fen", help="explicit initial FEN for --moves")
    args = parser.parse_args(argv)
    try:
        index = OpeningIndex.from_zip(args.archive)
        if args.batch_json:
            batch = json.loads(args.batch_json.read_text(encoding="utf-8"))
            output = index.recognize_batch(batch)
        elif args.pgn_file:
            output = index.recognize_pgn(args.pgn_file.read_text(encoding="utf-8-sig"))
        else:
            output = index.recognize_moves(args.moves.split(), args.initial_fen)
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, zipfile.BadZipFile, KeyError) as exc:
        print(f"opening matcher error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

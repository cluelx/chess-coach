# Read-Only Tutorial Index Prototype

This scanner uses the repository's existing `data/video-intake`, `data/video-parses` and `data/tutorial-pages` artifacts. It reads JSON and graph files only; it does not open video media, download content, run ASR/board recognition, or modify any source artifact. The SQLite database and coverage report are isolated under this directory by default.

## Commands

From the repository root:

```powershell
python experiments/phase5_parallel/tutorial_index/tutorial_index.py build
python experiments/phase5_parallel/tutorial_index/tutorial_index.py list
python experiments/phase5_parallel/tutorial_index/tutorial_index.py search "伦敦体系" --from 30 --to 120
python experiments/phase5_parallel/tutorial_index/tutorial_index.py fen "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
```

`build` may take `--root`, `--db` and `--report`; output paths must remain inside this isolation directory. The default database is `tutorial_index.sqlite3`; the default run report is `COVERAGE.md`. Re-running the build transactionally recreates rows from the current source snapshot, which makes repeat builds idempotent and removes stale rows after source deletion. Source hashes are compared to report changed/new, unchanged and removed inputs.

The Python API is `build_index(root, db_path)`, `search_text(db_path, query, tutorial_id=None, start_s=None, end_s=None)`, `search_fen(db_path, fen, tutorial_id=None)`, and `list_tutorials(db_path, tutorial_id=None)`. Text search uses SQLite FTS5 over titles and transcript segment text. Results include intake artifact ID, `/tutorial/<id>` only when a page exists or its documented build prerequisites are present, original URL, local source JSON pointer, timestamp, and quality/warning/pending state. `local_url_status` describes artifact readiness only; no HTTP/browser reachability check is made.

## Data semantics and integration

Media IDs come from `video-intake/<intake_id>`, parser graphs are joined by the actual media SHA-256 directory, and page data is joined by the same intake ID. `author` remains null unless an artifact explicitly provides it. Missing completion, verification, warning or pending values are left null/unknown rather than guessed. When generated `tutorial-data.json` contains `segments[].positions[]`, those stored links are copied with their status, confidence, relationship, evidence, and inferred flag. Otherwise subtitles and graph nodes remain unlinked; this prototype does not independently align them.

FEN lookup returns distinct categories: `exact_fen` compares all six normalized fields; `same_position_ignoring_move_counters` keeps piece placement, turn, castling rights and legally effective en-passant state while ignoring clocks; `same_piece_placement_different_turn_or_rights` is explicitly not an identical position. No approximate or similarity search is claimed.

The index is standalone. A future route/search integration can call these APIs using a test database path. No production routes, tutorial outputs, database or import process are modified.

## Tests

```powershell
python -m unittest discover -s experiments/phase5_parallel/tutorial_index -p "test_*.py" -v
```

The focused tests use temporary fixture data inside this directory, including malformed JSON, a linked segment/node, idempotent rebuild, changed/deleted source detection, FTS and exact/state-aware FEN matching.
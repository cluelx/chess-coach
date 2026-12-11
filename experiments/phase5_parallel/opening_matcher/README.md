# Isolated ECO Opening Matcher

This prototype reads the five actual `raw/openings/a.tsv` through `e.tsv` members from `chess_kb_collection.zip`. It does not import the production `src.openings` module, write to the project database, call an engine/model, or alter the ZIP.

## Run

From the repository root:

```powershell
python experiments/phase5_parallel/opening_matcher/opening_matcher.py --moves "e4 e5 Nf3 Nc6"
python experiments/phase5_parallel/opening_matcher/opening_matcher.py --pgn-file path\to\game.pgn
python experiments/phase5_parallel/opening_matcher/opening_matcher.py --batch-json path\to\games.json
```

Use `--archive PATH` to select a different package. Batch JSON is an array whose items are either `{"pgn":"..."}` or `{"initial_fen":"...","moves":["e4","e5"]}`. `--moves` accepts SAN or UCI tokens; a custom initial position must be supplied with `--initial-fen`. Output is JSON on stdout and contains status, ECO, the unmodified English name, matched ply/FEN, method, all deepest candidates with source line/raw TSV text, ambiguity, PGN header conflicts, and recognition/data versions. `matched_ply` counts half-moves from the declared initial position, with the initial board at ply 0. At least four plies are required for an authoritative match; shorter lines may show provisional candidates but return `insufficient_moves`.

## Matching and limits

The index validates every source PGN line with `python-chess` and excludes invalid lines from matching while retaining their source/error details in the index object. Position identity includes piece placement, side to move, castling rights, and only a legally available en-passant square; halfmove/fullmove counters are ignored. Matching checks both the exact UCI sequence and position transpositions, chooses the deepest reached ply, and sorts candidates by source path/line. If equally deep records have different ECO/name pairs, it returns `ambiguous` and does not select a name. PGN `ECO`/`Opening` headers are compared after board matching and never drive the result.

Nonstandard starts, unsupported variants, malformed PGN, illegal moves, unknown lines and short lines have separate statuses. `opening_system` stays null because the source has no evidenced opening-system mapping; names are not translated or truncated. The matcher identifies only positions present in the supplied ECO sample, not the complete opening theory.

## Tests and integration

```powershell
python -m unittest discover -s experiments/phase5_parallel/opening_matcher -p "test_*.py" -v
```

The isolated API is `OpeningIndex.from_zip(path)`, `recognize_pgn(text)`, `recognize_moves(moves, initial_fen=None)`, and `recognize_batch(items)`. A later integration can call this API and explicitly decide how to map a non-ambiguous `opening_name`; no changes to `src/openings.py`, `src/personal.py`, existing import flows or database are included here.
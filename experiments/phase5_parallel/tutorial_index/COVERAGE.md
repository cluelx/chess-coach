# Tutorial Index Coverage

Root: `D:\py\chess-projects\chess-coach`  
Database: `D:\py\chess-projects\chess-coach\experiments\phase5_parallel\tutorial_index\tutorial_index.sqlite3`  
Build time (elapsed): 851.327 ms

## Actual Index Counts

| Item | Count |
|---|---:|
| tutorials | 10 |
| segments | 4263 |
| nodes | 575 |
| segment_nodes | 356 |
| source_files | 35 |
| failures | 2 |
| Invalid FEN nodes | 0 |
| Tutorials missing author metadata | 10 |
| Tutorials marked needs_review | 10 |

Readable media metadata: 9; readable transcripts: 9; generated page datasets: 3; records with local URL: 4

Source changes this build: 0 new/changed, 35 unchanged, 0 removed.

## Coverage and Limits

The scanner reads intake JSON, generated tutorial page JSON, parser graph JSON, and parser manifests. It never opens the referenced video files or launches subtitle/board recognition.

Subtitle-node links are copied only from generated tutorial-data segment `positions`; no subtitle text is heuristically aligned by this prototype.

Author is null unless a source JSON explicitly supplies it. Recognition status, warnings, pending items, board_verified and timestamps are source facts; absent values remain null/unknown.

A local URL means source artifacts are present or satisfy the existing page builder's prerequisites; no HTTP/browser request was made. External source URL reachability is not checked.

FEN exact matching compares normalized six-field FEN. Same-position matching ignores halfmove/fullmove counters but keeps side, castling and legal en-passant. Same board placement with different state is returned separately and is not similarity search.

Malformed or missing input files are listed in SQLite `failures` and do not stop the rest of the scan. A rebuild replaces the index transactionally, so updates and deleted sources cannot leave stale rows; repeated builds remain idempotent.

## Failed Inputs

- `data/video-intake/e2fa305dee5eaee1c51c943b/media.json`: required intake JSON is missing
- `data/video-intake/e2fa305dee5eaee1c51c943b/transcript.json`: required intake JSON is missing


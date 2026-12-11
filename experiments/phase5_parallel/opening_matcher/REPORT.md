# Opening Matcher Validation

## Actual Data

Read `chess_kb_collection.zip` directly; no extraction or source-data writes were performed. The matcher read the five raw TSV members and preserved each source path, line number and exact source row.

| TSV | Parsed records | Legal records |
|---|---:|---:|
| `raw/openings/a.tsv` | 823 | 823 |
| `raw/openings/b.tsv` | 781 | 781 |
| `raw/openings/c.tsv` | 1,250 | 1,250 |
| `raw/openings/d.tsv` | 644 | 644 |
| `raw/openings/e.tsv` | 367 | 367 |
| **Total** | **3,865** | **3,865** |

Validator: installed `python-chess`; invalid example rows: **0**. Dataset version (SHA-256 over ordered member names and content digests): `7a64609eb172cd5298131bd5d8e2835cd6317ade9454f4fad7c1d9ea36c85026`.

## Behavior Check

Input: `e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7`. The deepest reached record position was ply 10, but it had 61 equally supported full-line ECO/name candidates. The module returned `status=ambiguous`, `eco=null`, and `opening_name=null`, preserving the candidates instead of guessing a variation name. This is expected for a source where many later variations share a short prefix.

Focused tests: **9 passed**. They cover standard sequence matching, a transposed move order, ambiguity, incorrect PGN headers, unknown/short lines, custom starts, unsupported variants, illegal moves, batch timing and archive TSV loading.

## Limitations

- Recognition is limited to the five supplied ECO tables; no complete theory or external source is queried.
- The four-ply minimum is a conservative evidence threshold, not a chess-standard definition of when an opening has begun.
- Full raw candidate records can make JSON responses large for common prefixes.
- `opening_system` intentionally remains unknown; this dataset does not provide a defensible independent system taxonomy.
- No production module, importer, database, engine or model was used or changed.
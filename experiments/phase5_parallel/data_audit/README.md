# Knowledge ZIP Audit

Read-only audit for `chess_kb_collection.zip`. The scanner opens the outer and nested ZIP files directly; it does not extract files to disk, import knowledge into the application, write to the formal database, or call models/engines. All outputs are restricted to this directory.

## Run

From the repository root:

```powershell
python experiments/phase5_parallel/data_audit/audit.py --quick
python experiments/phase5_parallel/data_audit/audit.py --full
python experiments/phase5_parallel/data_audit/audit.py --archive path\to\collection.zip --full
python -m unittest discover -s experiments/phase5_parallel/data_audit -p "test_*.py" -v
```

Default input is the repository-root `chess_kb_collection.zip`. `--quick` inventories every outer file, reads the manifest and collection report, validates each JSON document, and samples the first 100 JSONL/TSV records per file. PGN sampling is limited to five PGN files and 20 games per file. Nested ZIP member names are listed without CRC or body/image inspection. `--full` streams all JSONL/TSV rows and PGN games, validates nested archive CRCs and book HTML image references, and checks the outer ZIP CRC. Both modes write `audit.json` and `REPORT.md`; the chosen output directory must remain under this isolation directory.

## Input and output protocol

The audit consumes the actual ZIP members, `raw/manifest.jsonl`, the included collection report, and nested archives. Inventory entries include path, detected type, compressed/uncompressed size, source group, manifest URL/status/license fields, and explicit provenance/license states. Source sections keep file counts, original records, ID-deduplicated records, and distinct positions separate. `null` means not measured/not applicable, never zero.

Praxis R0-R3 source rows are joined by `meta.source_id`; each representation is reported separately and cross-level overlap is shown. Canonical graph/test records and unique FEN positions are counted separately. Stack Exchange questions and answers are deduplicated by their actual IDs and checked for author, permalink, creation time, and `content_license` gaps. PGN is validated with `python-chess`; full FENs are validated with `python-chess`. Two-field Praxis `fen_key` values are only checked for syntax and are not represented as full FEN validation.

Nested ZIPs are inspected in memory; absolute paths and `..` path components are reported. Book body files, images, other attachments, license evidence, and unresolved HTML image references are distinct. A code archive is not interpreted as the research dataset it may be associated with. Missing/uncertain provenance or licensing remains `missing` or `needs_review`; the audit makes no permission determination.

## Main-project integration

This is deliberately not an importer or search index. A later integration can consume `audit.json`, explicitly allow only reviewed source groups/records, preserve each source URL/license/attribution, and import through a separate reviewed process. The report's recommendation labels are triage only, not legal clearance. Current project integration is no-op.
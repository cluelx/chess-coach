# Knowledge Collection Audit

Archive: `D:\py\chess-projects\chess-coach\chess_kb_collection.zip`  
Mode: **full**  
Outer files: **518**

## Count Summary

Counts distinguish files, raw records, deduplicated records and independent positions.
Sampled fields are not complete source totals.

| Source | Files / packages | Original records | Deduplicated records | Independent positions | Scope |
|---|---:|---:|---:|---:|---|
| ECO | 5 | 3865 | 3865 | 3865 | full |
| Praxis canonical graph/test | 3 | 9016 | 9016 | 9016 | full |
| Wiki pages | 168 | 168 | 168 | n/a | all JSON page files |
| Stack Exchange questions | 25 | 7500 | 7498 | n/a | all saved JSON response files |
| Stack Exchange answers | 88 | 19034 | 19030 | n/a | all saved JSON response files |
| Books | 5 | n/a | n/a | n/a | full nested archive check |
| Annotated PGN games | 73 | 142 | 71 | 71 | full |
| Tactical puzzles | 0 | 0 | 0 | 0 | full inventory check |

## Praxis R0-R3 Cross-Reference

R0-R3 are alternate renderings of the same source examples; do not sum their records or IDs as independent knowledge.

```json
{
  "levels": {
    "R0": {
      "files": 2,
      "train": {
        "original_records": 7057,
        "deduplicated_source_ids": 7057,
        "unique_fen_keys": 7057
      },
      "validation": {
        "original_records": 1121,
        "deduplicated_source_ids": 1121,
        "unique_fen_keys": 1121
      },
      "duplicate_id_rows": 0,
      "scope": "full"
    },
    "R1": {
      "files": 2,
      "train": {
        "original_records": 7057,
        "deduplicated_source_ids": 7057,
        "unique_fen_keys": 7057
      },
      "validation": {
        "original_records": 1121,
        "deduplicated_source_ids": 1121,
        "unique_fen_keys": 1121
      },
      "duplicate_id_rows": 0,
      "scope": "full"
    },
    "R2": {
      "files": 2,
      "train": {
        "original_records": 7057,
        "deduplicated_source_ids": 7057,
        "unique_fen_keys": 7057
      },
      "validation": {
        "original_records": 1121,
        "deduplicated_source_ids": 1121,
        "unique_fen_keys": 1121
      },
      "duplicate_id_rows": 0,
      "scope": "full"
    },
    "R3": {
      "files": 2,
      "train": {
        "original_records": 7057,
        "deduplicated_source_ids": 7057,
        "unique_fen_keys": 7057
      },
      "validation": {
        "original_records": 1121,
        "deduplicated_source_ids": 1121,
        "unique_fen_keys": 1121
      },
      "duplicate_id_rows": 0,
      "scope": "full"
    }
  },
  "overlap": {
    "train": {
      "levels": [
        "R0",
        "R1",
        "R2",
        "R3"
      ],
      "ids_in_every_present_level": 7057,
      "union_ids": 7057,
      "per_level_id_counts": {
        "R0": 7057,
        "R1": 7057,
        "R2": 7057,
        "R3": 7057
      }
    },
    "validation": {
      "levels": [
        "R0",
        "R1",
        "R2",
        "R3"
      ],
      "ids_in_every_present_level": 1121,
      "union_ids": 1121,
      "per_level_id_counts": {
        "R0": 1121,
        "R1": 1121,
        "R2": 1121,
        "R3": 1121
      }
    }
  }
}
```

## Report Claims vs Actual Files

- Claim: - Lichess 开局名称：a–e 五个 TSV 共 3865 条，全部通过 python-chess PGN 解析；它们是开局名称和示例着法，并非完整理论文章。
- Claim: - Lichess 战术主题：英文原始 XML 一份；原脚本中两个中文路径已失效，未找到可验证的直接替代，未声称有中文翻译。
- Claim: - Praxis：上游 main 分支 21 个文件已按上游 API 文件大小核对；数据为 Lichess 失误及引擎证据和解释，不是人工注释棋谱。JSONL 数量如下（不同 R 版本是同一批局面的不同表示，不应相加当作独立样本）：
- Claim: - data/R0/train.jsonl: 7057 行
- Claim: - data/R0/validation.jsonl: 1121 行
- Claim: - data/R1/train.jsonl: 7057 行
- Claim: - data/R1/validation.jsonl: 1121 行
- Claim: - data/R2/train.jsonl: 7057 行
- Claim: - data/R2/validation.jsonl: 1121 行
- Claim: - data/R3/train.jsonl: 7057 行
- Claim: - data/R3/validation.jsonl: 1121 行
- Claim: - 经典书籍：4 本 Gutenberg 镜像：Chess Fundamentals、Chess Strategy、The Blue Book of Chess、Chess History and Reminiscences，另含 Chess Fundamentals 的另一版本；每个 ZIP 做了完整性检查。图示必须结合压缩包内图片或 PDF 使用，纯文本可能丢失棋盘图。不能宣称所有 Gutenberg 棋书已下载。
- Claim: - 维基内容：{'zh.wikipedia.org': 2, 'en.wikibooks.org': 126, 'en.wikipedia.org': 40} 页，保存原始 wiki 标记、页面 ID 和修订信息。英文维基百科本次上限 40；中文仅获取到 2 页；Wikibooks 未完成遍历。类别抓取混入棋史等条目，相关性未逐页核验，部分源代码带模板、棋谱标记。页面历史作者与重用署名信息未完整采集。
- Claim: - Chess Stack Exchange：已去重 7498 个问题、19030 个回答；匿名 API 限制及配额可能中止，保存原始接口 JSON，非完整站点快照；不含已删除或不可访问内容。时间窗口采用包含边界，原始文件允许重复，使用时按 ID 去重。
- Claim: - 人工注释棋谱：egor-tensin/chess-games 仓库 73 个 PGN 文件，解析出 142 局、480 处主线文字注释，解析错误 0；非职业棋手精选、注释深度不一。论文 ChessCommentaryGeneration 仓库 ZIP 主要是采集和处理代码，并非论文完整数据。
- Claim: - Lichess 题库：已下载 311006374 字节；完整性检查结果见下方。
- Claim: - Lichess 开局数据及 source/puzzleTheme.xml：CC0 1.0；题库按 Lichess 数据库说明为 CC0。原始题目是战术局面和答案，不能直接当成文字棋理文章；用户评分和标签也可能有误。
- Claim: - Praxis：CC BY 4.0，保留其 README、manifest 和数据文件，并按其条款署名；自动生成内容仍需要独立核验。
- Claim: - Stack Exchange 内容按贡献时间适用不同版本的 CC BY-SA，使用时需逐项保留作者、来源链接、许可版本和署名；问答内容不保证正确。接口返回的字段不一定满足所有署名和历史信息要求。
- Claim: - 中文战术主题旧链接 404；保留英文源文件。
- Claim: - Stack Exchange 匿名 API 原脚本在第 26 页返回 400；qa_continue.py 使用时间窗口继续，遇到配额或错误需等待配额恢复并从日志最后的 last 值运行 `python qa_continue.py --output raw --fromdate 时间戳`，重叠数据按 ID 去重。脚本依赖 requests；长期抓取请遵守对方 backoff 和配额。当前未覆盖最新全部内容。
- Claim: - Lichess 题库 zstd 完整性校验通过；解压后 6,217,719 行，含表头，因此题目为 6,217,718 条。压缩文件 SHA-256：`5ca83388981ff2f480ebc2e18f532bef820ec89312ec0583cd5c19a9d52ef12a`。
- Claim: - 原始下载脚本已修复失效的中文链接处理、Praxis 获取方式及部分文件校验；其全站分页、完整授权追踪和断点续采仍不完善，尚不能保证一键获取所有数据源。

| Source | Report claim | Observed | Consistent |
|---|---:|---:|---|
| ECO | 3865 | 3865 | True |
| Stack Exchange questions | 7498 | 7498 | True |
| Stack Exchange answers | 19030 | 19030 | True |
| Praxis R0/train | 7057 | 7057 | True |
| Praxis R0/validation | 1121 | 1121 | True |
| Praxis R1/train | 7057 | 7057 | True |
| Praxis R1/validation | 1121 | 1121 | True |
| Praxis R2/train | 7057 | 7057 | True |
| Praxis R2/validation | 1121 | 1121 | True |
| Praxis R3/train | 7057 | 7057 | True |
| Praxis R3/validation | 1121 | 1121 | True |
| Wiki zh.wikipedia.org | 2 | 2 | True |
| Wiki en.wikibooks.org | 126 | 126 | True |
| Wiki en.wikipedia.org | 40 | 40 | True |
| Book archive packages | 4 named works plus one alternate Chess Fundamentals package | 5 | True |
| Book ZIP integrity checks | all book ZIPs checked | n/a | True |
| Annotated PGN files | 73 | 73 | True |
| Annotated games | 142 | 142 | True |
| Mainline comments | 480 | 480 | True |
| PGN parse errors | 0 | 0 | True |
| Lichess tactical puzzles | 6217718 | 0 | False |

## QA Attribution Gaps

- Questions: {"author": 0, "creation_time": 0, "license": 588, "original_link": 0}
  Duplicate ID rows: 2; IDs with conflicting content: 0.
- Answers: {"author": 0, "creation_time": 0, "license": 0, "original_link": 19034}
  Duplicate ID rows: 4; IDs with conflicting content: 0.

## Books and Nested Archives

Book packages: 5; body files: 9; image files: 234; other attachments: 23.
Books are counted as archive packages, not distinct complete works. Per-package body/images/license evidence is in `audit.json`.

| Book package | Body files | Images | Figure-named images | Other attachments | Diagram check |
|---|---:|---:|---:|---:|---|
| `raw/books/Chess-Fundamentals_33870.zip` | 3 | 152 | 150 | 5 | html_image_references_resolve_semantics_unchecked |
| `raw/books/Chess-History-and-Reminiscences_4902.zip` | 1 | 1 | 0 | 5 | needs_review_text_mentions_diagrams_without_verified_links |
| `raw/books/Chess-Strategy_5614.zip` | 1 | 1 | 0 | 5 | needs_review_text_mentions_diagrams_without_verified_links |
| `raw/books/Chess_Fundamentals.zip` | 2 | 1 | 0 | 3 | needs_review_no_body_diagram_links_verified |
| `raw/books/The-Blue-Book-of-Chess--13-Teaching-the-Rudiments-of-the-Game-and-Giving-an-Analysis-of-All-t__16377.zip` | 2 | 79 | 0 | 5 | html_image_references_resolve_semantics_unchecked |

| Nested ZIP | Members | Expanded bytes | Status | Unsafe paths | CRC failure |
|---|---:|---:|---|---:|---|
| `raw/commentary/ChessCommentaryGeneration.zip` | 138 | 2613417 | ok | 0 | None |
| `raw/commentary/egor-tensin-chess-games.zip` | 79 | 191161 | ok | 0 | None |
| `raw/books/Chess-History-and-Reminiscences_4902.zip` | 7 | 450592 | ok | 0 | None |
| `raw/books/The-Blue-Book-of-Chess--13-Teaching-the-Rudiments-of-the-Game-and-Giving-an-Analysis-of-All-t__16377.zip` | 86 | 2067674 | ok | 0 | None |
| `raw/books/Chess-Strategy_5614.zip` | 7 | 613503 | ok | 0 | None |
| `raw/books/Chess-Fundamentals_33870.zip` | 160 | 15480785 | ok | 0 | None |
| `raw/books/Chess_Fundamentals.zip` | 6 | 3430998 | ok | 0 | None |

Nested ZIPs are inspected in memory and never extracted to disk. Path traversal names are reported; this repository's code ZIP is not its associated paper dataset.

## Findings

- `manifest_success_but_missing_file`: {"group": "puzzles", "kind": "manifest_success_but_missing_file", "path": "raw/puzzles/lichess_db_puzzle.csv.zst", "status": "ok"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/books/33870.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/155527.json"}
- `manifest_repeated_path`: {"entries": 3, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/148540.json"}
- `manifest_repeated_path`: {"entries": 4, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/39959.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/158981.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/157983.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/155530.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/37500.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/106822.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/127222.json"}
- `manifest_repeated_path`: {"entries": 4, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/127229.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/37503.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/36279.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/157994.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/158034.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/150673.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/157362.json"}
- `manifest_repeated_path`: {"entries": 3, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/146059.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/51351.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/155529.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/148557.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/157465.json"}
- `manifest_repeated_path`: {"entries": 3, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/109474.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/137179.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/37073.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/172503.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/37385.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/110619.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/37080.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/36461.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/37509.json"}
- `manifest_repeated_path`: {"entries": 4, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/143403.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/157471.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/106083.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/81317.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/38304.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/104536.json"}
- `manifest_repeated_path`: {"entries": 2, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/157405.json"}
- `manifest_repeated_path`: {"entries": 3, "kind": "manifest_repeated_path", "path": "raw/wiki/en.wikibooks.org/85186.json"}
- `collection_report_mismatch`: {"detail": "Report states puzzle data was downloaded; ZIP has no puzzle payload.", "kind": "collection_report_mismatch", "source": "tactical puzzles"}
- `report_claim_comparison`: {"consistent": false, "kind": "report_claim_comparison", "observed": 0, "observed_unit": "files", "reported": 6217718, "source": "Lichess tactical puzzles"}

## Manifest Events

Recorded events: 366; status counts: `{"complete": 1, "failed": 4, "ok": 361}`.
Repeated paths are repeated collector events and do not by themselves prove duplicate content; source-record duplication is counted separately by dataset IDs.

Failed collector events:
- `praxis` `chess_kb_result/raw/praxis`: Using SOCKS proxy, but the 'socksio' package is not installed. Make sure to install httpx using `pip install httpx[socks]`.
- `themes` `chess_kb_result/raw/themes/zh-CN.xml`: 404 Client Error: Not Found for url: https://raw.githubusercontent.com/lichess-org/lila/master/translation/zh-CN/puzzleTheme.xml
- `themes` `chess_kb_result/raw/themes/zh-TW.xml`: 404 Client Error: Not Found for url: https://raw.githubusercontent.com/lichess-org/lila/master/translation/zh-TW/puzzleTheme.xml
- `qa` `chess_kb_result/raw/qa`: 400 Client Error: Bad Request for url: https://api.stackexchange.com/2.3/questions?site=chess&pagesize=100&page=26&order=asc&sort=creation&filter=withbody

## Import Recommendations

- **ECO openings**: directly processable with source metadata retained. TSV rows and legal PGN examples are checked; the source README declares CC0. This is not a legal opinion.
- **Praxis**: process only with ID-based deduplication and attribution. R0-R3 represent shared source IDs; upstream metadata declares CC BY 4.0. Preserve the upstream README and manifest.
- **Wikipedia/Wikibooks**: needs attribution and revision metadata. Page/revision author, time, source link or license fields are missing; topic relevance is not audited.
- **Stack Exchange**: needs per-post metadata completion. Deduplicate by question_id/answer_id and preserve author, permalink, creation time and content_license; missing fields are listed.
- **Books**: needs edition, license and diagram review. Body, images and attachments vary by package; text-only editions can omit diagrams. No reuse permission is inferred.
- **Annotated games**: needs provenance and content-license review. PGN repository can be inspected; code repository contents are not treated as the paper's commentary dataset.
- **Tactical puzzles**: not processable from this ZIP. The report mentions millions of records, but the puzzle payload is absent from the actual archive.

Missing or ambiguous source/license metadata remains `missing`/`needs_review`; this audit makes no rights determination.

## Structured Format Checks

Files checked: 494; valid: 494; invalid: 0; scope: full.
PGN/FEN validity details and line-level errors are in `audit.json`.

## File Inventory

| Path | Type | Size bytes | Source | Data provenance | License state |
|---|---|---:|---|---|---|
| `wiki.log` | Log | 14 | Other | missing | missing |
| `数据采集报告.md` | Markdown | 6493 | Other | missing | missing |
| `praxis2.log` | Log | 1834 | Other | missing | missing |
| `make_report.py` | Python | 6482 | Other | missing | missing |
| `chess_kb_downloader.py` | Python | 12550 | Other | missing | missing |
| `run.log` | Log | 1684 | Other | missing | missing |
| `praxis.log` | Log | 250 | Other | missing | missing |
| `qa_continue.py` | Python | 1995 | Other | missing | missing |
| `commentary.log` | Log | 180 | Other | missing | missing |
| `qa.log` | Log | 273 | Other | missing | missing |
| `qa_continue.log` | Log | 4102 | Other | missing | missing |
| `books.log` | Log | 15 | Other | missing | missing |
| `puzzles.log` | Log | 170 | Other | missing | missing |
| `raw/manifest.jsonl` | JSONL | 138252 | Other | missing | missing |
| `raw/commentary/ChessCommentaryGeneration.zip` | ZIP | 633556 | Annotated games | commentary:https://github.com/harsh19/ChessCommentaryGeneration/archive/refs/heads/master.zip | source_declared |
| `raw/commentary/egor-tensin-chess-games.zip` | ZIP | 110859 | Annotated games | missing | missing |
| `raw/openings/c.tsv` | TSV | 132304 | ECO | openings:https://raw.githubusercontent.com/lichess-org/chess-openings/master/c.tsv | source_declared |
| `raw/openings/README.md` | Markdown | 2769 | ECO | openings:https://raw.githubusercontent.com/lichess-org/chess-openings/master/README.md | source_declared |
| `raw/openings/a.tsv` | TSV | 67257 | ECO | openings:https://raw.githubusercontent.com/lichess-org/chess-openings/master/a.tsv | source_declared |
| `raw/openings/d.tsv` | TSV | 73318 | ECO | openings:https://raw.githubusercontent.com/lichess-org/chess-openings/master/d.tsv | source_declared |
| `raw/openings/e.tsv` | TSV | 44061 | ECO | openings:https://raw.githubusercontent.com/lichess-org/chess-openings/master/e.tsv | source_declared |
| `raw/openings/b.tsv` | TSV | 78137 | ECO | openings:https://raw.githubusercontent.com/lichess-org/chess-openings/master/b.tsv | source_declared |
| `raw/themes/source.xml` | XML | 13902 | Puzzle themes | themes:https://raw.githubusercontent.com/lichess-org/lila/master/translation/source/puzzleTheme.xml | needs_review |
| `raw/books/Chess-History-and-Reminiscences_4902.zip` | ZIP | 182306 | Books | missing | missing |
| `raw/books/The-Blue-Book-of-Chess--13-Teaching-the-Rudiments-of-the-Game-and-Giving-an-Analysis-of-All-t__16377.zip` | ZIP | 635380 | Books | missing | missing |
| `raw/books/Chess-Strategy_5614.zip` | ZIP | 170603 | Books | missing | missing |
| `raw/books/Chess-Fundamentals_33870.zip` | ZIP | 14526085 | Books | missing | missing |
| `raw/books/33870.json` | JSON | 2155 | Books | books:https://gutendex.com/books/?topic=chess; books:https://gutendex.com/books/?topic=chess | source_declared |
| `raw/books/Chess_Fundamentals.zip` | ZIP | 3215762 | Books | missing | missing |
| `raw/wiki/zh.wikipedia.org/7573.json` | JSON | 30891 | Wiki | wiki:https://zh.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/zh.wikipedia.org/1097775.json` | JSON | 9445 | Wiki | wiki:https://zh.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/36461.json` | JSON | 3024 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/146059.json` | JSON | 5828 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/37503.json` | JSON | 7701 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/157967.json` | JSON | 2722 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/51649.json` | JSON | 14024 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/104536.json` | JSON | 6752 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/148546.json` | JSON | 4195 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/26901.json` | JSON | 33857 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/157465.json` | JSON | 2119 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/38635.json` | JSON | 2625 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/53615.json` | JSON | 6787 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/124500.json` | JSON | 3262 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/148480.json` | JSON | 2351 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/37518.json` | JSON | 5523 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/37385.json` | JSON | 1935 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/157994.json` | JSON | 2745 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/39959.json` | JSON | 5055 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/158119.json` | JSON | 2525 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/163744.json` | JSON | 96285 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/247289.json` | JSON | 5256 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/154184.json` | JSON | 2332 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/189105.json` | JSON | 2302 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/106822.json` | JSON | 2946 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/157405.json` | JSON | 3996 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/26908.json` | JSON | 35290 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/157364.json` | JSON | 4085 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/127229.json` | JSON | 2755 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/37508.json` | JSON | 3391 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/31335.json` | JSON | 1377 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/158981.json` | JSON | 2386 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/158964.json` | JSON | 6083 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/102137.json` | JSON | 6066 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/157471.json` | JSON | 5426 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/155530.json` | JSON | 5281 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/164205.json` | JSON | 101777 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/247463.json` | JSON | 5441 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/36460.json` | JSON | 9112 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/127222.json` | JSON | 6105 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/155527.json` | JSON | 2040 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/153250.json` | JSON | 71825 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/164145.json` | JSON | 1388 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/81314.json` | JSON | 9214 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/37073.json` | JSON | 5475 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/37525.json` | JSON | 6406 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/148415.json` | JSON | 2822 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/141636.json` | JSON | 7628 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/138083.json` | JSON | 3467 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/85186.json` | JSON | 5433 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/447723.json` | JSON | 2069 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/158034.json` | JSON | 2548 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/483154.json` | JSON | 961 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/106072.json` | JSON | 4178 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/37500.json` | JSON | 4839 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/37368.json` | JSON | 3003 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/155529.json` | JSON | 2347 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/130367.json` | JSON | 17544 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/154232.json` | JSON | 6626 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/247459.json` | JSON | 9519 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/479537.json` | JSON | 5496 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/150673.json` | JSON | 3939 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/50909.json` | JSON | 5458 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/36765.json` | JSON | 5880 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/476184.json` | JSON | 5525 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/172267.json` | JSON | 2417 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/109474.json` | JSON | 2551 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/26898.json` | JSON | 12552 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/36274.json` | JSON | 19246 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/121780.json` | JSON | 18750 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/433452.json` | JSON | 2874 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/143403.json` | JSON | 5515 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/36279.json` | JSON | 9166 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/106083.json` | JSON | 1797 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/4255.json` | JSON | 2788 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/36954.json` | JSON | 5655 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/36277.json` | JSON | 21308 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/168437.json` | JSON | 87444 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/151046.json` | JSON | 2305 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/110619.json` | JSON | 6712 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/37080.json` | JSON | 3675 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/393110.json` | JSON | 3429 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/37499.json` | JSON | 9320 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/433456.json` | JSON | 960 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/81317.json` | JSON | 10123 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/163762.json` | JSON | 95493 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/37509.json` | JSON | 6043 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/129747.json` | JSON | 4554 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/39233.json` | JSON | 65895 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/38304.json` | JSON | 8914 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/247458.json` | JSON | 2566 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/157386.json` | JSON | 2537 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/137931.json` | JSON | 2074 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/148557.json` | JSON | 3273 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/37512.json` | JSON | 3827 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/39884.json` | JSON | 2643 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/393092.json` | JSON | 2469 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/252666.json` | JSON | 2484 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/476457.json` | JSON | 5999 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/424782.json` | JSON | 1715 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/137179.json` | JSON | 3128 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/205389.json` | JSON | 25553 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/39703.json` | JSON | 4534 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/37511.json` | JSON | 3205 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/37510.json` | JSON | 2908 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/26899.json` | JSON | 18603 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/465365.json` | JSON | 1935 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/172503.json` | JSON | 2215 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/26900.json` | JSON | 21084 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/148540.json` | JSON | 1404 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/185890.json` | JSON | 2229 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/158282.json` | JSON | 8498 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/136943.json` | JSON | 2128 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/433453.json` | JSON | 4603 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/37420.json` | JSON | 2266 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/157983.json` | JSON | 2879 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/483063.json` | JSON | 6979 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/37687.json` | JSON | 7604 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/273011.json` | JSON | 2387 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/407886.json` | JSON | 3317 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/157362.json` | JSON | 2086 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/414533.json` | JSON | 6097 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/101915.json` | JSON | 7960 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/246743.json` | JSON | 4273 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/157402.json` | JSON | 3253 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/36763.json` | JSON | 8819 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/51351.json` | JSON | 7458 | Wiki | wiki:https://en.wikibooks.org/w/api.php; wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikibooks.org/155541.json` | JSON | 5609 | Wiki | wiki:https://en.wikibooks.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/17070343.json` | JSON | 7910 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/82520006.json` | JSON | 4770 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/68402.json` | JSON | 41111 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/18902902.json` | JSON | 12430 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/40056558.json` | JSON | 4113 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/19741069.json` | JSON | 8440 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/701970.json` | JSON | 14808 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/19726795.json` | JSON | 9425 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/150131.json` | JSON | 70603 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/19637825.json` | JSON | 15257 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/28887813.json` | JSON | 6069 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/19637682.json` | JSON | 12042 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/64401508.json` | JSON | 4926 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/17107808.json` | JSON | 7587 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/84940267.json` | JSON | 9480 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/14721436.json` | JSON | 55208 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/40063222.json` | JSON | 3704 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/20259867.json` | JSON | 7148 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/40063781.json` | JSON | 4336 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/22019863.json` | JSON | 5518 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/20066429.json` | JSON | 10180 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/3557576.json` | JSON | 33271 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/15652953.json` | JSON | 7634 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/19760667.json` | JSON | 9247 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/21902687.json` | JSON | 5273 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/40081097.json` | JSON | 5227 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/47375.json` | JSON | 31285 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/22003936.json` | JSON | 7938 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/18401815.json` | JSON | 10163 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/5134.json` | JSON | 179991 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/25577992.json` | JSON | 9165 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/18703187.json` | JSON | 10030 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/19449926.json` | JSON | 12186 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/31096384.json` | JSON | 69721 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/81244380.json` | JSON | 74197 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/47181296.json` | JSON | 3658 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/150643.json` | JSON | 273913 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/18532516.json` | JSON | 13184 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/18473975.json` | JSON | 9790 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/wiki/en.wikipedia.org/19717084.json` | JSON | 11462 | Wiki | wiki:https://en.wikipedia.org/w/api.php | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/manifest.json` | JSON | 5791 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/manifest.json | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/README.md` | Markdown | 11263 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/README.md | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/.gitattributes` | Unknown | 2788 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/.gitattributes | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/verifier/verifier_test_vectors.jsonl.gz` | GZIP | 309027 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/verifier/verifier_test_vectors.jsonl.gz | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/results/verified.jsonl` | JSONL | 3738089 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/results/verified.jsonl | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/results/outputs.jsonl` | JSONL | 4214760 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/results/outputs.jsonl | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/results/public_test_v1.md` | Markdown | 1131 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/results/public_test_v1.md | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/results/public_test_v1.json` | JSON | 7347 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/results/public_test_v1.json | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/schema/graph_schema.json` | JSON | 8783 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/schema/graph_schema.json | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/schema/answer_schema.json` | JSON | 1769 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/schema/answer_schema.json | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/data/R3/validation.jsonl` | JSONL | 3013408 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/data/R3/validation.jsonl | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/data/R3/train.jsonl` | JSONL | 20124697 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/data/R3/train.jsonl | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/data/R1/validation.jsonl` | JSONL | 2050642 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/data/R1/validation.jsonl | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/data/R1/train.jsonl` | JSONL | 14028897 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/data/R1/train.jsonl | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/data/test/test.jsonl` | JSONL | 9055327 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/data/test/test.jsonl | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/data/R2/validation.jsonl` | JSONL | 2252954 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/data/R2/validation.jsonl | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/data/R2/train.jsonl` | JSONL | 15319547 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/data/R2/train.jsonl | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/data/R0/validation.jsonl` | JSONL | 1878011 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/data/R0/validation.jsonl | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/data/R0/train.jsonl` | JSONL | 12939684 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/data/R0/train.jsonl | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/data/graphs/validation.jsonl` | JSONL | 3491956 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/data/graphs/validation.jsonl | source_declared |
| `raw/praxis/praxis-chess-evidence-graphs/data/graphs/train.jsonl` | JSONL | 22072838 | Praxis | praxis:https://huggingface.co/datasets/praxis-chess/praxis-chess-evidence-graphs/resolve/main/data/graphs/train.jsonl | source_declared |
| `raw/qa/questions/25.json` | JSON | 144527 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/4.json` | JSON | 167176 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/11.json` | JSON | 161280 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/9.json` | JSON | 152403 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/17.json` | JSON | 148804 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/24.json` | JSON | 161400 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/7.json` | JSON | 167314 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/2.json` | JSON | 170313 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/12.json` | JSON | 178093 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/20.json` | JSON | 154338 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/8.json` | JSON | 150521 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/22.json` | JSON | 152448 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/19.json` | JSON | 158210 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/16.json` | JSON | 180857 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/5.json` | JSON | 169805 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/13.json` | JSON | 171861 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/18.json` | JSON | 162015 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/14.json` | JSON | 147055 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/21.json` | JSON | 166536 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/6.json` | JSON | 159479 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/1.json` | JSON | 146040 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/3.json` | JSON | 191630 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/23.json` | JSON | 148345 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/15.json` | JSON | 168431 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/questions/10.json` | JSON | 174358 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions | source_declared |
| `raw/qa/answers/14_2.json` | JSON | 169428 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/6404;6407;6416;6420;6424;6429;6434;6435;6442;6443;6446;6451;6452;6460;6461;6464;6468;6472;6474;6478;6483;6486;6491;6496;6498;6501;6508;6513;6514;6516;6518;6519;6522;6525;6526;6531;6541;6543;6548;6550;6551;6554;6555;6562;6563;6565;6566;6567;6574;6577;6581;6585;7585;7588;7594;7596;7599;7601;7604;7607;7611;7612;7619;7623;7632;7634;7637;7648;7653;7654;7655;7657;7662;7665;7668;7670;7675;7679;7680;7683;7687;7690;7700;7705;7707;7712;7715;7721;7723;7725;7728;7730;7733;7735;7740;7742;7747;7750;7751;7757/answers | source_declared |
| `raw/qa/answers/6_4.json` | JSON | 41386 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/2108;2112;2141;2142;2145;2148;2171;2174;2177;2184;2188;2190;2199;2204;2206;2207;2209;2217;2221;2223;2231;2232;2236;2237;2240;2241;2244;2246;2248;2251;2258;2262;2273;2275;2281;2284;2285;2294;2300;2303;2306;2310;2313;2316;2321;2325;2327;2331;2337;2338;2341;2343;2347;2348;2354;2357;2358;2364;2368;2370;2374;2379;2381;2389;2390;2399;2402;2407;2409;2422;2424;2426;2428;2431;2433;2435;2440;2443;2452;2469;2472;2475;2478;2482;2484;2489;2492;2498;2500;2506;2508;2509;2515;2518;2521;2524;2526;2529;2537;2539/answers | source_declared |
| `raw/qa/answers/5_3.json` | JSON | 178700 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/1707;1708;1709;1717;1719;1720;1731;1735;1742;1743;1749;1750;1755;1765;1769;1770;1772;1784;1791;1794;1796;1802;1804;1808;1809;1811;1813;1816;1817;1820;1824;1827;1832;1834;1835;1838;1844;1846;1854;1855;1857;1864;1872;1876;1878;1879;1882;1884;1893;1895;1898;1900;1907;1913;1916;1919;1922;1923;1929;1940;1948;1958;1960;1963;1970;1974;1975;1977;1981;1983;1986;1989;1990;1997;2003;2008;2017;2018;2022;2024;2031;2038;2040;2046;2048;2052;2054;2060;2074;2080;2082;2084;2088;2091;2092;2096;2097;2104;2106;2107/answers | source_declared |
| `raw/qa/answers/20_2.json` | JSON | 157748 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/9538;9544;9546;9547;9554;9557;9558;9561;9565;9569;9572;9573;9581;9588;9592;9614;9617;9619;9620;9625;9632;9637;9638;9650;9652;9657;9658;9659;9663;9670;9671;9679;9684;9689;9690;9698;9705;9706;9707;9711;9713;9729;9732;9737;9746;9750;9751;9758;9763;9767;9772;9779;9782;9783;9791;9794;9801;9804;9811;9814;9815;9820;9822;9825;9826;9828;9833;9834;9836;9838;9847;9849;9852;9858;9861;9863;9864;9870;9872;9876;9881;9883;9885;9888;9891;9895;9897;9901;9903;9906;9907;9919;9923;9925;9927;9928;9938;9939;9941;9942/answers | source_declared |
| `raw/qa/answers/24_1.json` | JSON | 172663 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/13030;13033;13035;13041;13046;13047;13048;13055;13067;13072;13075;13076;13079;13081;13083;13091;13092;13099;13101;13106;13110;13116;13120;13122;13125;13137;13145;13150;13156;13158;13160;13161;13162;13163;13173;13178;13179;13187;13192;13194;13195;13199;13205;13208;13216;13220;13222;13223;13226;13232;13237;13239;13242;13250;13252;13255;13258;13264;13267;13273;13278;13280;13281;13289;13290;13298;13302;13308;13311;13313;13315;13320;13322;13324;13327;13332;13336;13339;13345;13349;13351;13359;13369;13372;13387;13389;13391;13397;13407;13411;13415;13418;13421;13428;13432;13437;13440;13444;13447;13450/answers | source_declared |
| `raw/qa/answers/24_2.json` | JSON | 142906 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/13030;13033;13035;13041;13046;13047;13048;13055;13067;13072;13075;13076;13079;13081;13083;13091;13092;13099;13101;13106;13110;13116;13120;13122;13125;13137;13145;13150;13156;13158;13160;13161;13162;13163;13173;13178;13179;13187;13192;13194;13195;13199;13205;13208;13216;13220;13222;13223;13226;13232;13237;13239;13242;13250;13252;13255;13258;13264;13267;13273;13278;13280;13281;13289;13290;13298;13302;13308;13311;13313;13315;13320;13322;13324;13327;13332;13336;13339;13345;13349;13351;13359;13369;13372;13387;13389;13391;13397;13407;13411;13415;13418;13421;13428;13432;13437;13440;13444;13447;13450/answers | source_declared |
| `raw/qa/answers/9_1.json` | JSON | 194505 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/4416;4418;4422;4424;4427;4431;4434;4447;4452;4455;4460;4463;4465;4467;4472;4475;4477;4479;4482;4485;4490;4492;4498;4500;4508;4514;4517;4520;4527;4531;4539;4543;4545;4546;4553;4555;4561;4564;4565;4570;4573;4576;4578;4580;4582;4586;4588;4596;4598;4603;4606;4609;4611;4618;4627;4633;4638;4639;4642;4649;4652;4653;4663;4665;4671;4675;4679;4681;4684;4687;4694;4695;4702;4706;4708;4719;4724;4733;4743;4749;4763;4770;4772;4774;4776;4787;4793;4800;4803;4804;4807;4809;4811;4814;4820;4821;4827;4830;4832;4836/answers | source_declared |
| `raw/qa/answers/11_2.json` | JSON | 207173 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/5239;5244;5251;5253;5257;5262;5265;5269;5270;5271;5287;5277;5278;5280;5281;5291;5295;5297;5302;5308;5312;5314;5320;5321;5323;5326;5327;5336;5338;5343;5344;5346;5350;5356;5361;5363;5365;5374;5379;5384;5385;5391;5392;5394;5397;5401;5403;5413;5417;5429;5432;5452;5464;5468;5470;5471;5475;5479;5480;5483;5485;5499;5504;5507;5515;5525;5531;5535;5536;5537;5543;5545;5550;5555;5556;5557;5559;5560;5565;5567;5571;5572;5579;5582;5583;5587;5592;5594;5599;5601;5606;5609;5611;5614;5615;5620;5621;5626;5627;5630/answers | source_declared |
| `raw/qa/answers/17_3.json` | JSON | 80007 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/8522;8531;8534;8536;8544;8546;8548;8552;8553;8554;8555;8560;8561;8567;8569;8579;8583;8587;8588;8592;8597;8599;8600;8603;8605;8608;8609;8615;8619;8623;8630;8631;8633;8638;8640;8647;8650;8652;8654;8658;8660;8664;8666;8667;8672;8684;8685;8687;8688;8696;8702;8711;8714;8719;8724;8730;8732;8734;8736;8738;8742;8745;8751;8753;8754;8755;8759;8763;8765;8767;8769;8771;8772;8778;8781;8784;8789;8791;8792;8794;8797;8798;8799;8804;8805;8806;8807;8808;8812;8817;8818;8819;8820;8823;8824;8825;8834;8835;8836;8838/answers | source_declared |
| `raw/qa/answers/24_3.json` | JSON | 147364 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/13030;13033;13035;13041;13046;13047;13048;13055;13067;13072;13075;13076;13079;13081;13083;13091;13092;13099;13101;13106;13110;13116;13120;13122;13125;13137;13145;13150;13156;13158;13160;13161;13162;13163;13173;13178;13179;13187;13192;13194;13195;13199;13205;13208;13216;13220;13222;13223;13226;13232;13237;13239;13242;13250;13252;13255;13258;13264;13267;13273;13278;13280;13281;13289;13290;13298;13302;13308;13311;13313;13315;13320;13322;13324;13327;13332;13336;13339;13345;13349;13351;13359;13369;13372;13387;13389;13391;13397;13407;13411;13415;13418;13421;13428;13432;13437;13440;13444;13447;13450/answers | source_declared |
| `raw/qa/answers/16_2.json` | JSON | 157624 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/8139;8152;8156;8161;8163;8168;8170;8175;8182;8185;8187;8188;8189;8191;8193;8194;8201;8206;8210;8213;8215;8220;8225;8229;8233;8240;8246;8249;8250;8257;8258;8259;8266;8270;8274;8275;8276;8280;8283;8285;8291;8299;8302;8304;8310;8315;8317;8321;8323;8327;8329;8331;8342;8344;8348;8353;8357;8364;8370;8371;8374;8375;8384;8387;8388;8390;8391;8395;8400;8402;8410;8419;8423;8424;8428;8429;8432;8436;8443;8444;8449;8452;8455;8456;8462;8466;8470;8472;8481;8484;8485;8490;8492;8494;8496;8500;8502;8505;8511;8518/answers | source_declared |
| `raw/qa/answers/21_2.json` | JSON | 136759 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/9949;9957;9959;9960;9964;9966;10975;10978;10979;10991;10993;10994;10995;11006;11007;11008;11013;11018;11024;11025;11028;11031;11036;11038;11040;11045;11048;11051;11052;11057;11060;11064;11069;11071;11072;11080;11091;11092;11095;11100;11104;11106;11109;11112;11114;11116;11118;11129;11130;11135;11142;11147;11148;11149;11153;11157;11163;11164;11167;11170;11174;11177;11180;11182;11185;11190;11191;11195;11197;11201;12203;12204;12206;12213;12220;12223;12228;12229;12235;12238;12242;12246;12251;12253;12254;12256;12259;12264;12272;12276;12279;12282;12283;12287;12291;12292;12296;12297;12298;12302/answers | source_declared |
| `raw/qa/answers/1_1.json` | JSON | 167295 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/1;4;5;8;9;21;25;27;31;34;39;56;59;71;73;75;76;80;82;84;85;86;89;94;99;101;106;130;132;133;137;162;166;176;178;181;182;188;189;200;206;209;210;216;218;221;222;226;227;229;234;239;246;251;269;270;274;284;285;290;297;302;305;310;322;327;329;336;339;346;347;351;354;359;361;362;366;370;371;372;374;375;376;382;385;386;394;396;397;407;410;413;414;420;421;422;424;427;429;438/answers | source_declared |
| `raw/qa/answers/8_4.json` | JSON | 32815 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/2928;2929;2937;2939;2944;2948;3950;3951;3955;3957;3958;3960;3962;3966;3970;3971;3975;3978;3985;3991;4001;4004;4008;4013;4024;4033;4055;4060;4067;4070;4071;4074;4077;4078;4080;4082;4086;4090;4091;4096;4097;4099;4105;4107;4111;4113;4123;4127;4128;4129;4132;4136;4138;4145;4148;4154;4155;4170;4174;4180;4188;4219;4223;4232;4234;4242;4250;4255;4272;4273;4281;4288;4290;4294;4301;4302;4308;4311;4321;4326;4329;4330;4335;4339;4342;4353;4359;4364;4366;4371;4374;4375;4383;4385;4390;4397;4400;4402;4412;4414/answers | source_declared |
| `raw/qa/answers/25_1.json` | JSON | 150862 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/13452;13459;13462;13468;13471;13476;13477;13480;13485;13489;13492;13494;13495;13501;13502;13504;13509;13517;13519;13522;13530;13534;13535;13536;13542;13550;13553;13556;13559;13560;13562;13566;13572;13574;13582;13590;13592;13593;13605;13606;13607;13609;13617;13620;13625;13627;13638;13641;13642;13643;13644;13646;13647;13648;13651;13652;13657;13663;13669;13676;13677;13679;13682;13692;13696;13697;13698;13701;13710;13712;13719;13724;13728;13730;13733;13735;13738;13744;13748;13752;13756;13759;13762;13766;13772;13777;13779;13783;13784;13785;13786;13789;13793;13797;13799;13805;13806;13809;13811;13816/answers | source_declared |
| `raw/qa/answers/10_3.json` | JSON | 213215 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/4838;4840;4844;4856;4884;4886;4893;4894;4896;4903;4924;4925;4926;4927;4931;4938;4939;4942;4947;4950;4961;4963;4968;4972;4975;4976;4977;4987;4992;4994;4997;5000;5009;5013;5015;5018;5020;5022;5023;5028;5032;5033;5040;5046;5048;5055;5056;5061;5062;5064;5069;5070;5074;5077;5078;5085;5086;5087;5090;5098;5099;5101;5105;5106;5107;5112;5115;5117;5121;5125;5131;5135;5139;5142;5146;5147;5148;5149;5153;5158;5166;5170;5173;5176;5180;5186;5188;5191;5194;5195;5199;5208;5209;5214;5217;5225;5228;5229;5235;5238/answers | source_declared |
| `raw/qa/answers/13_2.json` | JSON | 185482 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/6015;6019;6023;6026;6028;6029;6032;6034;6035;6038;6039;6043;6046;6048;6055;6059;6061;6063;6067;6070;6081;6082;6090;6091;6093;6097;6099;6104;6110;6114;6115;6119;6125;6129;6138;6140;6142;6146;6147;6149;6155;6158;6161;6162;6166;6171;6173;6178;6179;6184;6188;6191;6193;6194;6197;6201;6204;6207;6208;6212;6213;6218;6219;6228;6234;6240;6241;6246;6249;6250;6256;6257;6258;6259;6261;6272;6278;6282;6284;6293;6296;6297;6299;6300;6305;6309;6313;6315;6325;6327;6338;6343;6368;6375;6379;6382;6384;6385;6386;6398/answers | source_declared |
| `raw/qa/answers/3_1.json` | JSON | 189158 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/891;902;909;914;919;926;928;929;940;941;943;944;947;949;954;957;963;969;973;974;977;979;982;984;989;993;997;999;1003;1009;1010;1014;1015;1021;1025;1030;1040;1041;1043;1048;1050;1055;1063;1066;1074;1075;1077;1086;1095;1103;1107;1112;1119;1122;1131;1136;1137;1141;1143;1162;1167;1169;1172;1181;1183;1195;1202;1204;1207;1218;1221;1228;1232;1235;1236;1237;1239;1246;1251;1260;1262;1263;1267;1270;1274;1277;1278;1287;1295;1297;1302;1303;1309;1312;1315;1325;1327;1329;1335;1340/answers | source_declared |
| `raw/qa/answers/10_4.json` | JSON | 50952 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/4838;4840;4844;4856;4884;4886;4893;4894;4896;4903;4924;4925;4926;4927;4931;4938;4939;4942;4947;4950;4961;4963;4968;4972;4975;4976;4977;4987;4992;4994;4997;5000;5009;5013;5015;5018;5020;5022;5023;5028;5032;5033;5040;5046;5048;5055;5056;5061;5062;5064;5069;5070;5074;5077;5078;5085;5086;5087;5090;5098;5099;5101;5105;5106;5107;5112;5115;5117;5121;5125;5131;5135;5139;5142;5146;5147;5148;5149;5153;5158;5166;5170;5173;5176;5180;5186;5188;5191;5194;5195;5199;5208;5209;5214;5217;5225;5228;5229;5235;5238/answers | source_declared |
| `raw/qa/answers/1_2.json` | JSON | 168657 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/1;4;5;8;9;21;25;27;31;34;39;56;59;71;73;75;76;80;82;84;85;86;89;94;99;101;106;130;132;133;137;162;166;176;178;181;182;188;189;200;206;209;210;216;218;221;222;226;227;229;234;239;246;251;269;270;274;284;285;290;297;302;305;310;322;327;329;336;339;346;347;351;354;359;361;362;366;370;371;372;374;375;376;382;385;386;394;396;397;407;410;413;414;420;421;422;424;427;429;438/answers | source_declared |
| `raw/qa/answers/12_2.json` | JSON | 186639 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/5632;5635;5638;5639;5644;5649;5650;5654;5655;5656;5657;5660;5662;5675;5681;5689;5702;5705;5710;5713;5714;5723;5725;5726;5730;5732;5734;5735;5736;5737;5738;5739;5744;5749;5751;5752;5758;5762;5763;5769;5771;5774;5781;5784;5794;5798;5805;5806;5809;5811;5815;5816;5820;5822;5829;5839;5843;5846;5853;5858;5860;5862;5865;5870;5874;5877;5884;5888;5895;5897;5902;5904;5906;5929;5933;5934;5935;5937;5941;5942;5945;5949;5952;5954;5959;5965;5968;5969;5970;5971;5973;5975;5982;5983;5987;5988;5994;6003;6006;6010/answers | source_declared |
| `raw/qa/answers/22_2.json` | JSON | 140548 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/12307;12316;12319;12322;12324;12326;12327;12330;12335;12341;12343;12344;12345;12346;12347;12348;12353;12357;12359;12363;12364;12368;12374;12379;12381;12382;12385;12387;12394;12403;12405;12406;12418;12428;12429;12436;12439;12442;12445;12449;12451;12462;12466;12467;12470;12471;12480;12492;12506;12518;12520;12522;12528;12535;12542;12545;12551;12554;12561;12563;12568;12573;12575;12578;12580;12582;12586;12587;12591;12594;12596;12597;12603;12606;12607;12609;12613;12616;12620;12621;12622;12625;12629;12634;12638;12646;12651;12653;12659;12664;12667;12668;12671;12673;12678;12679;12682;12684;12685;12686/answers | source_declared |
| `raw/qa/answers/10_2.json` | JSON | 195398 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/4838;4840;4844;4856;4884;4886;4893;4894;4896;4903;4924;4925;4926;4927;4931;4938;4939;4942;4947;4950;4961;4963;4968;4972;4975;4976;4977;4987;4992;4994;4997;5000;5009;5013;5015;5018;5020;5022;5023;5028;5032;5033;5040;5046;5048;5055;5056;5061;5062;5064;5069;5070;5074;5077;5078;5085;5086;5087;5090;5098;5099;5101;5105;5106;5107;5112;5115;5117;5121;5125;5131;5135;5139;5142;5146;5147;5148;5149;5153;5158;5166;5170;5173;5176;5180;5186;5188;5191;5194;5195;5199;5208;5209;5214;5217;5225;5228;5229;5235;5238/answers | source_declared |
| `raw/qa/answers/18_2.json` | JSON | 161572 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/8839;8842;8846;8848;8850;8851;8853;8856;8857;8860;8864;8865;8866;8876;8877;8882;8884;8888;8892;8894;8895;8897;8907;8914;8922;8923;8925;8926;8927;8931;8933;8934;8936;8943;8946;8949;8953;8957;8960;8962;8965;8966;8968;8971;8973;8975;8977;8979;8982;8984;8991;8998;9002;9003;9005;9007;9010;9015;9017;9020;9024;9028;9029;9033;9036;9039;9040;9042;9051;9054;9059;9062;9065;9071;9074;9076;9077;9085;9088;9090;9101;9104;9106;9114;9118;9125;9127;9132;9134;9139;9142;9144;9147;9152;9155;9156;9159;9162;9164;9166/answers | source_declared |
| `raw/qa/answers/4_3.json` | JSON | 166527 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/1346;1347;1348;1352;1353;1354;1366;1368;1372;1373;1375;1377;1382;1384;1390;1391;1392;1399;1400;1403;1405;1408;1410;1412;1416;1418;1419;1432;1433;1436;1455;1457;1460;1461;1464;1469;1472;1474;1477;1478;1482;1484;1489;1490;1494;1496;1497;1498;1506;1511;1515;1519;1521;1523;1524;1528;1535;1551;1554;1565;1567;1569;1577;1578;1581;1585;1589;1593;1598;1600;1605;1606;1608;1609;1611;1613;1617;1622;1624;1627;1630;1632;1634;1636;1645;1648;1652;1655;1658;1660;1661;1668;1672;1673;1679;1695;1698;1699;1702;1706/answers | source_declared |
| `raw/qa/answers/5_2.json` | JSON | 148344 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/1707;1708;1709;1717;1719;1720;1731;1735;1742;1743;1749;1750;1755;1765;1769;1770;1772;1784;1791;1794;1796;1802;1804;1808;1809;1811;1813;1816;1817;1820;1824;1827;1832;1834;1835;1838;1844;1846;1854;1855;1857;1864;1872;1876;1878;1879;1882;1884;1893;1895;1898;1900;1907;1913;1916;1919;1922;1923;1929;1940;1948;1958;1960;1963;1970;1974;1975;1977;1981;1983;1986;1989;1990;1997;2003;2008;2017;2018;2022;2024;2031;2038;2040;2046;2048;2052;2054;2060;2074;2080;2082;2084;2088;2091;2092;2096;2097;2104;2106;2107/answers | source_declared |
| `raw/qa/answers/8_2.json` | JSON | 158287 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/2928;2929;2937;2939;2944;2948;3950;3951;3955;3957;3958;3960;3962;3966;3970;3971;3975;3978;3985;3991;4001;4004;4008;4013;4024;4033;4055;4060;4067;4070;4071;4074;4077;4078;4080;4082;4086;4090;4091;4096;4097;4099;4105;4107;4111;4113;4123;4127;4128;4129;4132;4136;4138;4145;4148;4154;4155;4170;4174;4180;4188;4219;4223;4232;4234;4242;4250;4255;4272;4273;4281;4288;4290;4294;4301;4302;4308;4311;4321;4326;4329;4330;4335;4339;4342;4353;4359;4364;4366;4371;4374;4375;4383;4385;4390;4397;4400;4402;4412;4414/answers | source_declared |
| `raw/qa/answers/16_3.json` | JSON | 123632 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/8139;8152;8156;8161;8163;8168;8170;8175;8182;8185;8187;8188;8189;8191;8193;8194;8201;8206;8210;8213;8215;8220;8225;8229;8233;8240;8246;8249;8250;8257;8258;8259;8266;8270;8274;8275;8276;8280;8283;8285;8291;8299;8302;8304;8310;8315;8317;8321;8323;8327;8329;8331;8342;8344;8348;8353;8357;8364;8370;8371;8374;8375;8384;8387;8388;8390;8391;8395;8400;8402;8410;8419;8423;8424;8428;8429;8432;8436;8443;8444;8449;8452;8455;8456;8462;8466;8470;8472;8481;8484;8485;8490;8492;8494;8496;8500;8502;8505;8511;8518/answers | source_declared |
| `raw/qa/answers/19_1.json` | JSON | 145024 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/9170;9171;9173;9178;9184;9185;9186;9188;9191;9192;9196;9197;9205;9208;9209;9212;9215;9216;9219;9221;9226;9229;9234;9236;9237;9250;9256;9263;9264;9268;9270;9272;9277;9279;9284;9286;9294;9295;9306;9307;9309;9312;9314;9317;9318;9321;9323;9325;9327;9331;9335;9336;9353;9354;9357;9365;9371;9373;9375;9376;9382;9384;9388;9389;9401;9405;9406;9409;9412;9433;9435;9438;9445;9446;9448;9450;9452;9458;9461;9462;9464;9466;9468;9470;9478;9479;9482;9485;9494;9496;9499;9503;9511;9514;9520;9521;9523;9525;9528;9536/answers | source_declared |
| `raw/qa/answers/10_1.json` | JSON | 178740 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/4838;4840;4844;4856;4884;4886;4893;4894;4896;4903;4924;4925;4926;4927;4931;4938;4939;4942;4947;4950;4961;4963;4968;4972;4975;4976;4977;4987;4992;4994;4997;5000;5009;5013;5015;5018;5020;5022;5023;5028;5032;5033;5040;5046;5048;5055;5056;5061;5062;5064;5069;5070;5074;5077;5078;5085;5086;5087;5090;5098;5099;5101;5105;5106;5107;5112;5115;5117;5121;5125;5131;5135;5139;5142;5146;5147;5148;5149;5153;5158;5166;5170;5173;5176;5180;5186;5188;5191;5194;5195;5199;5208;5209;5214;5217;5225;5228;5229;5235;5238/answers | source_declared |
| `raw/qa/answers/11_1.json` | JSON | 174577 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/5239;5244;5251;5253;5257;5262;5265;5269;5270;5271;5287;5277;5278;5280;5281;5291;5295;5297;5302;5308;5312;5314;5320;5321;5323;5326;5327;5336;5338;5343;5344;5346;5350;5356;5361;5363;5365;5374;5379;5384;5385;5391;5392;5394;5397;5401;5403;5413;5417;5429;5432;5452;5464;5468;5470;5471;5475;5479;5480;5483;5485;5499;5504;5507;5515;5525;5531;5535;5536;5537;5543;5545;5550;5555;5556;5557;5559;5560;5565;5567;5571;5572;5579;5582;5583;5587;5592;5594;5599;5601;5606;5609;5611;5614;5615;5620;5621;5626;5627;5630/answers | source_declared |
| `raw/qa/answers/2_3.json` | JSON | 170031 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/441;442;450;452;457;464;468;471;474;478;480;484;485;486;487;494;496;497;504;506;509;510;518;519;522;523;531;535;541;545;548;549;552;571;573;576;583;588;590;593;595;599;607;615;619;650;659;662;663;670;676;677;679;686;687;690;693;694;697;698;700;701;702;710;711;720;725;728;729;730;734;740;742;749;754;758;769;771;777;778;808;811;816;817;822;823;824;829;845;848;853;858;863;872;874;875;883;885;888;889/answers | source_declared |
| `raw/qa/answers/8_3.json` | JSON | 145610 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/2928;2929;2937;2939;2944;2948;3950;3951;3955;3957;3958;3960;3962;3966;3970;3971;3975;3978;3985;3991;4001;4004;4008;4013;4024;4033;4055;4060;4067;4070;4071;4074;4077;4078;4080;4082;4086;4090;4091;4096;4097;4099;4105;4107;4111;4113;4123;4127;4128;4129;4132;4136;4138;4145;4148;4154;4155;4170;4174;4180;4188;4219;4223;4232;4234;4242;4250;4255;4272;4273;4281;4288;4290;4294;4301;4302;4308;4311;4321;4326;4329;4330;4335;4339;4342;4353;4359;4364;4366;4371;4374;4375;4383;4385;4390;4397;4400;4402;4412;4414/answers | source_declared |
| `raw/qa/answers/13_1.json` | JSON | 176339 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/6015;6019;6023;6026;6028;6029;6032;6034;6035;6038;6039;6043;6046;6048;6055;6059;6061;6063;6067;6070;6081;6082;6090;6091;6093;6097;6099;6104;6110;6114;6115;6119;6125;6129;6138;6140;6142;6146;6147;6149;6155;6158;6161;6162;6166;6171;6173;6178;6179;6184;6188;6191;6193;6194;6197;6201;6204;6207;6208;6212;6213;6218;6219;6228;6234;6240;6241;6246;6249;6250;6256;6257;6258;6259;6261;6272;6278;6282;6284;6293;6296;6297;6299;6300;6305;6309;6313;6315;6325;6327;6338;6343;6368;6375;6379;6382;6384;6385;6386;6398/answers | source_declared |
| `raw/qa/answers/12_3.json` | JSON | 144549 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/5632;5635;5638;5639;5644;5649;5650;5654;5655;5656;5657;5660;5662;5675;5681;5689;5702;5705;5710;5713;5714;5723;5725;5726;5730;5732;5734;5735;5736;5737;5738;5739;5744;5749;5751;5752;5758;5762;5763;5769;5771;5774;5781;5784;5794;5798;5805;5806;5809;5811;5815;5816;5820;5822;5829;5839;5843;5846;5853;5858;5860;5862;5865;5870;5874;5877;5884;5888;5895;5897;5902;5904;5906;5929;5933;5934;5935;5937;5941;5942;5945;5949;5952;5954;5959;5965;5968;5969;5970;5971;5973;5975;5982;5983;5987;5988;5994;6003;6006;6010/answers | source_declared |
| `raw/qa/answers/6_1.json` | JSON | 173554 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/2108;2112;2141;2142;2145;2148;2171;2174;2177;2184;2188;2190;2199;2204;2206;2207;2209;2217;2221;2223;2231;2232;2236;2237;2240;2241;2244;2246;2248;2251;2258;2262;2273;2275;2281;2284;2285;2294;2300;2303;2306;2310;2313;2316;2321;2325;2327;2331;2337;2338;2341;2343;2347;2348;2354;2357;2358;2364;2368;2370;2374;2379;2381;2389;2390;2399;2402;2407;2409;2422;2424;2426;2428;2431;2433;2435;2440;2443;2452;2469;2472;2475;2478;2482;2484;2489;2492;2498;2500;2506;2508;2509;2515;2518;2521;2524;2526;2529;2537;2539/answers | source_declared |
| `raw/qa/answers/25_3.json` | JSON | 69479 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/13452;13459;13462;13468;13471;13476;13477;13480;13485;13489;13492;13494;13495;13501;13502;13504;13509;13517;13519;13522;13530;13534;13535;13536;13542;13550;13553;13556;13559;13560;13562;13566;13572;13574;13582;13590;13592;13593;13605;13606;13607;13609;13617;13620;13625;13627;13638;13641;13642;13643;13644;13646;13647;13648;13651;13652;13657;13663;13669;13676;13677;13679;13682;13692;13696;13697;13698;13701;13710;13712;13719;13724;13728;13730;13733;13735;13738;13744;13748;13752;13756;13759;13762;13766;13772;13777;13779;13783;13784;13785;13786;13789;13793;13797;13799;13805;13806;13809;13811;13816/answers | source_declared |
| `raw/qa/answers/4_1.json` | JSON | 191655 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/1346;1347;1348;1352;1353;1354;1366;1368;1372;1373;1375;1377;1382;1384;1390;1391;1392;1399;1400;1403;1405;1408;1410;1412;1416;1418;1419;1432;1433;1436;1455;1457;1460;1461;1464;1469;1472;1474;1477;1478;1482;1484;1489;1490;1494;1496;1497;1498;1506;1511;1515;1519;1521;1523;1524;1528;1535;1551;1554;1565;1567;1569;1577;1578;1581;1585;1589;1593;1598;1600;1605;1606;1608;1609;1611;1613;1617;1622;1624;1627;1630;1632;1634;1636;1645;1648;1652;1655;1658;1660;1661;1668;1672;1673;1679;1695;1698;1699;1702;1706/answers | source_declared |
| `raw/qa/answers/21_3.json` | JSON | 107622 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/9949;9957;9959;9960;9964;9966;10975;10978;10979;10991;10993;10994;10995;11006;11007;11008;11013;11018;11024;11025;11028;11031;11036;11038;11040;11045;11048;11051;11052;11057;11060;11064;11069;11071;11072;11080;11091;11092;11095;11100;11104;11106;11109;11112;11114;11116;11118;11129;11130;11135;11142;11147;11148;11149;11153;11157;11163;11164;11167;11170;11174;11177;11180;11182;11185;11190;11191;11195;11197;11201;12203;12204;12206;12213;12220;12223;12228;12229;12235;12238;12242;12246;12251;12253;12254;12256;12259;12264;12272;12276;12279;12282;12283;12287;12291;12292;12296;12297;12298;12302/answers | source_declared |
| `raw/qa/answers/8_1.json` | JSON | 154898 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/2928;2929;2937;2939;2944;2948;3950;3951;3955;3957;3958;3960;3962;3966;3970;3971;3975;3978;3985;3991;4001;4004;4008;4013;4024;4033;4055;4060;4067;4070;4071;4074;4077;4078;4080;4082;4086;4090;4091;4096;4097;4099;4105;4107;4111;4113;4123;4127;4128;4129;4132;4136;4138;4145;4148;4154;4155;4170;4174;4180;4188;4219;4223;4232;4234;4242;4250;4255;4272;4273;4281;4288;4290;4294;4301;4302;4308;4311;4321;4326;4329;4330;4335;4339;4342;4353;4359;4364;4366;4371;4374;4375;4383;4385;4390;4397;4400;4402;4412;4414/answers | source_declared |
| `raw/qa/answers/7_3.json` | JSON | 157835 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/2542;2547;2550;2555;2558;2560;2565;2568;2569;2572;2577;2584;2590;2593;2594;2596;2600;2607;2615;2620;2623;2634;2641;2642;2643;2650;2652;2653;2660;2662;2668;2671;2677;2682;2685;2687;2695;2696;2698;2700;2703;2708;2711;2716;2724;2727;2729;2732;2739;2743;2747;2749;2752;2756;2758;2760;2761;2771;2777;2778;2783;2787;2793;2796;2801;2806;2810;2812;2815;2817;2818;2820;2823;2826;2828;2831;2834;2835;2836;2839;2845;2848;2856;2857;2860;2865;2868;2872;2880;2882;2886;2889;2893;2895;2901;2903;2909;2911;2920;2926/answers | source_declared |
| `raw/qa/answers/2_5.json` | JSON | 72988 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/441;442;450;452;457;464;468;471;474;478;480;484;485;486;487;494;496;497;504;506;509;510;518;519;522;523;531;535;541;545;548;549;552;571;573;576;583;588;590;593;595;599;607;615;619;650;659;662;663;670;676;677;679;686;687;690;693;694;697;698;700;701;702;710;711;720;725;728;729;730;734;740;742;749;754;758;769;771;777;778;808;811;816;817;822;823;824;829;845;848;853;858;863;872;874;875;883;885;888;889/answers | source_declared |
| `raw/qa/answers/20_4.json` | JSON | 21256 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/9538;9544;9546;9547;9554;9557;9558;9561;9565;9569;9572;9573;9581;9588;9592;9614;9617;9619;9620;9625;9632;9637;9638;9650;9652;9657;9658;9659;9663;9670;9671;9679;9684;9689;9690;9698;9705;9706;9707;9711;9713;9729;9732;9737;9746;9750;9751;9758;9763;9767;9772;9779;9782;9783;9791;9794;9801;9804;9811;9814;9815;9820;9822;9825;9826;9828;9833;9834;9836;9838;9847;9849;9852;9858;9861;9863;9864;9870;9872;9876;9881;9883;9885;9888;9891;9895;9897;9901;9903;9906;9907;9919;9923;9925;9927;9928;9938;9939;9941;9942/answers | source_declared |
| `raw/qa/answers/1_4.json` | JSON | 137204 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/1;4;5;8;9;21;25;27;31;34;39;56;59;71;73;75;76;80;82;84;85;86;89;94;99;101;106;130;132;133;137;162;166;176;178;181;182;188;189;200;206;209;210;216;218;221;222;226;227;229;234;239;246;251;269;270;274;284;285;290;297;302;305;310;322;327;329;336;339;346;347;351;354;359;361;362;366;370;371;372;374;375;376;382;385;386;394;396;397;407;410;413;414;420;421;422;424;427;429;438/answers | source_declared |
| `raw/qa/answers/7_1.json` | JSON | 173333 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/2542;2547;2550;2555;2558;2560;2565;2568;2569;2572;2577;2584;2590;2593;2594;2596;2600;2607;2615;2620;2623;2634;2641;2642;2643;2650;2652;2653;2660;2662;2668;2671;2677;2682;2685;2687;2695;2696;2698;2700;2703;2708;2711;2716;2724;2727;2729;2732;2739;2743;2747;2749;2752;2756;2758;2760;2761;2771;2777;2778;2783;2787;2793;2796;2801;2806;2810;2812;2815;2817;2818;2820;2823;2826;2828;2831;2834;2835;2836;2839;2845;2848;2856;2857;2860;2865;2868;2872;2880;2882;2886;2889;2893;2895;2901;2903;2909;2911;2920;2926/answers | source_declared |
| `raw/qa/answers/20_3.json` | JSON | 158871 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/9538;9544;9546;9547;9554;9557;9558;9561;9565;9569;9572;9573;9581;9588;9592;9614;9617;9619;9620;9625;9632;9637;9638;9650;9652;9657;9658;9659;9663;9670;9671;9679;9684;9689;9690;9698;9705;9706;9707;9711;9713;9729;9732;9737;9746;9750;9751;9758;9763;9767;9772;9779;9782;9783;9791;9794;9801;9804;9811;9814;9815;9820;9822;9825;9826;9828;9833;9834;9836;9838;9847;9849;9852;9858;9861;9863;9864;9870;9872;9876;9881;9883;9885;9888;9891;9895;9897;9901;9903;9906;9907;9919;9923;9925;9927;9928;9938;9939;9941;9942/answers | source_declared |
| `raw/qa/answers/3_3.json` | JSON | 187317 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/891;902;909;914;919;926;928;929;940;941;943;944;947;949;954;957;963;969;973;974;977;979;982;984;989;993;997;999;1003;1009;1010;1014;1015;1021;1025;1030;1040;1041;1043;1048;1050;1055;1063;1066;1074;1075;1077;1086;1095;1103;1107;1112;1119;1122;1131;1136;1137;1141;1143;1162;1167;1169;1172;1181;1183;1195;1202;1204;1207;1218;1221;1228;1232;1235;1236;1237;1239;1246;1251;1260;1262;1263;1267;1270;1274;1277;1278;1287;1295;1297;1302;1303;1309;1312;1315;1325;1327;1329;1335;1340/answers | source_declared |
| `raw/qa/answers/19_3.json` | JSON | 109424 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/9170;9171;9173;9178;9184;9185;9186;9188;9191;9192;9196;9197;9205;9208;9209;9212;9215;9216;9219;9221;9226;9229;9234;9236;9237;9250;9256;9263;9264;9268;9270;9272;9277;9279;9284;9286;9294;9295;9306;9307;9309;9312;9314;9317;9318;9321;9323;9325;9327;9331;9335;9336;9353;9354;9357;9365;9371;9373;9375;9376;9382;9384;9388;9389;9401;9405;9406;9409;9412;9433;9435;9438;9445;9446;9448;9450;9452;9458;9461;9462;9464;9466;9468;9470;9478;9479;9482;9485;9494;9496;9499;9503;9511;9514;9520;9521;9523;9525;9528;9536/answers | source_declared |
| `raw/qa/answers/5_4.json` | JSON | 152775 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/1707;1708;1709;1717;1719;1720;1731;1735;1742;1743;1749;1750;1755;1765;1769;1770;1772;1784;1791;1794;1796;1802;1804;1808;1809;1811;1813;1816;1817;1820;1824;1827;1832;1834;1835;1838;1844;1846;1854;1855;1857;1864;1872;1876;1878;1879;1882;1884;1893;1895;1898;1900;1907;1913;1916;1919;1922;1923;1929;1940;1948;1958;1960;1963;1970;1974;1975;1977;1981;1983;1986;1989;1990;1997;2003;2008;2017;2018;2022;2024;2031;2038;2040;2046;2048;2052;2054;2060;2074;2080;2082;2084;2088;2091;2092;2096;2097;2104;2106;2107/answers | source_declared |
| `raw/qa/answers/15_2.json` | JSON | 167856 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/7759;7762;7767;7768;7771;7775;7781;7783;7785;7787;7794;7795;7798;7800;7803;7805;7807;7810;7816;7818;7821;7826;7827;7832;7833;7837;7838;7841;7844;7846;7848;7858;7862;7867;7872;7875;7877;7878;7880;7886;7892;7897;7900;7903;7906;7910;7912;7914;7917;7918;7919;7922;7932;7935;7936;7939;7949;7955;7956;7962;7969;7970;7976;7977;7986;7987;7988;7995;8003;8004;8008;8011;8018;8019;8021;8030;8031;8034;8036;8041;8056;8058;8062;8063;8066;8068;8071;8082;8086;8095;8097;8099;8100;8102;8112;8117;8121;8123;8128;8131/answers | source_declared |
| `raw/qa/answers/21_1.json` | JSON | 169333 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/9949;9957;9959;9960;9964;9966;10975;10978;10979;10991;10993;10994;10995;11006;11007;11008;11013;11018;11024;11025;11028;11031;11036;11038;11040;11045;11048;11051;11052;11057;11060;11064;11069;11071;11072;11080;11091;11092;11095;11100;11104;11106;11109;11112;11114;11116;11118;11129;11130;11135;11142;11147;11148;11149;11153;11157;11163;11164;11167;11170;11174;11177;11180;11182;11185;11190;11191;11195;11197;11201;12203;12204;12206;12213;12220;12223;12228;12229;12235;12238;12242;12246;12251;12253;12254;12256;12259;12264;12272;12276;12279;12282;12283;12287;12291;12292;12296;12297;12298;12302/answers | source_declared |
| `raw/qa/answers/17_1.json` | JSON | 173789 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/8522;8531;8534;8536;8544;8546;8548;8552;8553;8554;8555;8560;8561;8567;8569;8579;8583;8587;8588;8592;8597;8599;8600;8603;8605;8608;8609;8615;8619;8623;8630;8631;8633;8638;8640;8647;8650;8652;8654;8658;8660;8664;8666;8667;8672;8684;8685;8687;8688;8696;8702;8711;8714;8719;8724;8730;8732;8734;8736;8738;8742;8745;8751;8753;8754;8755;8759;8763;8765;8767;8769;8771;8772;8778;8781;8784;8789;8791;8792;8794;8797;8798;8799;8804;8805;8806;8807;8808;8812;8817;8818;8819;8820;8823;8824;8825;8834;8835;8836;8838/answers | source_declared |
| `raw/qa/answers/4_2.json` | JSON | 189759 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/1346;1347;1348;1352;1353;1354;1366;1368;1372;1373;1375;1377;1382;1384;1390;1391;1392;1399;1400;1403;1405;1408;1410;1412;1416;1418;1419;1432;1433;1436;1455;1457;1460;1461;1464;1469;1472;1474;1477;1478;1482;1484;1489;1490;1494;1496;1497;1498;1506;1511;1515;1519;1521;1523;1524;1528;1535;1551;1554;1565;1567;1569;1577;1578;1581;1585;1589;1593;1598;1600;1605;1606;1608;1609;1611;1613;1617;1622;1624;1627;1630;1632;1634;1636;1645;1648;1652;1655;1658;1660;1661;1668;1672;1673;1679;1695;1698;1699;1702;1706/answers | source_declared |
| `raw/qa/answers/4_4.json` | JSON | 124573 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/1346;1347;1348;1352;1353;1354;1366;1368;1372;1373;1375;1377;1382;1384;1390;1391;1392;1399;1400;1403;1405;1408;1410;1412;1416;1418;1419;1432;1433;1436;1455;1457;1460;1461;1464;1469;1472;1474;1477;1478;1482;1484;1489;1490;1494;1496;1497;1498;1506;1511;1515;1519;1521;1523;1524;1528;1535;1551;1554;1565;1567;1569;1577;1578;1581;1585;1589;1593;1598;1600;1605;1606;1608;1609;1611;1613;1617;1622;1624;1627;1630;1632;1634;1636;1645;1648;1652;1655;1658;1660;1661;1668;1672;1673;1679;1695;1698;1699;1702;1706/answers | source_declared |
| `raw/qa/answers/18_1.json` | JSON | 186840 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/8839;8842;8846;8848;8850;8851;8853;8856;8857;8860;8864;8865;8866;8876;8877;8882;8884;8888;8892;8894;8895;8897;8907;8914;8922;8923;8925;8926;8927;8931;8933;8934;8936;8943;8946;8949;8953;8957;8960;8962;8965;8966;8968;8971;8973;8975;8977;8979;8982;8984;8991;8998;9002;9003;9005;9007;9010;9015;9017;9020;9024;9028;9029;9033;9036;9039;9040;9042;9051;9054;9059;9062;9065;9071;9074;9076;9077;9085;9088;9090;9101;9104;9106;9114;9118;9125;9127;9132;9134;9139;9142;9144;9147;9152;9155;9156;9159;9162;9164;9166/answers | source_declared |
| `raw/qa/answers/20_1.json` | JSON | 158463 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/9538;9544;9546;9547;9554;9557;9558;9561;9565;9569;9572;9573;9581;9588;9592;9614;9617;9619;9620;9625;9632;9637;9638;9650;9652;9657;9658;9659;9663;9670;9671;9679;9684;9689;9690;9698;9705;9706;9707;9711;9713;9729;9732;9737;9746;9750;9751;9758;9763;9767;9772;9779;9782;9783;9791;9794;9801;9804;9811;9814;9815;9820;9822;9825;9826;9828;9833;9834;9836;9838;9847;9849;9852;9858;9861;9863;9864;9870;9872;9876;9881;9883;9885;9888;9891;9895;9897;9901;9903;9906;9907;9919;9923;9925;9927;9928;9938;9939;9941;9942/answers | source_declared |
| `raw/qa/answers/9_2.json` | JSON | 188543 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/4416;4418;4422;4424;4427;4431;4434;4447;4452;4455;4460;4463;4465;4467;4472;4475;4477;4479;4482;4485;4490;4492;4498;4500;4508;4514;4517;4520;4527;4531;4539;4543;4545;4546;4553;4555;4561;4564;4565;4570;4573;4576;4578;4580;4582;4586;4588;4596;4598;4603;4606;4609;4611;4618;4627;4633;4638;4639;4642;4649;4652;4653;4663;4665;4671;4675;4679;4681;4684;4687;4694;4695;4702;4706;4708;4719;4724;4733;4743;4749;4763;4770;4772;4774;4776;4787;4793;4800;4803;4804;4807;4809;4811;4814;4820;4821;4827;4830;4832;4836/answers | source_declared |
| `raw/qa/answers/25_2.json` | JSON | 136796 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/13452;13459;13462;13468;13471;13476;13477;13480;13485;13489;13492;13494;13495;13501;13502;13504;13509;13517;13519;13522;13530;13534;13535;13536;13542;13550;13553;13556;13559;13560;13562;13566;13572;13574;13582;13590;13592;13593;13605;13606;13607;13609;13617;13620;13625;13627;13638;13641;13642;13643;13644;13646;13647;13648;13651;13652;13657;13663;13669;13676;13677;13679;13682;13692;13696;13697;13698;13701;13710;13712;13719;13724;13728;13730;13733;13735;13738;13744;13748;13752;13756;13759;13762;13766;13772;13777;13779;13783;13784;13785;13786;13789;13793;13797;13799;13805;13806;13809;13811;13816/answers | source_declared |
| `raw/qa/answers/18_3.json` | JSON | 61825 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/8839;8842;8846;8848;8850;8851;8853;8856;8857;8860;8864;8865;8866;8876;8877;8882;8884;8888;8892;8894;8895;8897;8907;8914;8922;8923;8925;8926;8927;8931;8933;8934;8936;8943;8946;8949;8953;8957;8960;8962;8965;8966;8968;8971;8973;8975;8977;8979;8982;8984;8991;8998;9002;9003;9005;9007;9010;9015;9017;9020;9024;9028;9029;9033;9036;9039;9040;9042;9051;9054;9059;9062;9065;9071;9074;9076;9077;9085;9088;9090;9101;9104;9106;9114;9118;9125;9127;9132;9134;9139;9142;9144;9147;9152;9155;9156;9159;9162;9164;9166/answers | source_declared |
| `raw/qa/answers/14_3.json` | JSON | 71557 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/6404;6407;6416;6420;6424;6429;6434;6435;6442;6443;6446;6451;6452;6460;6461;6464;6468;6472;6474;6478;6483;6486;6491;6496;6498;6501;6508;6513;6514;6516;6518;6519;6522;6525;6526;6531;6541;6543;6548;6550;6551;6554;6555;6562;6563;6565;6566;6567;6574;6577;6581;6585;7585;7588;7594;7596;7599;7601;7604;7607;7611;7612;7619;7623;7632;7634;7637;7648;7653;7654;7655;7657;7662;7665;7668;7670;7675;7679;7680;7683;7687;7690;7700;7705;7707;7712;7715;7721;7723;7725;7728;7730;7733;7735;7740;7742;7747;7750;7751;7757/answers | source_declared |
| `raw/qa/answers/7_2.json` | JSON | 170340 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/2542;2547;2550;2555;2558;2560;2565;2568;2569;2572;2577;2584;2590;2593;2594;2596;2600;2607;2615;2620;2623;2634;2641;2642;2643;2650;2652;2653;2660;2662;2668;2671;2677;2682;2685;2687;2695;2696;2698;2700;2703;2708;2711;2716;2724;2727;2729;2732;2739;2743;2747;2749;2752;2756;2758;2760;2761;2771;2777;2778;2783;2787;2793;2796;2801;2806;2810;2812;2815;2817;2818;2820;2823;2826;2828;2831;2834;2835;2836;2839;2845;2848;2856;2857;2860;2865;2868;2872;2880;2882;2886;2889;2893;2895;2901;2903;2909;2911;2920;2926/answers | source_declared |
| `raw/qa/answers/9_3.json` | JSON | 200176 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/4416;4418;4422;4424;4427;4431;4434;4447;4452;4455;4460;4463;4465;4467;4472;4475;4477;4479;4482;4485;4490;4492;4498;4500;4508;4514;4517;4520;4527;4531;4539;4543;4545;4546;4553;4555;4561;4564;4565;4570;4573;4576;4578;4580;4582;4586;4588;4596;4598;4603;4606;4609;4611;4618;4627;4633;4638;4639;4642;4649;4652;4653;4663;4665;4671;4675;4679;4681;4684;4687;4694;4695;4702;4706;4708;4719;4724;4733;4743;4749;4763;4770;4772;4774;4776;4787;4793;4800;4803;4804;4807;4809;4811;4814;4820;4821;4827;4830;4832;4836/answers | source_declared |
| `raw/qa/answers/23_1.json` | JSON | 159032 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/12690;12694;12704;12715;12720;12725;12728;12730;12733;12735;12738;12740;12743;12745;12746;12750;12753;12754;12757;12762;12764;12765;12768;12771;12775;12786;12787;12790;12797;12799;12805;12808;12810;12811;12817;12821;12829;12831;12833;12834;12835;12839;12845;12849;12851;12853;12862;12864;12867;12870;12873;12879;12882;12883;12884;12895;12897;12901;12902;12904;12907;12909;12911;12918;12919;12920;12921;12924;12925;12937;12938;12946;12947;12951;12955;12957;12959;12962;12964;12966;12967;12970;12974;12977;12979;12983;12985;12990;12997;13000;13004;13005;13009;13017;13018;13019;13020;13021;13026;13028/answers | source_declared |
| `raw/qa/answers/3_4.json` | JSON | 92741 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/891;902;909;914;919;926;928;929;940;941;943;944;947;949;954;957;963;969;973;974;977;979;982;984;989;993;997;999;1003;1009;1010;1014;1015;1021;1025;1030;1040;1041;1043;1048;1050;1055;1063;1066;1074;1075;1077;1086;1095;1103;1107;1112;1119;1122;1131;1136;1137;1141;1143;1162;1167;1169;1172;1181;1183;1195;1202;1204;1207;1218;1221;1228;1232;1235;1236;1237;1239;1246;1251;1260;1262;1263;1267;1270;1274;1277;1278;1287;1295;1297;1302;1303;1309;1312;1315;1325;1327;1329;1335;1340/answers | source_declared |
| `raw/qa/answers/14_1.json` | JSON | 175672 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/6404;6407;6416;6420;6424;6429;6434;6435;6442;6443;6446;6451;6452;6460;6461;6464;6468;6472;6474;6478;6483;6486;6491;6496;6498;6501;6508;6513;6514;6516;6518;6519;6522;6525;6526;6531;6541;6543;6548;6550;6551;6554;6555;6562;6563;6565;6566;6567;6574;6577;6581;6585;7585;7588;7594;7596;7599;7601;7604;7607;7611;7612;7619;7623;7632;7634;7637;7648;7653;7654;7655;7657;7662;7665;7668;7670;7675;7679;7680;7683;7687;7690;7700;7705;7707;7712;7715;7721;7723;7725;7728;7730;7733;7735;7740;7742;7747;7750;7751;7757/answers | source_declared |
| `raw/qa/answers/7_4.json` | JSON | 35707 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/2542;2547;2550;2555;2558;2560;2565;2568;2569;2572;2577;2584;2590;2593;2594;2596;2600;2607;2615;2620;2623;2634;2641;2642;2643;2650;2652;2653;2660;2662;2668;2671;2677;2682;2685;2687;2695;2696;2698;2700;2703;2708;2711;2716;2724;2727;2729;2732;2739;2743;2747;2749;2752;2756;2758;2760;2761;2771;2777;2778;2783;2787;2793;2796;2801;2806;2810;2812;2815;2817;2818;2820;2823;2826;2828;2831;2834;2835;2836;2839;2845;2848;2856;2857;2860;2865;2868;2872;2880;2882;2886;2889;2893;2895;2901;2903;2909;2911;2920;2926/answers | source_declared |
| `raw/qa/answers/23_2.json` | JSON | 140816 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/12690;12694;12704;12715;12720;12725;12728;12730;12733;12735;12738;12740;12743;12745;12746;12750;12753;12754;12757;12762;12764;12765;12768;12771;12775;12786;12787;12790;12797;12799;12805;12808;12810;12811;12817;12821;12829;12831;12833;12834;12835;12839;12845;12849;12851;12853;12862;12864;12867;12870;12873;12879;12882;12883;12884;12895;12897;12901;12902;12904;12907;12909;12911;12918;12919;12920;12921;12924;12925;12937;12938;12946;12947;12951;12955;12957;12959;12962;12964;12966;12967;12970;12974;12977;12979;12983;12985;12990;12997;13000;13004;13005;13009;13017;13018;13019;13020;13021;13026;13028/answers | source_declared |
| `raw/qa/answers/12_1.json` | JSON | 153645 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/5632;5635;5638;5639;5644;5649;5650;5654;5655;5656;5657;5660;5662;5675;5681;5689;5702;5705;5710;5713;5714;5723;5725;5726;5730;5732;5734;5735;5736;5737;5738;5739;5744;5749;5751;5752;5758;5762;5763;5769;5771;5774;5781;5784;5794;5798;5805;5806;5809;5811;5815;5816;5820;5822;5829;5839;5843;5846;5853;5858;5860;5862;5865;5870;5874;5877;5884;5888;5895;5897;5902;5904;5906;5929;5933;5934;5935;5937;5941;5942;5945;5949;5952;5954;5959;5965;5968;5969;5970;5971;5973;5975;5982;5983;5987;5988;5994;6003;6006;6010/answers | source_declared |
| `raw/qa/answers/6_2.json` | JSON | 157145 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/2108;2112;2141;2142;2145;2148;2171;2174;2177;2184;2188;2190;2199;2204;2206;2207;2209;2217;2221;2223;2231;2232;2236;2237;2240;2241;2244;2246;2248;2251;2258;2262;2273;2275;2281;2284;2285;2294;2300;2303;2306;2310;2313;2316;2321;2325;2327;2331;2337;2338;2341;2343;2347;2348;2354;2357;2358;2364;2368;2370;2374;2379;2381;2389;2390;2399;2402;2407;2409;2422;2424;2426;2428;2431;2433;2435;2440;2443;2452;2469;2472;2475;2478;2482;2484;2489;2492;2498;2500;2506;2508;2509;2515;2518;2521;2524;2526;2529;2537;2539/answers | source_declared |
| `raw/qa/answers/2_1.json` | JSON | 204731 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/441;442;450;452;457;464;468;471;474;478;480;484;485;486;487;494;496;497;504;506;509;510;518;519;522;523;531;535;541;545;548;549;552;571;573;576;583;588;590;593;595;599;607;615;619;650;659;662;663;670;676;677;679;686;687;690;693;694;697;698;700;701;702;710;711;720;725;728;729;730;734;740;742;749;754;758;769;771;777;778;808;811;816;817;822;823;824;829;845;848;853;858;863;872;874;875;883;885;888;889/answers | source_declared |
| `raw/qa/answers/13_3.json` | JSON | 159991 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/6015;6019;6023;6026;6028;6029;6032;6034;6035;6038;6039;6043;6046;6048;6055;6059;6061;6063;6067;6070;6081;6082;6090;6091;6093;6097;6099;6104;6110;6114;6115;6119;6125;6129;6138;6140;6142;6146;6147;6149;6155;6158;6161;6162;6166;6171;6173;6178;6179;6184;6188;6191;6193;6194;6197;6201;6204;6207;6208;6212;6213;6218;6219;6228;6234;6240;6241;6246;6249;6250;6256;6257;6258;6259;6261;6272;6278;6282;6284;6293;6296;6297;6299;6300;6305;6309;6313;6315;6325;6327;6338;6343;6368;6375;6379;6382;6384;6385;6386;6398/answers | source_declared |
| `raw/qa/answers/1_5.json` | JSON | 112326 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/1;4;5;8;9;21;25;27;31;34;39;56;59;71;73;75;76;80;82;84;85;86;89;94;99;101;106;130;132;133;137;162;166;176;178;181;182;188;189;200;206;209;210;216;218;221;222;226;227;229;234;239;246;251;269;270;274;284;285;290;297;302;305;310;322;327;329;336;339;346;347;351;354;359;361;362;366;370;371;372;374;375;376;382;385;386;394;396;397;407;410;413;414;420;421;422;424;427;429;438/answers | source_declared |
| `raw/qa/answers/23_3.json` | JSON | 50504 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/12690;12694;12704;12715;12720;12725;12728;12730;12733;12735;12738;12740;12743;12745;12746;12750;12753;12754;12757;12762;12764;12765;12768;12771;12775;12786;12787;12790;12797;12799;12805;12808;12810;12811;12817;12821;12829;12831;12833;12834;12835;12839;12845;12849;12851;12853;12862;12864;12867;12870;12873;12879;12882;12883;12884;12895;12897;12901;12902;12904;12907;12909;12911;12918;12919;12920;12921;12924;12925;12937;12938;12946;12947;12951;12955;12957;12959;12962;12964;12966;12967;12970;12974;12977;12979;12983;12985;12990;12997;13000;13004;13005;13009;13017;13018;13019;13020;13021;13026;13028/answers | source_declared |
| `raw/qa/answers/6_3.json` | JSON | 158793 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/2108;2112;2141;2142;2145;2148;2171;2174;2177;2184;2188;2190;2199;2204;2206;2207;2209;2217;2221;2223;2231;2232;2236;2237;2240;2241;2244;2246;2248;2251;2258;2262;2273;2275;2281;2284;2285;2294;2300;2303;2306;2310;2313;2316;2321;2325;2327;2331;2337;2338;2341;2343;2347;2348;2354;2357;2358;2364;2368;2370;2374;2379;2381;2389;2390;2399;2402;2407;2409;2422;2424;2426;2428;2431;2433;2435;2440;2443;2452;2469;2472;2475;2478;2482;2484;2489;2492;2498;2500;2506;2508;2509;2515;2518;2521;2524;2526;2529;2537;2539/answers | source_declared |
| `raw/qa/answers/16_1.json` | JSON | 158988 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/8139;8152;8156;8161;8163;8168;8170;8175;8182;8185;8187;8188;8189;8191;8193;8194;8201;8206;8210;8213;8215;8220;8225;8229;8233;8240;8246;8249;8250;8257;8258;8259;8266;8270;8274;8275;8276;8280;8283;8285;8291;8299;8302;8304;8310;8315;8317;8321;8323;8327;8329;8331;8342;8344;8348;8353;8357;8364;8370;8371;8374;8375;8384;8387;8388;8390;8391;8395;8400;8402;8410;8419;8423;8424;8428;8429;8432;8436;8443;8444;8449;8452;8455;8456;8462;8466;8470;8472;8481;8484;8485;8490;8492;8494;8496;8500;8502;8505;8511;8518/answers | source_declared |
| `raw/qa/answers/1_3.json` | JSON | 164693 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/1;4;5;8;9;21;25;27;31;34;39;56;59;71;73;75;76;80;82;84;85;86;89;94;99;101;106;130;132;133;137;162;166;176;178;181;182;188;189;200;206;209;210;216;218;221;222;226;227;229;234;239;246;251;269;270;274;284;285;290;297;302;305;310;322;327;329;336;339;346;347;351;354;359;361;362;366;370;371;372;374;375;376;382;385;386;394;396;397;407;410;413;414;420;421;422;424;427;429;438/answers | source_declared |
| `raw/qa/answers/3_2.json` | JSON | 171522 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/891;902;909;914;919;926;928;929;940;941;943;944;947;949;954;957;963;969;973;974;977;979;982;984;989;993;997;999;1003;1009;1010;1014;1015;1021;1025;1030;1040;1041;1043;1048;1050;1055;1063;1066;1074;1075;1077;1086;1095;1103;1107;1112;1119;1122;1131;1136;1137;1141;1143;1162;1167;1169;1172;1181;1183;1195;1202;1204;1207;1218;1221;1228;1232;1235;1236;1237;1239;1246;1251;1260;1262;1263;1267;1270;1274;1277;1278;1287;1295;1297;1302;1303;1309;1312;1315;1325;1327;1329;1335;1340/answers | source_declared |
| `raw/qa/answers/15_3.json` | JSON | 124502 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/7759;7762;7767;7768;7771;7775;7781;7783;7785;7787;7794;7795;7798;7800;7803;7805;7807;7810;7816;7818;7821;7826;7827;7832;7833;7837;7838;7841;7844;7846;7848;7858;7862;7867;7872;7875;7877;7878;7880;7886;7892;7897;7900;7903;7906;7910;7912;7914;7917;7918;7919;7922;7932;7935;7936;7939;7949;7955;7956;7962;7969;7970;7976;7977;7986;7987;7988;7995;8003;8004;8008;8011;8018;8019;8021;8030;8031;8034;8036;8041;8056;8058;8062;8063;8066;8068;8071;8082;8086;8095;8097;8099;8100;8102;8112;8117;8121;8123;8128;8131/answers | source_declared |
| `raw/qa/answers/19_2.json` | JSON | 164947 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/9170;9171;9173;9178;9184;9185;9186;9188;9191;9192;9196;9197;9205;9208;9209;9212;9215;9216;9219;9221;9226;9229;9234;9236;9237;9250;9256;9263;9264;9268;9270;9272;9277;9279;9284;9286;9294;9295;9306;9307;9309;9312;9314;9317;9318;9321;9323;9325;9327;9331;9335;9336;9353;9354;9357;9365;9371;9373;9375;9376;9382;9384;9388;9389;9401;9405;9406;9409;9412;9433;9435;9438;9445;9446;9448;9450;9452;9458;9461;9462;9464;9466;9468;9470;9478;9479;9482;9485;9494;9496;9499;9503;9511;9514;9520;9521;9523;9525;9528;9536/answers | source_declared |
| `raw/qa/answers/15_1.json` | JSON | 173422 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/7759;7762;7767;7768;7771;7775;7781;7783;7785;7787;7794;7795;7798;7800;7803;7805;7807;7810;7816;7818;7821;7826;7827;7832;7833;7837;7838;7841;7844;7846;7848;7858;7862;7867;7872;7875;7877;7878;7880;7886;7892;7897;7900;7903;7906;7910;7912;7914;7917;7918;7919;7922;7932;7935;7936;7939;7949;7955;7956;7962;7969;7970;7976;7977;7986;7987;7988;7995;8003;8004;8008;8011;8018;8019;8021;8030;8031;8034;8036;8041;8056;8058;8062;8063;8066;8068;8071;8082;8086;8095;8097;8099;8100;8102;8112;8117;8121;8123;8128;8131/answers | source_declared |
| `raw/qa/answers/22_3.json` | JSON | 58866 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/12307;12316;12319;12322;12324;12326;12327;12330;12335;12341;12343;12344;12345;12346;12347;12348;12353;12357;12359;12363;12364;12368;12374;12379;12381;12382;12385;12387;12394;12403;12405;12406;12418;12428;12429;12436;12439;12442;12445;12449;12451;12462;12466;12467;12470;12471;12480;12492;12506;12518;12520;12522;12528;12535;12542;12545;12551;12554;12561;12563;12568;12573;12575;12578;12580;12582;12586;12587;12591;12594;12596;12597;12603;12606;12607;12609;12613;12616;12620;12621;12622;12625;12629;12634;12638;12646;12651;12653;12659;12664;12667;12668;12671;12673;12678;12679;12682;12684;12685;12686/answers | source_declared |
| `raw/qa/answers/17_2.json` | JSON | 163808 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/8522;8531;8534;8536;8544;8546;8548;8552;8553;8554;8555;8560;8561;8567;8569;8579;8583;8587;8588;8592;8597;8599;8600;8603;8605;8608;8609;8615;8619;8623;8630;8631;8633;8638;8640;8647;8650;8652;8654;8658;8660;8664;8666;8667;8672;8684;8685;8687;8688;8696;8702;8711;8714;8719;8724;8730;8732;8734;8736;8738;8742;8745;8751;8753;8754;8755;8759;8763;8765;8767;8769;8771;8772;8778;8781;8784;8789;8791;8792;8794;8797;8798;8799;8804;8805;8806;8807;8808;8812;8817;8818;8819;8820;8823;8824;8825;8834;8835;8836;8838/answers | source_declared |
| `raw/qa/answers/9_4.json` | JSON | 183600 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/4416;4418;4422;4424;4427;4431;4434;4447;4452;4455;4460;4463;4465;4467;4472;4475;4477;4479;4482;4485;4490;4492;4498;4500;4508;4514;4517;4520;4527;4531;4539;4543;4545;4546;4553;4555;4561;4564;4565;4570;4573;4576;4578;4580;4582;4586;4588;4596;4598;4603;4606;4609;4611;4618;4627;4633;4638;4639;4642;4649;4652;4653;4663;4665;4671;4675;4679;4681;4684;4687;4694;4695;4702;4706;4708;4719;4724;4733;4743;4749;4763;4770;4772;4774;4776;4787;4793;4800;4803;4804;4807;4809;4811;4814;4820;4821;4827;4830;4832;4836/answers | source_declared |
| `raw/qa/answers/22_1.json` | JSON | 149819 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/12307;12316;12319;12322;12324;12326;12327;12330;12335;12341;12343;12344;12345;12346;12347;12348;12353;12357;12359;12363;12364;12368;12374;12379;12381;12382;12385;12387;12394;12403;12405;12406;12418;12428;12429;12436;12439;12442;12445;12449;12451;12462;12466;12467;12470;12471;12480;12492;12506;12518;12520;12522;12528;12535;12542;12545;12551;12554;12561;12563;12568;12573;12575;12578;12580;12582;12586;12587;12591;12594;12596;12597;12603;12606;12607;12609;12613;12616;12620;12621;12622;12625;12629;12634;12638;12646;12651;12653;12659;12664;12667;12668;12671;12673;12678;12679;12682;12684;12685;12686/answers | source_declared |
| `raw/qa/answers/2_2.json` | JSON | 157249 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/441;442;450;452;457;464;468;471;474;478;480;484;485;486;487;494;496;497;504;506;509;510;518;519;522;523;531;535;541;545;548;549;552;571;573;576;583;588;590;593;595;599;607;615;619;650;659;662;663;670;676;677;679;686;687;690;693;694;697;698;700;701;702;710;711;720;725;728;729;730;734;740;742;749;754;758;769;771;777;778;808;811;816;817;822;823;824;829;845;848;853;858;863;872;874;875;883;885;888;889/answers | source_declared |
| `raw/qa/answers/2_4.json` | JSON | 174441 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/441;442;450;452;457;464;468;471;474;478;480;484;485;486;487;494;496;497;504;506;509;510;518;519;522;523;531;535;541;545;548;549;552;571;573;576;583;588;590;593;595;599;607;615;619;650;659;662;663;670;676;677;679;686;687;690;693;694;697;698;700;701;702;710;711;720;725;728;729;730;734;740;742;749;754;758;769;771;777;778;808;811;816;817;822;823;824;829;845;848;853;858;863;872;874;875;883;885;888;889/answers | source_declared |
| `raw/qa/answers/11_3.json` | JSON | 171819 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/5239;5244;5251;5253;5257;5262;5265;5269;5270;5271;5287;5277;5278;5280;5281;5291;5295;5297;5302;5308;5312;5314;5320;5321;5323;5326;5327;5336;5338;5343;5344;5346;5350;5356;5361;5363;5365;5374;5379;5384;5385;5391;5392;5394;5397;5401;5403;5413;5417;5429;5432;5452;5464;5468;5470;5471;5475;5479;5480;5483;5485;5499;5504;5507;5515;5525;5531;5535;5536;5537;5543;5545;5550;5555;5556;5557;5559;5560;5565;5567;5571;5572;5579;5582;5583;5587;5592;5594;5599;5601;5606;5609;5611;5614;5615;5620;5621;5626;5627;5630/answers | source_declared |
| `raw/qa/answers/5_1.json` | JSON | 190568 | Stack Exchange | qa:https://api.stackexchange.com/2.3/questions/1707;1708;1709;1717;1719;1720;1731;1735;1742;1743;1749;1750;1755;1765;1769;1770;1772;1784;1791;1794;1796;1802;1804;1808;1809;1811;1813;1816;1817;1820;1824;1827;1832;1834;1835;1838;1844;1846;1854;1855;1857;1864;1872;1876;1878;1879;1882;1884;1893;1895;1898;1900;1907;1913;1916;1919;1922;1923;1929;1940;1948;1958;1960;1963;1970;1974;1975;1977;1981;1983;1986;1989;1990;1997;2003;2008;2017;2018;2022;2024;2031;2038;2040;2046;2048;2052;2054;2060;2074;2080;2082;2084;2088;2091;2092;2096;2097;2104;2106;2107/answers | source_declared |
| `raw/qa/windows/1456721655/answers_9_1.json` | JSON | 139836 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_14_1.json` | JSON | 183612 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_19_1.json` | JSON | 157512 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_12_1.json` | JSON | 179534 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_19.json` | JSON | 147877 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_20.json` | JSON | 146149 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_1_1.json` | JSON | 161578 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_3_2.json` | JSON | 124490 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_15_3.json` | JSON | 5259 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_17_1.json` | JSON | 135340 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_22_2.json` | JSON | 147248 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_9_2.json` | JSON | 148296 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_7_1.json` | JSON | 155139 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_18.json` | JSON | 150832 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_4_2.json` | JSON | 145756 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_7_2.json` | JSON | 155588 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_14_2.json` | JSON | 178980 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_3.json` | JSON | 132423 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_20_1.json` | JSON | 147524 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_9.json` | JSON | 154258 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_23_2.json` | JSON | 162468 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_11_1.json` | JSON | 178299 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_5_2.json` | JSON | 169702 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_10_3.json` | JSON | 135983 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_5_1.json` | JSON | 157997 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_18_1.json` | JSON | 157069 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_5.json` | JSON | 138309 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_7.json` | JSON | 150651 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_20_2.json` | JSON | 132586 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_19_2.json` | JSON | 131049 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_13_1.json` | JSON | 151898 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_12_2.json` | JSON | 149242 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_2_1.json` | JSON | 145441 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_8_3.json` | JSON | 93360 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_3_1.json` | JSON | 146175 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_16.json` | JSON | 142422 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_8_1.json` | JSON | 149183 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_12.json` | JSON | 139564 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_9_3.json` | JSON | 118430 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_17_2.json` | JSON | 163917 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_4_3.json` | JSON | 53096 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_14.json` | JSON | 145951 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_10.json` | JSON | 146701 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_17.json` | JSON | 173611 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_12_3.json` | JSON | 59786 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_25_3.json` | JSON | 51314 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_13_3.json` | JSON | 93697 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_14_3.json` | JSON | 43053 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_3_3.json` | JSON | 61397 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_15_1.json` | JSON | 183827 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_4_1.json` | JSON | 175622 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_17_3.json` | JSON | 93920 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_23_3.json` | JSON | 85863 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_21_2.json` | JSON | 113252 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_6_2.json` | JSON | 150796 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_5_3.json` | JSON | 66359 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_2.json` | JSON | 143133 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_6_3.json` | JSON | 74579 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_1_3.json` | JSON | 61227 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_7_3.json` | JSON | 97880 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_10_1.json` | JSON | 177125 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_6.json` | JSON | 151188 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_25_1.json` | JSON | 149739 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_13.json` | JSON | 149204 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_18_3.json` | JSON | 65893 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_24_1.json` | JSON | 174255 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_2_3.json` | JSON | 136579 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_11_2.json` | JSON | 151078 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_2_2.json` | JSON | 137013 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_8.json` | JSON | 135562 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_15.json` | JSON | 152432 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_25.json` | JSON | 155796 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_8_2.json` | JSON | 149857 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_16_3.json` | JSON | 29371 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_23.json` | JSON | 159021 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_22.json` | JSON | 153517 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_13_2.json` | JSON | 171707 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_24_3.json` | JSON | 48675 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_24_2.json` | JSON | 154961 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_21_1.json` | JSON | 151094 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_22_1.json` | JSON | 160869 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_16_2.json` | JSON | 149757 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_1.json` | JSON | 150907 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_21.json` | JSON | 146340 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_24.json` | JSON | 165140 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_15_2.json` | JSON | 178050 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_25_2.json` | JSON | 194556 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_6_1.json` | JSON | 152018 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_22_3.json` | JSON | 24156 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_20_3.json` | JSON | 47298 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_4.json` | JSON | 145994 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_23_1.json` | JSON | 176759 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_16_1.json` | JSON | 163999 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_11_3.json` | JSON | 69159 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_18_2.json` | JSON | 131244 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/questions_11.json` | JSON | 159860 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_10_2.json` | JSON | 139443 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_1_2.json` | JSON | 145608 | Stack Exchange | missing | missing |
| `raw/qa/windows/1456721655/answers_19_3.json` | JSON | 17054 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_9_1.json` | JSON | 164318 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_14_1.json` | JSON | 166342 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_19_1.json` | JSON | 181143 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_12_1.json` | JSON | 156572 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_19.json` | JSON | 163815 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_20.json` | JSON | 159522 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_1_1.json` | JSON | 153519 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_3_2.json` | JSON | 154961 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_17_1.json` | JSON | 172470 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_22_2.json` | JSON | 120813 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_9_2.json` | JSON | 169398 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_7_1.json` | JSON | 177495 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_18.json` | JSON | 155446 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_4_2.json` | JSON | 195088 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_7_2.json` | JSON | 198915 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_14_2.json` | JSON | 153139 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_3.json` | JSON | 173544 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_20_1.json` | JSON | 176484 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_9.json` | JSON | 158119 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_23_2.json` | JSON | 140264 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_11_1.json` | JSON | 159562 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_5_2.json` | JSON | 215826 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_3_4.json` | JSON | 25192 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_10_3.json` | JSON | 93183 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_5_1.json` | JSON | 183349 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_18_1.json` | JSON | 183011 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_5.json` | JSON | 171336 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_7.json` | JSON | 185205 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_20_2.json` | JSON | 138142 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_19_2.json` | JSON | 160894 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_13_1.json` | JSON | 168393 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_12_2.json` | JSON | 125107 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_2_1.json` | JSON | 186540 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_8_3.json` | JSON | 62600 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_3_1.json` | JSON | 182881 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_16.json` | JSON | 157325 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_8_1.json` | JSON | 171042 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_12.json` | JSON | 141564 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_9_3.json` | JSON | 18461 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_17_2.json` | JSON | 155517 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_4_3.json` | JSON | 89710 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_14.json` | JSON | 150139 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_10.json` | JSON | 158349 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_17.json` | JSON | 159925 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_13_3.json` | JSON | 60355 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_14_3.json` | JSON | 15433 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_3_3.json` | JSON | 148705 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_15_1.json` | JSON | 174696 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_4_1.json` | JSON | 228295 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_21_2.json` | JSON | 123120 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_6_2.json` | JSON | 171963 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_5_3.json` | JSON | 43485 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_2.json` | JSON | 179201 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_6_3.json` | JSON | 18963 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_1_3.json` | JSON | 61116 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_10_1.json` | JSON | 174819 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_6.json` | JSON | 157803 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_25_1.json` | JSON | 187985 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_13.json` | JSON | 149195 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_18_3.json` | JSON | 1872 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_24_1.json` | JSON | 206904 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_2_3.json` | JSON | 92798 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_11_2.json` | JSON | 131886 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_2_2.json` | JSON | 159176 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_8.json` | JSON | 171655 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_15.json` | JSON | 148928 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_25.json` | JSON | 169263 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_8_2.json` | JSON | 179347 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_23.json` | JSON | 168389 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_22.json` | JSON | 168015 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_13_2.json` | JSON | 154588 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_24_2.json` | JSON | 108518 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_21_1.json` | JSON | 201466 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_22_1.json` | JSON | 186747 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_16_2.json` | JSON | 107308 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_1.json` | JSON | 143758 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_21.json` | JSON | 167182 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_24.json` | JSON | 156297 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_15_2.json` | JSON | 139128 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_6_1.json` | JSON | 193155 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_4.json` | JSON | 154677 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_23_1.json` | JSON | 210184 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_16_1.json` | JSON | 174600 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_18_2.json` | JSON | 154360 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/questions_11.json` | JSON | 137294 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_10_2.json` | JSON | 156157 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_1_2.json` | JSON | 151672 | Stack Exchange | missing | missing |
| `raw/qa/windows/1566423165/answers_19_3.json` | JSON | 33234 | Stack Exchange | missing | missing |

## Limits

- Report is scoped to this ZIP snapshot; it does not prove upstream completeness or legal permission.
- Quick mode samples large row streams and PGN files; sampled counts must not be presented as population totals.
- Q&A body-embedded FEN/PGN is not extracted because HTML formats are not uniform.
- Book diagram references are checked only in full mode; image semantic correctness and PDF content are not OCR-validated.
- Wiki topic relevance, page-specific terms and complete attribution require human review.

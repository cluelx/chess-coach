# chess_terms — 中英文国际象棋术语表与查询词展开

隔离目录：`experiments/phase5_parallel/chess_terms/`
状态：独立实验，未接入正式搜索链路，未修改 `src/` 下任何文件。

## 1. 这个目录解决什么问题

用户用中文提问（「西班牙开局的牵制」「只查本地有没有孤兵的题」），而项目里的
可检索对象有三种不同的命名体系：

| 检索对象 | 实际字段 | 语言 |
| --- | --- | --- |
| 知识点 / 课程 | `src/knowledge.py` `KPS[].name`、`LESSONS[].title` | 中文 |
| 题库主题 | `puzzle_theme.theme`（如 `fork`）+ `THEME_CN` | 英文 ID / 中文名 |
| 开局 | `src/openings.py` `OPENINGS[].name`（如「西班牙开局」） | 中文 |

`query_expand.expand_query()` 把一句自然语言问题变成上述三套体系里都能用的检索词，
并且**不调用任何模型**、**不猜测翻译**、**不删掉用户的限定条件**。

## 2. 文件

| 文件 | 作用 |
| --- | --- |
| `terms.json` | 交付物：122 条术语，每条带稳定 ID、中英文名、别名、类别、来源与人工/原始数据标记 |
| `build_terms.py` | 生成 `terms.json` 并做数据包交叉校验（英文名对 Lichess TSV/主题 XML，中文名对项目词表） |
| `query_expand.py` | `expand_query(text, max_terms=12)` 实现 + 命令行入口 |
| `test_query_expand.py` | 58 条测试：词表完整性 + 正常命中 + 歧义 + 误命中 + 边界 |
| `REPORT.md` | 实际验证结果、失败项与已知限制 |
| `_scratch/` | 调研脚本与输出（只读数据包、生成摘要），不是交付物 |

## 3. 运行命令

```bash
# 重新生成词表（会校验数据包内的开局名与主题 ID，校验失败直接报错退出）
python experiments/phase5_parallel/chess_terms/build_terms.py

# 跑测试
python -m unittest discover -s experiments/phase5_parallel/chess_terms -p "test_*.py" -v

# 单次查询展开（JSON 输出到 stdout）
python experiments/phase5_parallel/chess_terms/query_expand.py "只查本地：西班牙开局的牵制"
python experiments/phase5_parallel/chess_terms/query_expand.py --compact --max-terms 6 "双象杀"
```

Windows / PowerShell 下若中文乱码，先 `$env:PYTHONIOENCODING='utf-8'`；
代码本身已对 stdout 做 `reconfigure(encoding="utf-8")`。

## 4. 术语表格式（`terms.json`）

顶层：

```json
{
  "schema": "chess-terms-v1",
  "version": "2026-12-11.1",
  "sources": { "openings": ..., "themes": ..., "project_vocab": ..., "human": ... },
  "categories": { "tactic": {"zh": "战术", "en": "Tactics"} },
  "stats": { "terms": 122, "by_category": {...} },
  "alias_conflicts": [],
  "unresolved_sources": { "dataset": [], "theme": ["rule.castling_short: shortCastling", ...] },
  "terms": [ ... ]
}
```

单条术语：

```json
{
  "id": "opening.najdorf",
  "zh": "纳道尔夫变例",
  "en": "Sicilian Defense: Najdorf Variation",
  "aliases": { "zh": ["纳道尔夫", "纳依道夫变例"], "en": [] },
  "category": "opening",
  "kind": "opening_variation",
  "relations": {
    "broader": "opening.sicilian",
    "narrower": [],
    "related": []
  },
  "links": {
    "theme": null, "theme_in_package": false,
    "knowledge_point": null, "project_opening": null,
    "dataset_eco": "B90", "dataset_name": "Sicilian Defense: Najdorf Variation"
  },
  "provenance": {
    "zh": {"origin": "human_maintained", "ref": "src/knowledge.py, src/openings.py (人工维护的中文译名)"},
    "en": {"origin": "dataset_verbatim", "ref": "chess_kb_collection.zip!raw/openings/{a,b,c,d,e}.tsv -> B90 ..."},
    "aliases": {"origin": "human_maintained", "ref": "experiments/phase5_parallel/chess_terms/ (人工整理)"}
  },
  "flags": {"ambiguous": false},
  "note": "是西西里防御的一个变例，不能当作西西里防御的同义词。"
}
```

字段约定：

* `id` — 稳定 ID，形如 `<类别>.<名字>`，一经发布不改；改名时改 `zh`/`en`，保留 `id`。
* `kind` — `concept`（概念）/ `phase`（局面阶段）/ `opening_family`（开局体系）/
  `opening_variation`（体系下的变例）。
* `provenance.*.origin` — 只有三个值：
  * `dataset_verbatim`：原样来自数据包（`raw/openings/*.tsv` 或 `raw/themes/source.xml`），`ref` 里带 ECO 号或主题 ID；
  * `project_code_verbatim`：原样取自项目已有词表（`THEME_CN`、`KPS[].name`、`openings.DATA`）；
  * `human_maintained`：本任务人工整理的译名/别名，**不是**原始数据。
* `links.theme_in_package` — 该 Lichess 主题 ID 是否真的出现在数据包的
  `raw/themes/source.xml` 里。有 5 条主题只存在于项目 `THEME_CN`，这里标 `false`
  而不是假装被数据包验证过。

### 三类关系的划分（重点）

| 关系 | 存放位置 | 例子 | 反例（本表禁止） |
| --- | --- | --- | --- |
| 真正同义（同一概念的不同叫法） | `aliases` | 俄罗斯防御 ↔ 彼得罗夫防御 ↔ Petrov's Defense ↔ Russian Game | — |
| 上下位（体系 ⊃ 变例） | `relations.broader` / `narrower` | 西西里防御 ⊃ 纳道尔夫变例 | ✗ 把纳道尔夫变例写成西西里防御的别名 |
| 相关但不相等 | `relations.related` | 牵制 ↔ 串击；双象 ↔ 双象杀；对王 ↔ 楚茨旺格 | ✗ 把串击当作牵制的同义词 |

`build_terms.py` 的 `validate()` 会强制检查：`broader`/`narrower` 双向一致、关系不成环、
**任何变例都不得把祖先体系的中英文名放进自己的 `zh`/`en`/`aliases`**。
本表没有使用「两个独立词条指同一概念」的同义边——中文文献里这类情况都更适合并成一条
+ alias，强行拆条只会让同一个概念产生两个 ID。

## 5. `expand_query` 输入输出协议

```python
from query_expand import expand_query

result = expand_query("只查本地：西班牙开局的牵制", max_terms=12)
```

入参：

* `text: str` — 用户原句，可中可英可混排。
* `max_terms: int = 12` — 每个检索词列表的上限（`<=0` 表示不限制，不建议）。

返回（`schema = "chess-query-expansion-v1"`）：

```json
{
  "query": "只查本地：西班牙开局的牵制",
  "normalized": "只查本地:西班牙开局的牵制",
  "matches": [{
    "term_id": "opening.spanish", "zh": "西班牙开局", "en": "Ruy Lopez",
    "category": "opening", "kind": "opening_family",
    "matched_alias": "西班牙开局", "lang": "zh", "match_type": "primary_zh",
    "span": [5, 10],
    "relations": {"broader": null, "narrower": ["opening.berlin", "opening.morphy_defense"], "related": []},
    "links": {"theme": null, "theme_in_package": false, "knowledge_point": null,
              "project_opening": "spanish", "dataset_eco": "C60", "dataset_name": "Ruy Lopez"},
    "ambiguous_term": false
  }, ...],
  "search_terms": {
    "zh": ["西班牙开局", "牵制"],
    "en": ["Ruy Lopez", "Spanish Game", "Spanish Opening", "Pin"],
    "themes": ["pin"],
    "knowledge_points": ["k07"],
    "opening_slugs": ["spanish"]
  },
  "raw_queries": ["只查本地：西班牙开局的牵制"],
  "constraints": [{"type": "local_only", "text": "只查本地", "span": [0, 4]}],
  "scope": "local",
  "ambiguities": [],
  "unrecognized": [],
  "truncated": {"zh": false, "en": false, "themes": false,
                "knowledge_points": false, "opening_slugs": false},
  "meta": {"terms_schema": "chess-terms-v1", "terms_version": "2026-12-11.1",
           "terms_count": 122, "max_terms": 12, "model_calls": 0}
}
```

关键约定：

* `raw_queries` 永远包含原句（原句为空时为空列表）。检索实现必须**先跑原句，再跑展开词**，
  这样未识别术语不会被丢掉，也不会被翻译成别的词。
* `constraints` 命中的片段在匹配前被空格遮蔽，因此「只查本地」不会被当成检索词，
  也不会因为展开而消失；`scope` 只做保守标记（`local` / `unspecified`）。
* `match_type` 取值：`primary_zh` / `primary_en` / `alias_zh` / `alias_en` / `prefix_zh`。
  只有唯一前缀才给 `prefix_zh`（`西西里` → 西西里防御）；有歧义的片段不给匹配。
* `ambiguities[].reason` 取值：`term_flagged`（术语本身多义，如「先手」） /
  `prefix_of_other_term`（如「菲利多尔」同时是残局和开局的开头）/
  `common_substring`（如「印度」是 4 个术语的公共部分） / `alias_shared`（同词形对应多个词条）。
* `unrecognized[]` 是原样保留的未识别片段（`{"text", "span"}`），不做任何翻译。
* `truncated` 为 `true` 说明该列表被 `max_terms` 截断，调用方可以提示用户补全条件。

### 匹配规则（防误命中）

1. 归一化用 NFKC + 仅 ASCII 小写，长度不变 → `span` 直接对应原句下标。
2. 中文别名按**字面子串**匹配，要求 `len >= 2`；英文别名用 `(?<![a-z0-9])…(?![a-z0-9])`
   词边界，空格/连字符/撇号视为等价分隔符（`x-ray` = `x ray` = `X‑Ray`）。
3. 重叠按「最长优先」消解：`双象杀` 不会被拆成 `双象`，`后翼弃兵` 不会被拆成 `弃兵`。
4. 单字中文永远不匹配（`马` 不触发 `马残局`）。
5. 英文词干不匹配（`pinned` / `forklift` / `workspace` 都不会命中 `pin` / `fork` / `space`）。

## 6. 接进主线的三条路径（本次均未实施）

### 路径 A：`mcp_server.search_local_materials`（改动最小）

现状（`src/mcp_server.py:109-138`）是**单关键词子串**检索：`text in haystack`，
一次只接受一个 `query` 字符串。

接法：不改函数本体，在调用方（Agent 工具调度处）先用 `expand_query` 展开，再对
`search_terms.zh + search_terms.en` 逐个调用，按 `id` 合并去重，保留原句那次调用的
结果优先级最高。`truncated` 为真时提示用户补充条件。

> 注意：这条路会放大调用次数（最多 `2 * max_terms` 次），不适合无条件全开；
> 建议只对 `len(query) <= 20` 且命中数 `>= 1` 的查询启用。

### 路径 B：`personal.search_positions`（语义要改，不能只塞同义词）

现状（`src/personal.py:341-348`）：

```python
terms = query.lower().split()
...
if terms and not all(t in hay for t in terms): continue
```

这是 **AND** 语义：把所有展开词塞进去会让结果变成空集。
正确改法是「**组间 AND、组内 OR**」：把 `expand_query` 的每个 `matches[i]` 当作一个
OR 组（中文名 + 英文名 + 别名 + theme），组与组之间仍然 AND。
`constraints` 里的 `local_only` 在这里天然成立（该函数只查本地库），
`own_games_only` 也对应当前 `learner_id` 过滤，无需额外参数。

### 路径 C：Agent 提示词层（零代码风险）

在系统提示里给出 `terms.json` 的「类别 → 术语」摘要，让模型自己决定检索词。
这条路不改变任何确定行为，但**不可审查**，且与「不调用大模型做术语翻译」的约束相冲突，
仅作为过渡方案。

## 7. 词表维护

见 `REPORT.md` 的「维护说明」一节，要点：

1. 只改 `build_terms.py` 里的 `TERMS`，然后重新生成 `terms.json`，不要手改 JSON。
2. 新增开局名必须能在数据包里精确找到（`T(..., dataset="…")`），否则生成会失败——
   这是刻意的，用来阻止「凭印象写开局名」。
3. 新增中文译名默认标 `human_maintained`；只有当它能在 `THEME_CN` / `KPS` / `openings.DATA`
   里原样找到时才会自动升级为 `project_code_verbatim`。
4. 别名下限：中文 ≥ 2 字、英文 ≥ 3 字符；不要加单字别名。
5. 变例一律用 `broader` 挂到体系下，不要写成体系的别名。

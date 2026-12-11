# chess_terms 实验报告

任务：可审查的中英文国际象棋术语表 + 不依赖模型的查询词展开函数。
隔离目录：`experiments/phase5_parallel/chess_terms/`
结论：**已实现并验证**。58 条测试全部通过；词表 122 条，其中 49 条的英文名与
ECO 号经数据包逐条核对，5 条主题 ID 在数据包中不存在已显式标记。

## 1. 运行环境

| 项 | 值 |
| --- | --- |
| OS | Windows (win32) |
| Python | 3.13（`py` 默认解释器） |
| 依赖 | 仅标准库；`build_terms.py` 额外 import 项目自身 `src.knowledge` / `src.openings`（后者 import `python-chess` 1.11.2） |
| 数据包 | `chess_kb_collection.zip`，只读流式解码，未解压到磁盘 |
| 数据库 | 未读取、未修改 |

## 2. 实际做了什么

### 2.1 先读现有实现，复用已有命名

| 读的内容 | 复用到哪里 |
| --- | --- |
| `src/knowledge.py` `THEME_CN`（56 个 Lichess 主题 → 中文） | 49 条术语的中文名直接取其值，`provenance.zh.origin = project_code_verbatim` |
| `src/knowledge.py` `KPS[]`（k01–k25 知识点名） | 40 条术语挂 `links.knowledge_point`；`兵形/孤兵/叠兵/落后兵/双象/前哨/弱格/开放线/对王/卢塞纳/长将` 等中文名在知识点名中原样出现，因此标为项目原文 |
| `src/openings.py` `DATA`（12 个开局体系 + 变例分支名） | 12 条术语挂 `links.project_opening`；`西班牙开局`、`卡罗康防御`、`俄罗斯防御`、`伦敦体系` 等中文名与项目完全一致，标为项目原文 |
| `src/term_fix.py` `LEXICON`（ASR 同音纠错词表） | 只用于确认项目既有写法（如「卡罗-康」「尼姆佐-印度」「伦敦体系」），未复制其正则 |
| `src/puzzles.py` / `src/motifs.py` | 确认题库主题来自 `puzzle_theme.theme`，即 Lichess 主题 ID |
| `chess_kb_collection.zip!raw/openings/{a..e}.tsv` | 3865 行、149 个体系名；英文标准名与 ECO 号逐条核对 |
| `chess_kb_collection.zip!raw/themes/source.xml` | 77 个主题字符串；主题 ID 与英文名逐条核对 |

说明：`raw/themes/source.xml` 只是 Lichess 主题表的一个子集（77 条，缺 `mateIn4/5`、
`castling_short` 等），因此**不能用它当作「主题 ID 一定存在」的证据**，词表里对
每个主题额外记录 `links.theme_in_package`。

### 2.2 `build_terms.py` 的可验证性

`terms.json` 不是手写 JSON，而是由 `build_terms.py` 从 `TERMS` 表生成，生成时：

1. **英文名强制核对**：带 `dataset=` 的术语必须在 TSV 里找到**完全同名**的行，
   否则 `build()` 直接 `SystemExit`（本任务用它挡住了 `Budapest Gambit`、
   `Caro-Kann Defense: Panov-Botvinnik Attack`、`Colle System` 三个「凭印象以为存在」的名字——
   数据包里分别是「不存在」「叫 Panov Attack」「只有 `Colle System: … Variation`」）。
2. **中文名来源自动判定**：能在 `THEME_CN` / `KPS[].name` / `openings.DATA[].name` 里
   原样找到的标 `project_code_verbatim`，其余标 `human_maintained`（共 54 条）。
3. **结构校验**：ID 形式与唯一性、类别合法性、别名下限（中 ≥2 字 / 英 ≥3 字符）、
   `broader`↔`narrower` 双向一致、上下位不成环、`related` 对称、
   **变例不得把祖先体系名当别名**（`纳道尔夫变例` 断言不会出现 `西西里防御` 这个别名）。

### 2.3 `expand_query` 的确定性实现

无模型、无网络、无写入。核心是「最长的词条优先 + 唯一前缀兜底 + 歧义只报告不选择」。
具体规则写在 `README.md` 第 5 节，测试逐条覆盖。

## 3. 验证结果（实测）

### 3.1 词表规模

```
terms.json                148,684 字节 / 5,555 行
术语                       122
  按类别    开局 49 / 战术 22 / 杀法 13 / 战略 13 / 残局 12 / 规则 10 / 阶段 3
  按类型    概念 70 / 开局体系 28 / 开局变例 21 / 阶段 3
别名        中文 105 / 英文 37
关系边      broader 35 / related 10（对称后计 5 对）
歧义标记    strategy.tempo（先手）
数据包核对  开局名 49 条 ✅ / 主题 ID 49 条，其中 44 条在包内、5 条不在
别名冲突    0
```

5 条「只在项目 `THEME_CN` 里、数据包中没有」的主题：
`shortCastling`、`longCastling`、`overloading`、`supportMate`、`perpetualCheck`。
它们仍可当检索词用（项目的知识点与题库都按这些 ID 存），但 `links.theme_in_package = false`、
`provenance.en.origin = human_maintained`，不会被冒充成数据包验证过的条目。

### 3.2 测试

```
python -m unittest discover -s experiments/phase5_parallel/chess_terms -p "test_*.py" -v
Ran 58 tests in 0.140s
OK
```

分布：词表完整性 13 条、正常命中 15 条、歧义 7 条、约束保留 5 条、误命中 9 条、边界 9 条。
（要求 ≥30 条。）

几条关键的实测输出：

| 输入 | 命中 | 说明 |
| --- | --- | --- |
| `西班牙开局的牵制和击双` | `opening.spanish`, `tactic.pin`, `tactic.fork` | 中英双语 + theme + kp 同时给出 |
| `只查本地：西西里防御的牵制` | 同上两类；`scope=local`，`constraints` 原样保留 | 「只查本地」不出现在任何检索词里 |
| `菲利多尔` | `endgame.philidor` + `prefix_of_other_term` 歧义（候选含 `opening.philidor_defense`） | 同名概念不替你选 |
| `菲利多尔局面` / `菲利多尔防御` | 分别唯一命中残局 / 开局 | 加了限定词就能消歧 |
| `印度` | `opening.indian`（唯一前缀）+ `common_substring` 歧义（尼姆佐/王翼/后翼印度） | 前缀兜底 + 提示其他可能 |
| `王翼` | 无命中 + `common_substring` 歧义 + `unrecognized` | 三个术语的公共部分，不猜 |
| `双象` vs `双象杀` | `strategy.two_bishops` vs `mate.double_bishop` | 最长优先，互不串味 |
| `后翼弃兵` | 只命中 `opening.queens_gambit` | 不会被拆出「弃兵」 |
| `pinned piece` / `forklift` / `workspace settings` | 无命中 | 词边界生效 |
| `Ｒｕｙ　Ｌｏｐｅｚ` | `opening.spanish` | NFKC 归一化 |
| `RUY LOPEZ` | `opening.spanish`，`matched_alias` 保留用户原始大小写 | span 对齐原句 |

## 4. 失败、限制与未验证项

### 4.1 明确的能力缺口

1. **不支持繁体**。`納道爾夫` 不命中（表内只有简体）。这是刻意的：加繁体映射需要
   可靠的繁简对照，本任务没有可靠来源，因此保留原文并计入 `unrecognized`。
   测试 `test_traditional_chinese_is_not_translated` 固化了这一行为。
2. **不做拼音/错别字模糊匹配**。`xibanya`、`西班牙开据` 都不会命中；
   同音纠错属于既有 `src/term_fix.py` 的职责，本模块没有复制它的正则。
3. **不做上下位推理**。查「西西里防御」不会自动把 400 个变例变成检索词——
   只有 `matches[].relations.narrower` 作为提示交给调用方。
4. **前缀兜底只对中文、且只接受唯一前缀**。英文 `sicil` 不会命中 `Sicilian Defense`。
5. **展开词不排序、不按相关性加权**。`search_terms` 的顺序是「命中顺序 + 词条内固定顺序」，
   没有任何统计依据；调用方若要排序必须自己定规则。
6. **未与真实检索链接对接**，因此**没有任何召回率/精确率数据**。本任务禁止改正式搜索逻辑，
   所以只验证了「函数输出符合协议」，没有验证「展开后检索效果更好」。这是本次最大的空白。

### 4.2 已知不精确处（已标注在 `note` 里）

* `strategy.tempo`（先手）语义确实双关，已设 `ambiguous: true`，查询时会给
  `term_flagged` 提示；本任务没有能力判断上下文。
* `strategy.passed_pawn`（通路兵）**故意不绑定** Lichess 主题 `advancedPawn`：
  项目 `THEME_CN` 把 `advancedPawn` 译作「通路兵」，但 Lichess 的 `advancedPawn`
  指「深入对方阵地的兵」，与该概念不同。这是一处**项目既有译名与数据源语义的偏差**，
  只记录、未修改（`src/` 只读）。
* `opening.rossolimo`：项目 `openings.py` 写「罗斯索利莫」，通行译名是「罗索利莫」，
  两个都收为别名，主名取通行译法，`provenance.zh.origin = human_maintained`。
* `opening.grunfeld`：中文教材多把格林菲尔德归入「印度防御」大类，但 Lichess 数据里
  它是独立体系，因此用 `related` 而非 `broader`，`note` 里写明理由。
* `opening.slav` / `semi_slav` / `tarrasch` 都挂在 `opening.queens_gambit` 下，
  这是「1.d4 d5 2.c4」的结构归类，不是所有教材都这么分，`note` 已注明。
* 词表刻意**没有**收录长尾：`Budapest Gambit`（数据包中不存在精确名）、`Colle System`
  （只有变例行）、`Bongcloud`、`Grob` 等冷门/玩笑开局，以及 `operaMate`、`morphysMate`
  等中文译名不统一的杀法。共 122 条，宁缺毋滥。

### 4.3 数据包侧观察（未修改，仅记录）

* `raw/themes/source.xml` 只有 77 条，是 Lichess 主题表的子集。
* `src/knowledge.py` `THEME_CN` 存在两个键指向同一中文名：
  `longCastling` 与 `castling_long` 都是「长易位」，后者疑似历史残留。本任务未改动。

## 5. 词表维护说明与覆盖范围

**覆盖范围**（122 条）：

* 战术 22：击双、牵制（含绝对/相对）、串击、闪击、闪将、双将、白吃子、消除保护、
  引离、引入、过渡着、腾挪、拦截、过载、X 光、弃子、困子、静着、防守着、双重攻击。
* 战略 13：兵形及其四种弱点/优势（孤兵、叠兵、落后兵、通路兵）、前哨、弱格、
  开放线、半开放线、双象、主动权、先手、空间。
* 残局 12：对王、关键格、卢塞纳、菲利多尔、堡垒、长将、楚茨旺格，
  以及兵/车/后/象/马五类残局。
* 杀法 13：一步/两步/三步杀、底线杀、闷杀、阿拉伯杀、阿纳斯塔西娅杀、博登杀、
  燕尾杀、钩子杀、杀箱、支撑杀、双象杀。
* 规则 10：将军、将杀、易位（含长短）、吃过路兵、升变、低升变、逼和、和棋。
* 开局 49：28 个体系（意大利、西班牙、苏格兰、四马、俄罗斯、西西里、法兰西、
  卡罗康、斯堪的纳维亚、后翼弃兵、伦敦、印度、格林菲尔德、卡塔兰、列蒂、英国式、
  荷兰、别诺尼、阿廖欣、维也纳、王翼弃兵、菲利多尔、皮尔茨、现代、特罗姆波夫斯基、
  后兵、王翼印度进攻、尼姆佐维奇）+ 21 个变例（拒绝/接受后翼弃兵、斯拉夫、半斯拉夫、
  塔拉什、双马防御、炸肝、埃文斯弃兵、柏林、莫菲、纳道尔夫、龙式、阿拉平、罗索利莫、
  温纳维尔、潘诺夫、尼姆佐/王翼/后翼印度、波戈印度、本柯）。

**新增术语的流程**：

1. 在 `build_terms.py` 的 `TERMS` 里加一条 `T(...)`。
2. 若是开局，必须写 `dataset="<TSV 里的完整名字>"`；生成时找不到同名行就会失败，
   逼你先去数据包里确认名字，而不是凭印象。
3. 中文名若与 `THEME_CN`/`KPS`/`openings.DATA` 完全一致，会自动标为项目原文；
   否则默认「人工维护」，不要手改 `terms.json` 里的 origin。
4. 变例一律 `broader="opening.<体系>"`；体系名与变例名不能互为别名（生成时会报错）。
5. 别名下限：中文 ≥2 字、英文 ≥3 字符。加单字别名会让 `马`/`象` 这种词误命中。
6. 改完跑 `build_terms.py` + 测试；两者都绿才算加完。

## 6. 新增/修改文件清单

新增（全部在隔离目录内，未触碰 `src/`、`web/`、`tests/`、依赖文件、数据库）：

```
experiments/phase5_parallel/chess_terms/README.md
experiments/phase5_parallel/chess_terms/REPORT.md
experiments/phase5_parallel/chess_terms/terms.json          （122 条术语，148,684 字节）
experiments/phase5_parallel/chess_terms/build_terms.py      （生成器 + 数据包交叉校验）
experiments/phase5_parallel/chess_terms/query_expand.py     （expand_query + CLI）
experiments/phase5_parallel/chess_terms/test_query_expand.py（58 条测试）
experiments/phase5_parallel/chess_terms/_scratch/survey.py      （调研：项目词表）
experiments/phase5_parallel/chess_terms/_scratch/survey2.py     （调研：THEME_CN / 主题 XML）
experiments/phase5_parallel/chess_terms/_scratch/survey3.py     （调研：开局体系统计）
experiments/phase5_parallel/chess_terms/_scratch/survey4.py     （校验：候选开局名）
experiments/phase5_parallel/chess_terms/_scratch/survey5.py     （校验：精确名称）
experiments/phase5_parallel/chess_terms/_scratch/probe.py       （人工探针）
experiments/phase5_parallel/chess_terms/_scratch/stats.py       （报告取数）
experiments/phase5_parallel/chess_terms/_scratch/*.txt          （上述脚本的文本输出）
```

修改：无。`src/`、`web/`、`tests/`、`data/`、依赖文件均未改动，未运行迁移或数据导入。

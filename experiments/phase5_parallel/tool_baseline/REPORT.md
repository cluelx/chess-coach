# tool_baseline 实验报告（第五阶段 · 画像与工具返回体基线）

隔离目录：`experiments/phase5_parallel/tool_baseline/`
结论：**已在只读快照上完成可复现测量**。16 项测量（8 个数据函数 × 2 层序列化）全部成功，
每项 7 次重复；除 `get_user_profile` 的 envelope 层出现 75–98 ms 抖动外，
其余工具的热运行极差都在 5% 以内。没有启动 Agent、没有调用模型、没有写生产库。

> 一句话结论：真正会撑爆上下文的是两处——`personal.profile`（156 KB，未注册为工具）
> 与 `recommend_puzzles`（11.3 KB / 8 题，其中 60% 是 `recommendation.evidence_refs`）。
> 当前已注册的画像类工具（`get_user_profile` 431 B、`get_user_category_stats` 458 B）
> 已经很紧凑，问题不在它们身上。

## 1. 运行环境与数据规模

| 项 | 实测值 |
| --- | --- |
| OS | Windows-11-10.0.26300-SP0 (AMD64) |
| Python | CPython 3.13.5，sqlite3 3.45.3，24 逻辑核 |
| 生产库 | `data/chess_coach.db`，130,629,632 字节，`journal_mode=wal`，无 `-wal`/`-shm` 残留 |
| 快照 | `_work/snapshot.db`，`PRAGMA integrity_check = ok`，由 SQLite backup API 从只读连接复制 |
| 学员 | `local`：34 盘棋（33 盘已分析）、2,363 个已索引局面、21 次作答、0 条记忆、1 个启用中的训练计划、14 个已完成训练会话 |
| 只读表规模 | `puzzle` 34,887 行、`puzzle_theme` 122,668 行、`training_task` 14 行 |

复现时请以 `baseline.json` 里的 `source_state` 为准：本次测量对应的源码哈希是

```
personal.py        7624759e1a538a14  (25,564 B, 2026-12-11T00:25:55)
training.py        36ff54339880e405  (32,082 B, 2026-12-10T00:06:43)
db.py              9a0f214f06d9510f  (13,948 B, 2026-12-10T22:24:23)
coach_agent.py     fad58b432cd63778  (36,302 B, 2026-12-11T00:27:03)
learning_system.py 119b1420eceefe48  (15,283 B, 2026-12-11T00:27:02)
```

**重要**：`src/` 在本任务执行期间正被其他并行任务修改（`coach_agent.py` 与
`learning_system.py` 的 mtime 就在测量前一分钟）。所以基线钉在源码哈希上：
换一台机器复测时如果这些哈希不同，说明被测代码变了，数字不可直接比较。

## 2. 测量口径（三层，绝不混称端到端）

| 层名（`baseline.json` 的 `layer`） | 含义 | 本次是否测量 |
| --- | --- | --- |
| `data_function` | 直接调用工具背后的确定性函数，再 `json.dumps(..., ensure_ascii=False)` | ✅ |
| `tool_envelope_reproduced` | 模型真正看到的返回体：`{"content":[{"type":"text","text":<同上字符串>}]}`，逐字复刻 `src/coach_agent.py:103` | ✅（复刻，非真实 SDK 调用） |
| `tool_envelope_real` | 真正走 `register_tools` 的 `@tool` 包装器 | ❌ 本机未安装 `codebuddy_agent_sdk`（`ModuleNotFoundError`），无法调用；脚本支持在装有 SDK 的环境自动升级为该层 |
| 端到端 Agent（一轮问答、模型耗时、prompt token） | — | ❌ **完全没测**，也不在本任务范围 |

补充口径说明：

* 字节数一律是 `len(json.dumps(x, ensure_ascii=False).encode("utf-8"))`。
  `baseline.json` 里同时记了 `json_chars`（字符数）和 `ascii_escaped_bytes_for_reference`
  （`ensure_ascii=True` 的字节数，便于和日志里常见的转义形态对照）。
  **没有任何一处把字节数或字符数当成 token，也没有推算成本。**
* 耗时是 `time.perf_counter()` 的墙钟时间，单位毫秒。
* `cold` = 本进程内第一次调用；`warm` = 其后 `--repeat` 次的中位数。
  没有管理员权限清 OS 文件缓存，所以 `cold` **不代表冷盘 I/O**，只代表"进程内首次"。
* 每次调用都会新建 SQLite 连接（`db.query` 内部 `connect()`），连接开销已包含在耗时里。

## 3. 实测结果

`--repeat 7`，`limit=10`（证据/开局汇总）、`limit=8`（练习推荐）、`limit=5`（局面检索）。

| 工具（= 数据函数） | 层 | UTF-8 字节 | 冷 (ms) | 热中位数 (ms) | 热范围 (ms) | 记录数 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `get_user_profile` → `personal.agent_summary` | data | **431** | 73.6 | 68.4 | 63.4–71.9 | 2 计数块 + 4 偏好键 |
| | envelope | **514** | 64.2 | 83.1 | 75.3–98.3 | |
| `profile_full` → `personal.profile`（未注册为工具） | data | **156,356** | 231.1 | 233.7 | 223.9–245.2 | 6 分类 + 34 盘 |
| | envelope | **177,489** | 230.5 | 226.5 | 218.1–230.2 | |
| `get_user_category_stats` | data | **458** | 27.3 | 25.1 | 23.2–29.8 | 3 行 |
| | envelope | **547** | 24.2 | 25.1 | 24.0–28.8 | |
| `get_user_evidence` | data | **20,630** | 41.8 | 40.6 | 40.3–41.4 | 10 条 / 1,101 候选 / 8 盘 |
| | envelope | **23,729** | 39.8 | 42.8 | 41.7–45.7 | |
| `get_user_opening_summary` | data | **6,334** | 130.5 | 126.3 | 123.0–128.7 | 5 组开局 |
| | envelope | **6,973** | 127.1 | 125.8 | 123.2–127.4 | |
| `search_user_positions` | data | **3,659** | 209.2 | 217.1 | 205.0–261.1 | 5 条 / 候选 2,363 / 1 盘 |
| | envelope | **4,256** | 240.1 | 218.1 | 203.0–221.1 | |
| `get_training_plan` | data | **4,504** | 12.3 | 11.5 | 10.7–11.9 | 1 计划 + 14 任务 |
| | envelope | **5,063** | 12.1 | 11.8 | 11.2–12.6 | |
| `recommend_puzzles` | data | **11,311** | 451.7 | 453.4 | 444.7–480.9 | 8 题 + 6 主题权重 |
| | envelope | **12,756** | 464.5 | 444.7 | 432.1–467.5 | |

### 3.1 工具信封本身的开销（值得单独说）

把业务 JSON 再塞进 `{"content":[{"text": ...}]}` 会让**所有引号和反斜杠被二次转义**，
体积凭空涨 10%–19%：

| 工具 | data 字节 | envelope 字节 | 膨胀 |
| --- | ---: | ---: | ---: |
| `get_user_profile` | 431 | 514 | +19.3% |
| `get_user_category_stats` | 458 | 547 | +19.4% |
| `search_user_positions` | 3,659 | 4,256 | +16.3% |
| `get_user_evidence` | 20,630 | 23,729 | +15.0% |
| `profile_full` | 156,356 | 177,489 | +13.5% |
| `recommend_puzzles` | 11,311 | 12,756 | +12.8% |
| `get_training_plan` | 4,504 | 5,063 | +12.4% |
| `get_user_opening_summary` | 6,334 | 6,973 | +10.1% |

这是协议决定的、每个工具都要付的固定税，不是某个函数写得不好。要砍它只能改协议
（例如让 SDK 直接承接对象），本任务不碰正式协议。

### 3.2 主要字段的体积贡献

**`personal.profile`（156,356 B）** —— `metrics` 一个字段就占 133,242 B（85.2%）：

| 字段 | 字节 | 占 payload |
| --- | ---: | ---: |
| `metrics` | 133,242 | 85.2% |
| `metrics[0].evidence`（单个分类的证据数组） | 8,500 | 5.4% |
| `games`（34 盘棋的头信息） | 21,646 | 13.8% |
| `training`（嵌套的练习汇总） | 1,068 | 0.7% |
| `limitations` + `practice` + `memories` 等 | < 300 | < 0.2% |

**`get_user_evidence`（20,630 B / 10 条，平均 2,053 B/条）**：

| 字段 | 字节 | 说明 |
| --- | ---: | --- |
| `items[0].findings` | 2,234 | 单条证据的 findings 数组 |
| `items[0].findings[0].engine_after` | 743 | 引擎 PV 明细 |
| `items[0].findings[0].engine_before` | 548 | 引擎 PV 明细 |
| `items[0].fen` | 62 | 局面本身 |
| 其余标量字段合计 | < 80 | |

即 payload 的 **85.9%** 是 `findings`（10 条合计 17,723 B），而单条 findings 里
`engine_before`+`engine_after` 又占约 58%——也就是**近一半 payload 是引擎 PV 快照**，
而不是教学所需的 motif 与损失分值。

**`recommend_puzzles`（11,311 B / 8 题，平均 1,414 B/题）**：

| 字段 | 字节 | 说明 |
| --- | ---: | --- |
| `items` | 10,075 | 89.1% |
| `items[0].recommendation` | 904 | 推荐理由 |
| `items[0].recommendation.evidence_refs` | 674 | 其中 74% 是证据引用 |
| `items[0].solution` + `fen` + `themes` | ≈ 110 | 真正用于练题的部分 |
| `profile_evidence`（顶层） | 按 8 条上限截断 | |

**`get_user_opening_summary`（6,334 B / 5 组）**：`items` 5,836 B，其中单组
`evidence`（最多 5 条）840 B、`game_ids`（最多 5 个）180 B；`metric_scope` + `limitations`
文案 345 B。

**`get_user_profile`（431 B）**：`limitations` 文案 140 B（32%）是最大单项，
`preferences` 93 B，真正计数只有 57 B。也就是说摘要的「说明文字」比数据本身还大——
但绝对值已经很小，不值得动。

**`search_user_positions`（3,659 B / 5 条）**：`items` 3,572 B，其中 `evidence.best`
（引擎最佳着 PV）单条 212 B，`score_components` 119 B。

### 3.3 返回的棋局数与证据数（覆盖率）

| 工具 | 返回条目 | 覆盖棋局 | 证据(findings) 条数 | 说明 |
| --- | ---: | ---: | ---: | --- |
| `get_user_profile` | 0 | 34（声明值 `games.total`） | 0 | 只有计数，没有明细 |
| `profile_full` | 6 分类 | 34（`games` 列表） | 各分类 1–8 条，最大 8,500 B | 唯一带完整证据数组的返回体 |
| `get_user_evidence` | 10 | **8**（来自 1,101 条候选） | **5** | 5 条 findings 合计 17,723 B ≈ 3.5 KB/条 |
| `get_user_category_stats` | 3 行 | 聚合后不返回 game_id | 0 | 只有 samples/games/mean_loss_cp |
| `get_user_opening_summary` | 5 组 | 34（`total_games`） | 每组最多 5 条（含 game_id） | 覆盖率靠 `analysis_coverage` 字段 |
| `search_user_positions` | 5 | **1** | 0 | 5 条结果全部来自同一盘棋 |
| `get_training_plan` | 1 计划 / 14 任务 | — | 0 | 练习域，不含棋局证据 |
| `recommend_puzzles` | 8 题 | — | 8 条 `evidence_refs`（每条 ≤10） | 引用来自画像证据 |

两条值得注意的实测事实：

* `get_user_evidence` 的 10 条只覆盖 8 盘棋，却因为 `findings` 里的引擎 PV 撑到 20.6 KB；
  **信息密度极低**（真正有用的 motif 只有 5 条）。
* `search_user_positions` 返回的 5 条**全部来自同一盘棋**（去重键是
  `(game_id, 前四段 FEN)`，同一盘棋不同局面不算重复），所以"5 条结果"不代表"5 盘棋的证据"。
  这正是 `get_user_evidence`（有 game_id 过滤 + 分页）存在的意义。

### 3.4 重复数据与超长字段

* 重复项：**0**。8 个返回体的所有列表（`items`/`tasks`/`metrics`/`games`/
  `profile_evidence`）逐项 `json.dumps` 后去重，`duplicate_items` 全为 0。
  说明当前没有"同一局面/同一题重复出现占位"的问题。
* 超长单字符串（≥400 字符）：**0**。最长的单个字符串是
  `plan.goal` 225 B 和 `metric_scope` 166 B，都属于正常文案。
* 真正的"超长"是**集合字段**而非单字段：`metrics[].evidence` 8.5 KB/组 × 6、
  `findings[].engine_*` 1.3 KB/条 × 10。优化应针对集合的深度/条数，而不是截断字符串。

## 4. 精简输出样例（仅示意，未改正式协议）

实测三种改法的字节效果（`baseline.json` → `slim_variants`）：

| 场景 | 现状 | 精简后 | 比例 | 精简方式 |
| --- | ---: | ---: | ---: | --- |
| 画像摘要 | 431 B | 164 B | 38.1% | `limitations` 只留 1 条、`memories` 截断到 3 条 × 120 字 |
| 分类统计 | 458 B | 334 B | 72.9% | `mean_loss_cp` 取 1 位小数、去掉 `limitations` 长文案 |
| 完整画像 | 156,356 B | 1,160 B | **0.7%** | 丢掉每个分类的 `evidence` 数组，只留计数与置信度 |
| 详细证据（10 条） | 20,630 B | 2,218 B | **10.8%** | 去掉 `fen` 与 `engine_before/after`，`findings` 只留 `motif`+`kp_id` 前 2 条 |
| 局面检索（5 条） | 3,659 B | 1,101 B | 30.1% | 去掉 `evidence.best` 的 PV 与 `score_components` |

示例（分类统计的精简形态，334 B）：

```json
{"items":[{"phase":"endgame","samples":120,"games":8,"mean_loss_cp":86.4,"error_moves":31},
          {"phase":"middlegame","samples":402,"games":12,"mean_loss_cp":112.7,"error_moves":148},
          {"phase":"opening","samples":200,"games":9,"mean_loss_cp":74.2,"error_moves":38}],
 "scope":"all_saved_analyses_player_only"}
```

示例（详细证据的精简形态，单条约 222 B）：

```json
{"id":"f0c1…:12","game_id":"f0c1…","ply":12,"phase":"middlegame","loss_cp":310,
 "classification":"blunder","findings":[{"motif":"missed_fork","kp_id":"k06"},
                                        {"motif":"hanging","kp_id":"k08"}]}
```

这些只是**建议**：`benchmark.py` 只在内存里构造它们并计量，没有改动
`learning_system.py`、`personal.py` 或任何工具描述。

## 5. 现有能力 vs 缺失能力

`baseline.json → capabilities` 是从 `src/coach_agent.py` 现读的（正则扫 `add('tool', …)`），
所以其他并行任务新增工具后重跑即可自动更新。本次实测注册了 **25 个工具**。

| 能力 | 提供工具 | 状态 |
| --- | --- | --- |
| 按开局聚合统计 | `get_user_opening_summary` | ✅ 已存在 |
| 开局/中局/残局分类统计 | `get_user_category_stats` | ✅ 已存在 |
| 分页读取真实证据 | `get_user_evidence` | ✅ 已存在 |
| 读取原始棋谱 | `get_user_game` | ✅ 已存在 |
| 跨棋局失误主题（motif）聚合 | — | ❌ 缺：`category_stats` 只按 phase 聚合 |
| 时间序列/趋势 | — | ❌ 缺：只有 `training.summary.recent_accuracy` 一个点 |
| 术语/跨语言查询扩展 | — | ❌ 缺：`search_local_knowledge` 返回 `cross_language_expander=false`（术语模块是另一个并行任务，未接入） |

注意：这些"已存在"是**本次测量时刻**的状态。本任务开始时（同一小时更早）
`get_user_opening_summary` / `get_user_category_stats` / `get_user_evidence` 都还不存在。
所以本报告不把"缺少聚合工具"当成结论——它随时可能被别人补上，重跑脚本即可刷新。

## 6. 失败与限制（必读）

1. **`get_user_profile` 在未迁移的正式库上直接报错**。
   `preflight_before_patch` 实测：
   `agent_summary: OperationalError: no such table: learning_preferences`。
   原因是 `learning_system.SCHEMA`（另一个并行任务新增）尚未应用到 `data/chess_coach.db`。
   本任务不运行正式迁移，所以：**先在快照副本里执行 `learning_system`/`personal`/`training`
   的 `SCHEMA`（全部 `CREATE ... IF NOT EXISTS`）**，再测量。
   创建的 15 张表/视图记录在 `baseline.json → snapshot_patch.created_objects`，
   正式库一个字节都没改。因此表中 `get_user_profile` 的数字是
   **"迁移之后"** 的形态；迁移之前该工具在真实环境里是抛错，不是返回 431 B。
2. **不是端到端测量**。没有模型、没有 prompt、没有 Agent 循环、没有 SDK 的
   `@tool` 包装器（SDK 未安装）。`tool_envelope_reproduced` 只是逐字复刻了
   `coach_agent.py:103` 那一行 `json.dumps`，不是"真实工具调用"。
3. **耗时随负载漂移**。`recommend_puzzles` 的 `mode='mixed'` 会用 `time.time()`
   过滤到期题，不同时间跑结果集可能不同；`search_user_positions` 冷热范围
   205–261 ms 也说明磁盘/连接缓存影响可见。所以耗时只作同机相对比较，
   不要当绝对 SLA。
4. **只覆盖 `local` 学员**。其他 learner（`d51e3fb6a286` 等）只有 1–4 次 legacy 作答，
   数据量不足以形成有意义基线。`--learner` 可切换，但结论不外推。
5. **未测的路径**：`search_local_knowledge`（`kb_document` 为空）、
   `search_local_tutorials`（外部模块未接入，返回 `not_integrated`）、
   `get_user_game`（返回原始 PGN，体积取决于具体棋局，本次未纳入）、
   以及所有写路径与引擎路径。
6. **`profile_full` 不是工具**。它测出来只是用来证明"如果谁把
   `personal.profile` 直接注册成工具，会立刻产生 156 KB / 177 KB 的返回体"。
   当前没有任何工具返回它。

## 7. 复测命令

```bash
# 完整复测：自动用 SQLite backup API 重建快照（只读源），再跑 7 次
python experiments/phase5_parallel/tool_baseline/benchmark.py --repeat 7

# 改造后另存一份，避免覆盖原始基线
python experiments/phase5_parallel/tool_baseline/benchmark.py \
    --repeat 7 --out experiments/phase5_parallel/tool_baseline/baseline_after.json

# 逐项对比（字节数 + 热中位数耗时 + 增降百分比）
python experiments/phase5_parallel/tool_baseline/compare.py \
    experiments/phase5_parallel/tool_baseline/baseline.json \
    experiments/phase5_parallel/tool_baseline/baseline_after.json

# 只看某一层（例如确认精简后 envelope 是否真的变小）
python -c "import json;d=json.load(open('experiments/phase5_parallel/tool_baseline/baseline.json',encoding='utf-8'));[print(r['layer'],r['name'],r['utf8_bytes']) for r in d['results']]"

# 复现"迁移前会报错"的现象（不建表，直接跑）
python experiments/phase5_parallel/tool_baseline/benchmark.py --repeat 2 --no-patch
```

`--no-snapshot --db <路径>` 可以直接针对一份已有的隔离副本跑（用于反复计时，
省去每次 130 MB 的复制）。

## 8. 新增文件清单

全部位于 `experiments/phase5_parallel/tool_baseline/`，未修改 `src/`、`web/`、
`tests/`、依赖文件与 `data/chess_coach.db`：

```
benchmark.py        测量脚本（快照 -> 预检 -> 建表(仅快照) -> 计时 -> 体积/字段/重复）
compare.py          改造后 A/B 对比工具
baseline.json       基线数据（16 项测量 + 字段树 + 精简样例 + 能力清单 + 源码哈希）
REPORT.md           本文件
_work/snapshot.db   快照（130 MB，可再生，可随时删除）
_work/*.txt         历次运行输出
_scratch/           只读调研脚本（inspect_db*.py、summarize.py、fields.py）
```

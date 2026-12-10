# 个性化国际象棋 AI 教练：集成前代码审计

审计日期：2026-12-09（Asia/Shanghai）。项目根目录：`D:\py\chess-projects\chess-coach`。以下项目内路径均相对此目录；同级项目和本机安装路径明确写出。

## 1. 范围、依据与结论

已提取并阅读全文 `国际象棋个性化AI教练_需求与集成方案.docx` 的 OOXML 正文及表格内容，按其中阶段 0 审计。本文不评价 Word 排版。需求中的工具名、四库设计及后续模块均是目标设计，不能当成已实现接口。

本次仅新增本报告；未改代码、配置、测试、历史数据，未安装依赖、下载数据、登录账号、调用模型、启动应用或进行引擎搜索。SQLite 使用 URI `mode=ro`，并设置 `PRAGMA query_only=ON`；未通过应用数据库包装层访问，因为该包装层会提交事务。检查开始时已有大量已修改及未跟踪文件，包括引擎、复盘、前端、SDK、视频和测试，本报告针对当前工作区快照，不把这些改动归因于本次审计。

**结论：可以在现有项目上增量集成，但目前不是完整的个性化教练。** 棋盘、复盘、概念生命周期、题库、计划、SDK 对话、视频解析适配及教程页面均有实现；用户画像证据链、通用历史局面索引、持久任务队列、统一会话、常驻侧栏上下文与受控 UI 指令尚缺。优先解决分析数据契约和保存边界，再接 Agent，避免让模型依赖展示文本或失真的工具描述。

主要集成前问题：

1. `engine.analyse_positions()` 即使请求 MultiPV，也只读取 `info[0]`，PV 截断至 8 半步；MCP `analyse_position()` 的“前三候选”描述与结果不符。
2. Decode 有两条逐局面重新搜索的最佳应对主线及采样分支，但不等于完整 UCI 搜索原始数据；Decode 缓存也没有与历史复盘建立稳定关系。
3. `move_explanation._explain()` 在将杀结果分支清空 `motifs` 和 `round_events[*][*].concepts`；`concept_analysis` 仍保留，不应把前者称为无损原始证据。
4. 默认 `python` 缺 SDK；实际已安装 SDK 的解释器在 `sdk-demo\.venv`。SDK 固定模型配置、CLI 模型列表和历史产物可核对，但当前账号鉴权、额度及真实取消效果本次未调用验证。
5. 现有视频 Agent 可直接执行下载/转写；工具说明和提示词不能替代需求要求的确认机制。

## 2. 后端、前端及模块改造矩阵

主入口 `run.py` 启动 `src.app:app`，监听 `127.0.0.1:8765`，`reload=False`，端口已占用则退出。`src/app.py` 在导入时配置日志、初始化 SQLite、初始化 coach 表并确保本地学员存在，因此本次未导入该模块，也未用 TestClient 启动它。

| 模块 | 当前真实文件、函数/类与入口 | 判断 | 集成改动及依赖 |
| --- | --- | --- | --- |
| FastAPI 主服务 | `src/app.py`：`bootstrap()`、`do_review()`、`attempt()`；包含 learning、sdk_chat、tutorial 路由 | 增加接口 | 保留现有 API；新增模块通过独立 router 接入，服务层避免调用 HTTP 或导入 app 触发初始化 |
| 本地档案 | `src/db.py`：`local_learner_id()`、`ensure_learner()`；`src/auth.py` 为遗留账号实现 | 直接复用 | 继续本地单用户，不新建账号系统；迁移需保留旧 learner_id 的归属 |
| 棋盘 | `web/js/board.js`：`Board`、`setFen()`、`setMarks()`、`setArrows()`、`setOrientation()` | 直接复用 | 增加页面上下文适配器，不让模型直接访问 DOM 或执行 JS |
| SPA 页面/复盘状态 | `web/js/app.js`：`route()`、`viewPractice()`、`viewReview()`、`renderReviewResult()` | 局部修改 | 状态多在函数闭包；导出有限的读取、跳步和选择变化能力，页面切换清理订阅 |
| Stockfish | `src/engine.py`：`analyse_positions()`、`analyse_branch()`、`comparison_positions()`、`extend_review_lines()` | 局部修改 | 保留搜索方法；补齐原始候选保存、评分视角和停止/队列接口 |
| PGN 复盘 | `src/review.py`：`analyze_pgn()`、`_attach_eval()`、`verified_findings()`、`_turning_points()` | 局部修改 | 单盘入口保留；增加幂等导入、版本化分析和双 PV 输出契约 |
| 概念分析 | `src/move_explanation.py`：`explain()`、`_ranked_concepts()`；`src/coach_analysis.py`：`overview()`、`build()` | 增加接口 | 在现有结构外提供标准化证据和节点选择结果，保留完整分析字段 |
| 概念时间语义 | `src/concept_lifecycle.py`：`lifecycle()`、`settlement()`、`material_validation()`；`src/concept_policy.py`：`policy()`、`position_key()` | 直接复用 | 保留 pending/unknown、验证范围及规则版本；选点不能把单变化验证升级为普遍证明 |
| 静态特征与可视化 | `src/review_features.py`：`Features`、`inspect_static()`；`src/review_evidence.py`：`library()`；`web/review-lab/features.js` | 增加接口 | 21 个静态规则可视化，9 个候选走法类规则 deferred；复用 squares/relations，不承诺全部 30 个概念都有空间见证 |
| 变化树与概念回放 | `web/js/variation-tree.js`：`VariationTree()`；`web/js/concept-timeline.js`：`marks()`、`decorate()`；`web/js/app.js`：`renderDecodeTree()`、`playLineOnBoard()` | 局部修改 | 默认只投影两条主线和少量节点；完整分支保留在诊断视图 |
| 分析展示 | `web/js/coach-analysis.js`：`render()`、`renderCompact()`；`web/js/coach-workspace.js`：`showEvidence()` | 局部修改 | 已有概览、概念表、完整分析折叠；仍需每条 PV 的 1–3 个关键节点和高亮联动 |
| 题库/练习 | `src/puzzles.py`：`pick()`、`to_client()`、`sample_for_review()`；`src/db.py`：`record_attempt()`、`kp_progress()` | 局部修改 | 复用主题、难度和错题抽样；补逐步答题事件、错误类型、个人复习题及调度 |
| 相似题 | `src/similar.py`：`signature()`、`proves_mate()`、`index()`、`recommend()`；`/api/analysis/similar` | 直接复用（限定用途） | 现有是一至三步杀的高精度题库匹配；不能替代历史兵形、战略结构检索 |
| 学习计划 | `src/coach.py`：`load()`、`request()`、`store()`、`complete()`、`resume()` | 局部修改 | 已存 goals/plan/long_plan/conversation/versions；增加训练反馈和用户确认后应用的计划变更 |
| SDK Agent | `src/sdk_chat.py`：`chat()`、`stop_run()`；`src/sdk_tools.py`：`register_tools()` | 局部修改 | 复用 SDK 和轨迹，不直接把视频搜索提示词作为通用教练；补画像、分析、检索工具和会话关联 |
| 遗留助手/CLI | `src/learning.py`：`chat()`、`chat_stream()`、`load_settings()`；`src/codebuddy.py`：`request()`、`stream()`、`stop()`；`src/mcp_server.py`：`call_tool()` | 增加适配接口 | 与 SDK 通道并存，不等同同一会话/配置；先抽取共用确定性工具，再逐步统一入口 |
| 用户画像/长期记忆 | 目前只有 learner/kp_state、`coach.load()` 的近期摘要统计 | 需要新建 | 新增事件、统计、推断、用户确认信息及证据关系，提供查询/编辑/删除/撤销 |
| 知识检索 | `src/knowledge.py` 静态课程；`src/openings.py`：`identify()`；`mcp_server.search_local_materials()` | 增加接口 + 新建索引 | 先保留现有精确/关键词查询；新建资料清洗、chunk、来源与 FTS5 索引 |
| 历史局面检索 | 当前无用户局面实体及索引 | 需要新建 | 从保存 PGN 生成稳定 game/position IDs 和结构化特征，后续再评估向量召回 |
| 视频教程 | `src/tutorial_page.py`：`build_data()`、`ensure_page()`、`render_page()`；`src/tutorial_align.py`：`build_alignment()` | 增加接口 | 已有教程产物；新建片段检索和学习记录，保留 pending 与对齐限制 |
| 视频采集/识谱 | `src/video_intake.py`：`acquire()`；`src/parser_tool.py`：`parse_video()`；`src/material_tools.py`：`acquire_materials()` | 局部修改 | 算法保留在独立项目；通过确认任务包装，不在轻量对话中默认下载/解析 |
| 任务队列 | `sdk_chat.ACTIVE_RUNS`、`asyncio.create_task()`、进程适配器 | 需要新建持久层 | 现有仅进程内运行表，无通用排队、确认票据、持久重试、幂等和恢复策略 |
| 常驻教练侧栏 | `web/js/sdk-chat.js` 已有独立对话界面；`web/index.html` 加载该脚本 | 需要新建外壳 + 复用聊天组件 | 在 SPA 页面容器外建立常驻宿主，接入上下文和受控指令，移动端用抽屉 |
| 开发者模式 | `src/agent_trace.py`：`build_trace()`；SDK trace 路由及前端轨迹弹窗 | 增加接口 | 复用运行轨迹和 JSONL，增加证据/画像修订/任务关联；未知内部信息继续标为未知 |

## 3. 复盘变化树、双 PV 与关键概念节点

### 3.1 当前数据结构及保留边界

`review.analyze_pgn()` 用 `chess.pgn.read_game()` 读取一盘棋，只遍历 `game.mainline_moves()`，校验 `game.errors`。不会自动批量读取后面的 PGN 棋局；原 PGN 字符串保存不等于所有变例已经结构化。`player_color=auto` 按双方 Elo 推断较高分一方，是启发式，导入个人历史时应允许明确执棋颜色。

输出包含 `headers/player/moves/final_fen/eval_curve/turning_points/findings/by_kp/focus/stats/engine/analyzed_at`。`moves[i].fen` 是该手之前的局面；`_attach_eval()` 添加 `cp_before/cp_after/mate_before/mate_after/loss/tag`、`best={uci,san,pv,pv_uci,...}`、`pv_after`。因此历史普通复盘可组成：

- 推荐线：`moves[i].best.pv_uci`（首手已包含推荐着）。
- 实战着假设线：`[moves[i].uci, ...moves[i].pv_after]`（之后是引擎应对）。
- 实战真实后续：原 `moves[i:]` 的 UCI 序列，必须单独标识，不能与上一条混用。

限制：`engine.analyse_positions()` 每个输入 FEN 只保留第一候选，SAN/UCI PV 只取 `pv[:8]`，未保留其余 MultiPV、完整 info、实际完成深度、节点数等。分数统一白方视角且做截断/将杀折算。因此当前保存的是加工后的复盘结果，不能称为完整原始引擎数据。`mcp_server.analyse_position()` 虽传 `multipv=3`，仍只得到一项 `lines`；必须先纠正返回结构或工具描述。

Decode 是另一条分析链：`engine.comparison_positions()` 的 `positive` 为推荐着、`negative` 为实战着，每组含 `main/branches/evaluation_cp/evaluation_bounded/forced_mate/forced_loss` 等。`main` 与 branch 行包含 `san/checkpoints/ply_fens/color/terminal/checkmate/mated`。默认两层对手候选数 `(3,2)`，每侧最多产生 6 条采样分支（终局和去重会减少）；先分析 7 回合，需要时扩到 10 回合。

`_review_continuation()` 每个局面重新执行 `_review_main_line()`，并取最优首手串联，深度默认 19；这是连续重新搜索的最佳应对线，不能冒称某次初始搜索返回的完整原生 PV。`initial/history` 校验并保留棋步历史，缓存键也包含历史，避免仅 FEN 丢失重复局面语义。comparison 的评分以根局面行棋方为视角，与普通复盘的白方视角不同，统一接口必须显式记录 perspective。

`move_explanation._explain()` 将采样分支和两条 main 转为 `round_events={positive,negative,main}`；`main[0]` 推荐、`main[1]` 实战。每行包含 `san/events/concepts`。另有 `concept_analysis/quality/search/evaluations`。`coach_analysis.build()` 生成 `coach={schema_version,perspective,before_fen,overview,plans,immediate,impacts,concepts,evidence,summary,limitations}`，证据行有 `id/group/index/san/fens/events/concepts`，相同路径去重。

概念 `lines` 记录 interval、plies、pending、hit；`concept_lifecycle.lifecycle()` 保存出现、持续、消失、重新出现、`validation.status/verified_at_ply` 和 `displayable`。`concept_policy.policy()` 区分 static/dynamic/mixed、immediate/settled/robustness、family 及版本。`coach.concepts[*].moves[*].future` 明确 `scope=sampled_continuations`、`frequency`、`is_probability=False`。这些证据比重新让 LLM 编造理由可靠，可直接复用。

额外数据损失边界：将杀快捷分支会清空 `motifs` 和事件行上的概念；虽然 `concept_analysis` 留存，但后续 `coach.evidence` 对应概念可能为空。建议先保留不可变 raw 结果，再生成展示视图；不必改变将杀优先的用户展示策略。

### 3.2 建议实现双 PV（以下为设计，不是现有接口）

阶段 1 在现有结果外新增版本化 comparison 契约：根 FEN、起始 FEN+历史、review/game/decision ID、执棋方、搜索参数、引擎身份与版本、规则版本、评分视角、状态、两条 line。每条 line 保存 role、首手 UCI、逐步 UCI/SAN/FEN、终局/截断原因、搜索证据引用。固定命名区分 `played_best_response`、`recommended_best_response`、`actual_game_continuation`。

优先复用 Decode 的两条 main，不用 branch 的第一项代替主线。普通复盘的短 PV 可作旧数据兼容显示，但明确“旧版截断数据”，不可悄悄视为新契约的完整结果。实战着等于推荐着时复用 `_same_move()` 语义，显示一条共享线，避免制造不存在的差异；无引擎、终局、非法输入分别返回可解释状态。

前端 `renderDecodeTree()` 目前把 main、positive、negative 全部插入 SAN 前缀树，创建 `{san,ply,parentId,children,isMainline,conceptMarks,markStates}`，ID 按插入索引生成。建议仅给普通视图传入两条 main 的投影，保持现有树组件；全部 sampled branches 和 raw JSON 留在开发者视图。SAN 仅用于显示，稳定标识使用根历史、role 与 UCI 路径，不使用临时树索引做持久引用。

### 3.3 关键节点选择（建议算法）

候选来自两条主线的概念 interval 起点、重新出现点、验证完成点和有重大战术结果的节点；持久概念不应每半步重复占一个名额。先过滤无效/未知证据，pending 单列为待确认，不作为已证实教学结论。

排序综合：概念教学重要性、状态或数值变化幅度、强制将杀/净得子等可核验后果、评分变化（若有节点评分）、用户弱点相关性、证据强度和新颖性；相同 family 与相邻重复状态做去重。当前没有统一的每半步引擎评分曲线覆盖全部 Decode 证据，所以不能声称已具备逐节点评价差；需要时按预算补算并保存，缺失时不虚构。

默认每条 1–3 个节点；不足时不凑数，分数相近时按稳定 ID 排序以便复现。保存 score components、入选理由及原始 evidence IDs；未选节点只是隐藏，不删除。初版没有画像时使用通用权重，后续画像只重排展示，不改写原始概念观察。

点击节点通过 evidence 的 FEN/ply 回放；`Board.setMarks()/setArrows()` 可高亮。空间见证优先取 `review_features.inspect_static()` 的 squares/relations；9 个 deferred 规则不能承诺高亮完整因果链。已有 `ConceptTimeline` 和 `CoachAnalysis` 回调复用，但还需把证据选择、主线角色及高亮串起来。

### 3.4 “保留完整分析”的落地边界

保留三个独立层次：①分析生成的完整 raw 候选/PV/规则观察；②版本化、可追溯的结构化分析；③可重新生成的精简 UI 投影。当前代码尚未满足第①层，不可只改前端就宣称所有数据完整。

`decode_cache.get_or_compute()` 可缓存带 `round_events`、`coach` 且无 quality errors 的结果，键混入所有 src/BinProp Python 源码及引擎文件元数据；这适合失效缓存，不适合永久分析主键。任意源码变化都可能导致旧条目不可直接命中，且没有 review_id/ply 关系。建议增加不可变分析记录与复盘决策关联，缓存独立存在；引擎和规则真实版本、参数、搜索模式明确保存，避免 UI 重排触发昂贵重算。

## 4. SQLite 表结构与历史数据

实测 `data/chess_coach.db` 为 WAL 模式，`PRAGMA user_version=0`。下表是全库行数，不代表当前用户量、有效学习样本量或生产质量。

| 表 | 行数 | 当前字段/用途 | 缺口 |
| --- | ---: | --- | --- |
| puzzle | 34,887 | id/fen/moves/rating/rd/popularity/nb_plays/themes/opening_tags | 并非需求中的约 621.8 万题已入库 |
| puzzle_theme | 122,668 | puzzle_id/theme；theme+puzzle_id 索引 | 无显式外键或唯一关系约束 |
| learner | 50 | id/name/level/created_at | 无证据化画像 |
| attempt | 7 | learner_id/puzzle_id/correct/ms/created_at | 无每步答案、错误分类、提示次数、练习会话、原局面证据 |
| kp_state | 15 | learner_id+kp_id；seen/correct/streak/last_seen/due_at | 知识点级粗粒度间隔，不是个人逐题调度 |
| review_log | 29 | learner_id/created_at/payload JSON 摘要 | 无 game hash、来源、分析版本或批量幂等 |
| review_detail | 2 | review_id/pgn/color/depth/analysis JSON/ply | 大部分旧摘要没有完整 PGN 和分析，不能无损迁移恢复 |
| coach_state | 2 | learner_id/payload JSON | 已有 goals/plan/conversation/long_plan/versions，缺可追溯记忆证据 |
| lesson_read | 0 | learner_id+lesson_id/finished_at | 无视频片段学习记录 |
| local_profile | 0 | singleton/learner_id | 当前回退到 `local` |
| account / session | 3 / 4 | 遗留账号和令牌 | 迁移保留关联，单用户产品无需扩建账号 |
| learning_settings | 1 | id/payload | 与 SDK 硬编码配置独立；不应暴露密钥到新 Agent |
| learning_source_cache | 1 | cache_key/url/payload/parser_version/model_key/created_at/expires_at | 缓存不等于知识库索引 |

源码 `decode_cache.py` 按需创建 `decode_branch_cache(cache_key,payload,created_at)`，但本次实际数据库没有这张表。不能根据代码存在就声称已有持久 Decode 数据。

当前 `local` 档案仅有 1 条 attempt、2 条 review_log、0 条 kp_state、0 条 coach_state。两个 review_detail 各有 70 半步，含 `best` 和 `pv_after`（各 69 步非空），未含 `coach` 分析。29 条摘要中只有 2 条完整记录，缺失部分需用户原始 PGN 才能重算，不应合成历史证据。旧档案迁移需区分用户记录和测试档案。

`db.save_review()` 在同一事务写摘要和明细，但每次直接 INSERT，没有 PGN 去重；`saved_review()` 按 learner_id 查询，`update_review_ply()` 保存停留位置，`delete_review()` 手动删明细。现有 DDL 未声明关系外键，也没有独立迁移版本体系。新增画像若直接按 review_log 次数累计，会把重复导入算成多个样本。

`record_attempt()` 同事务追加 attempt、更新 kp_state；mastery 是准确率和样本数的启发式组合，不是校准棋力或诊断置信度。`/api/attempt` 接收客户端 correct、ms、kp_ids，未逐步核验真实解题过程；用于画像前应校验题目存在、耗时范围、知识点映射和答案证据，防止重复提交污染统计。`sample_for_review()` 已能从失败 attempt 抽样，不必重建基础错题查询。

### 建议的数据扩展与迁移

需求中的 `user.db/knowledge.db/games.db/puzzles.db` 目前没有实现，不能把现有单库称为已分库。先在服务层划清职责，再分阶段迁移，避免同时迁移和重写分析算法。

- user：新增 game、position、analysis_run、decision_comparison、practice_event、review_schedule、profile_evidence、profile_metric、memory_revision、conversation/message、job/job_event 等实体（名称为建议）。所有推断保留证据、样本数、时间窗口、置信度、状态和生成版本；编辑/删除可追溯，区分用户确认与系统推断。
- knowledge：来源/文档/片段/出处定位/许可/版本，FTS5 与结构化主题索引；视频保存 segment 与时间戳关联，不把字幕正文全塞入对话。
- games：公开棋局和位置特征；与个人棋局明确来源和用途边界。
- puzzles：复用现有题目字段及索引，增加个人复习题时保留来源 review/ply、合法解答和验证状态，不伪造 Lichess ID。

先用 `scripts/local_data.py` 的 `backup()`（SQLite backup API）制定备份/恢复流程，再建立迁移版本和校验。不能在 WAL 活跃时只复制主 db 文件。跨库事务不能假定天然原子，应选明确的提交边界及可重放事件；原始 PGN/视频保留文件系统路径、hash 和来源。去重建议对规范化起始局面+主线 UCI 计算棋局身份，另存导入来源和元数据；重分析是同一棋局的新版本，不是新样本。

## 5. 视频教程与独立项目边界

已集成的入口：`src/app.py` 注册 `sdk_chat.router` 和 `tutorial_routes.router`。`src/sdk_tools.py` 注册 6 项工具：`parse_pgn_or_fen`、`acquire_video_transcript`、`probe_chess_video`、`parse_chess_video`、`probe_chess_videos`、`build_tutorial_page`。其中字幕工具支持 `include_pgn`。`correct_chess_terms` 定义被 pop 并保存为 `DISABLED_TERM_FIX_DEFINITION`，实现保留但未注册，不应承诺可用。

| 边界 | 实际接口与依赖 | 审计判断 |
| --- | --- | --- |
| 字幕/媒体采集 | `video_tool.acquire_video()` 用当前解释器执行 `-m src.video_intake URL`，读取 JSONL；`video_intake.acquire()` 使用 yt-dlp、PyAV、imageio-ffmpeg，必要时 faster-whisper CPU int8 small | 已在 coach 内，非外部服务；可能联网下载及加载/下载 ASR 模型，不能视为轻量只读工具 |
| 稀疏探测 | `probe_chess_video.py` 把同级 parser 放入 sys.path，导入 `localize.detect`、`recognize_tiles.predict/WEIGHTS`；依赖 cv2/numpy/onnxruntime | 与独立仓库源码、模型耦合；compatible 是实验判定，board_verified 不等于严格核验 |
| 完整识谱 | `parser_tool.parse_video()` 固定 `D:\py\chess-projects\chess-video-parser-stage1\.venv\Scripts\python.exe`，cwd 同级仓库，调用 `-m chess_video_parser parse --source ... --json --output ...` 或 `--resume-run ...` | 已有适配，算法仍是独立项目；该解释器文件存在，未运行全片解析 |
| 产物契约 | `data/video-intake/<24位ID>/media.json,transcript.json`；`data/video-parses/<sha256>/manifest.json,result/graph.json,all.pgn,review.html` | parse 前核对 duration_verified 和媒体 hash；返回前 8 节点预览及完整产物路径，预览不是完整图 |
| 教程构建 | `tutorial_align.build_alignment()`、`tutorial_page.ensure_page()`，模板 `web/tutorial/` | coach 负责确定性字幕/棋谱对齐和 HTML；保留孤立树、pending、疑似翻转和对齐限制 |
| HTTP 展示 | `/tutorial/{intake_id}`、`/api/sdk/video-artifacts/{artifact_id}/{kind}`、`/api/sdk/video-parses/{media_sha256}/review` | 路由真实存在；教程 GET 在未生成时会调用 ensure_page 写缓存，不能按 HTTP GET 一概认定无副作用 |

同级 parser 另有 Python API：`chess_video_parser.parse_chess_video()`、`ParserConfig`，见 `D:\py\chess-projects\chess-video-parser-stage1\PIPELINE_API.md`、`chess_video_parser/__init__.py`、`pipeline.py`。**coach 目前使用 CLI，不是这个 Python API。** parser 的 pyproject 要求 Python `>=3.11,<3.14`，依赖 OpenCV/numpy/requests/onnxruntime/python-chess。恢复接口要求 schema_version=2，需确认 manifest、graph 字段和返回 JSON status 在升级后兼容。

另一个边界是单张棋盘识别：`learning.recognize_image()` 在 `D:\py\chess-projects\chess-video-lab` 中启动当前 Python，导入 `recognize.fenshot_predict`、`scan.locate_boards/read_boards`，使用 `models/fenshot-main/packages/fenshot/model/chess-tiles-v2.onnx`。该模型文件存在。它不同于完整视频 parser，不能把两个独立项目的模型、运行环境或准确率混为一谈。

本次观察到 tutorial-pages 目录 3 个子项、video-parses 4 个、video-intake 10 个，仅证明有历史产物；未逐项校验是否完成、是否正确。还没有面向已解析教程的统一 `search_video_segments` 工具、知识片段索引和学习进度表。

优先索引已有字幕段、时间区间、局面节点及来源，查询只读；缺资料时先形成待确认任务，再调用现有独立流水线。不应因复用工具而继续自动启动长视频下载。

## 6. CodeBuddy SDK 本机条件与能力

本节以本机安装源码、CLI 帮助及历史 run 元数据为证据，无需在线推断 SDK API。没有调用 query/authenticate，也未检查或输出凭据内容。

| 项 | 本次证据 | 结论/限制 |
| --- | --- | --- |
| 默认解释器 | `C:\Users\cluel\anaconda3\python.exe` | 无 codebuddy-agent-sdk、faster-whisper、opencv-python 发行包；有 FastAPI/python-chess，不宜照 README 直接用裸 python 假定依赖齐全 |
| 已配置解释器 | `sdk-demo\.venv\Scripts\python.exe`，Python 3.13.5 | SDK 0.3.303、FastAPI 0.115.12、uvicorn 0.34.0、python-chess 1.999、pytest 8.3.4、httpx 0.28.1、av 16.1.0、faster-whisper 1.2.1、opencv-python 5.1.0.95、yt-dlp 2026.11.23 已安装；导入及业务兼容性未全部动态验证 |
| SDK 二进制 | `sdk-demo\.venv\Lib\site-packages\codebuddy_agent_sdk\bin\codebuddy-headless.exe` 实际存在；`_binary.get_cli_path()` 返回该路径 | SDK 走打包 headless，不能用 PATH CLI 的存在代替 SDK 二进制检查；`CODEBUDDY_CODE_PATH` 可覆盖 |
| PATH CLI | `C:\Users\cluel\AppData\Roaming\npm\codebuddy.ps1`；已执行无模型请求的 `codebuddy --help` | 帮助明确列出 `deepseek-v4.1-flash`，也有 effort/session/resume 选项；不是当前账号成功推理证明 |
| 模型选择 | `sdk_chat.chat()` 固定 `CodeBuddyAgentOptions(model="deepseek-v4.1-flash")`；`codebuddy.DEFAULT_MODEL` 同名 | DeepSeek Flash 配置已存在；自定义 API 默认 `deepseek-flash` 属于另一通道，不能互换 ID；新教练应固定且记录实际返回 model |
| 工具调用 | SDK `tool/create_sdk_mcp_server`；`sdk_tools.register_tools()` 注册进程内 MCP | 有真实集成；当前 SDK 工具主要面向视频，不包含全部 CLI MCP 工具，不能说 SDK 已有 analyse_position/画像检索 |
| 流式输出 | SDK `query()` 是 async iterator；Options 有 `include_partial_messages`；应用返回 NDJSON | 应用持久化 SDK 事件，但回答只在 AssistantMessage/ResultMessage 时向前端更新；尚非逐 token delta 的完整转发 |
| 多轮/会话 | SDK `types.py` 定义 continue_conversation/resume/persist_session；`client.py` 有 `CodeBuddySDKClient.connect/query/receive_messages/receive_response` | API 在已装版本存在；当前应用 `persist_session=False`，每次 query 拼接最近 8 轮 history，不是持久 SDK 会话，也没有稳定 conversation_id |
| 取消 | SDK client 有 `interrupt()`、`disconnect()`；query finally 关闭内部连接；transport/subprocess.py 有 terminate/kill 逻辑 | 当前应用用 asyncio task.cancel + aclosing(query)，未调用 client.interrupt；本次未实测正在请求或运行外部工具时的端到端取消 |
| 超时/错误 | Options.request_timeout_ms，asyncio.timeout；应用记录 failed/cancelled/interrupted | 当前视频 SDK 超时 7,320 秒、max_turns=32、MCP_TOOL_TIMEOUT=7,200,000ms，与 CLI 助手默认 120 秒/10 轮不同，通用侧栏需独立预算 |
| 登录 | `scripts/sdk_login.py` 使用 SDK authenticate，并说明桌面端登录不等于 CLI 登录 | 登录入口真实存在；本次未登录、未验证当前令牌/额度/账号权限 |

安装源码根目录：`D:\py\chess-projects\chess-coach\sdk-demo\.venv\Lib\site-packages\codebuddy_agent_sdk`，上述 API 对照其中 `types.py/query.py/client.py/_binary.py/transport/subprocess.py`。这证明本机版本有这些能力，不证明远端模型或网关目前可用。

`data/agent-runs` 有 28 个 run.json，状态为 completed 22、failed 4、interrupted 1、cancelled 1；最近三份记录配置均为该模型、SDK 0.3.303 且 completed。这是历史应用记录，不替代本次实时模型验证，也不证明所有工具/多轮/恢复已通过。

建议后续获准后进行有界 SDK 冒烟：一次简短回答、一个纯本地工具、多轮指代、流式 delta、超时、模型进行中取消、子进程工具进行中取消、重启与恢复。分别记录请求模型、实际模型、工具 call ID、session/conversation ID 和停止后进程状态；未验证前不启用自动降级到其他模型。

## 7. Agent、画像、检索、队列与侧栏集成位置

以下均为建议新增设计，不表示现有类或函数已经存在。

1. **Agent 服务层**：在 `src/sdk_chat.py` 的 SDK 调用经验上新增通用教练编排层，再由单独 router 暴露。工具适配复用 review/engine/puzzles/coach 的服务函数；不要调用 `app.py` 路由来复用业务，也不要在模型工具中开放 SQL、Shell 或任意 JS。固定模型、统一超时与错误结构，并区分工具错误、引擎不可用和证据不足。
2. **工具目录**：需求中的 `get_current_position/get_review_comparison/get_user_profile/search_user_positions/recommend_puzzles/get_training_plan/search_knowledge` 目前没有以这些名字注册；`analyze_position` 也不同于现有 CLI 工具的英式拼写 `analyse_position`。需要显式适配并测试，不能只在 prompt 写出名字。现有 parse、局面分析、题库选择、计划读取和素材关键词检索可作为实现基础。
3. **用户画像**：在 `db.save_review()` 成功、`record_attempt()` 成功后写可重放的事实事件；推断流程单独执行。规则统计先确定样本归属与幂等，再汇总 Stockfish/概念证据，LLM 只做有依据的解释。`coach.load()` 当前最多观察近期 10 盘、主题至少出现 2 次才显示，不能当长期诊断数据库。
4. **知识检索**：以 `mcp_server.search_local_materials()` 做现有目录适配；新增资料与片段存储服务。当前只是静态目录子串匹配和题库主题聚合；`knowledge.TUTORIALS_PUBLISHED=False`，`VISIBLE_KPS`/`PUBLISHED_LESSONS` 为空，`coach.catalog()` 也直接返回空目录，不能承诺旧课程均可推荐。只读检查发现 `data/raw/lichess_db_puzzle.csv.zst`，未扫描解压验证其总量；需求列出的开局、Praxis、书籍、文章、问答、注释 PGN 也没有在当前 src/scripts 中形成统一索引。先做来源清单及本地数据定位，不下载、不假设已经导入。内存 SQLite 实测支持 FTS5；中文分词、检索相关性和原文定位还需设计评测。
5. **任务队列**：保留现有视频子进程适配，在其外新建 SQLite job 状态机：awaiting_confirmation/queued/running/cancel_requested/cancelled/completed/failed/interrupted；状态名为建议。保存输入 hash、确认范围/时间、进度、attempt、错误、产物及 heartbeat。重启不盲目重跑下载或推理；重试显式且幂等，长任务受确认和并发预算约束。Stockfish 当前全局单引擎与锁串行，队列应协调资源，不能单纯增加 asyncio 并发。
6. **侧栏**：在 `web/index.html` 与 `web/js/app.js` 页面容器外挂常驻宿主，复用 sdk-chat 的消息、停止、运行记录与轨迹组件。建立只读 ContextSnapshot：route、review_id、root/history、FEN、ply、branch/line role、puzzle/video IDs、context revision；切页后旧回复仍可显示，但旧 UI 命令必须校验 revision。
7. **受控 UI 命令**：建议白名单 jump_review_ply/select_variation/open_puzzle/highlight_squares/seek_video 等枚举，参数验证并检查目标存在/来源可信；回放通过现有闭包的有限适配器，Board 只负责渲染。不能让模型产生代码字符串。教程 `web/tutorial/page.js` 是另一页面状态，需独立上下文和跳转适配，不假定主 SPA 已能直接 seek。
8. **开发者模式**：复用 `/api/sdk/runs/{id}/trace`、`trace.jsonl`、`agent_trace.build_trace()`，增加查询证据、画像修订和 job ID。现有轨迹明确不包含 SDK 内部模型请求、未暴露思考、单次调用用量或可靠完整关联，继续保留限制说明；默认隐藏密钥及敏感配置。

当前下载工具在 `permission_mode='dontAsk'` 和 allowlist 中直接开放，用户“提到视频”“搜索视频”与确认下载/批量解析不是同一授权。新层必须在服务端控制长任务启动，不能只靠工具 description。普通打开应用只做轻量本地统计和推荐，不擅自触发重分析或研究。

## 8. 自动化测试与启动审计

### 8.1 现有测试体系

`tests/` 有 11 个测试文件，使用 unittest 风格类，包含 `IsolatedAsyncioTestCase`、mock 和 pytest 收集：

- SDK/轨迹：`test_sdk_tools.py`、`test_sdk_lifecycle.py`、`test_agent_trace.py`，覆盖工具注册、应用轨迹、异常、取消、断线不取消任务及孤立 running 修复。
- 视频/检索：`test_batch_search.py`、`test_search_candidates.py`、`test_material_tools.py`、`test_parser_tool.py`、`test_video_access.py`、`test_video_intake.py`、`test_tutorial_page.py`、`test_term_fix.py`，覆盖候选绑定/预算、访问完整性、产物前置、教程与术语校验等。存在子进程探测及本地临时文件写入，不能全体视为纯 mock。
- `scripts/check_coach_analysis.py`：概念语义与分析结构测试；`check_concept_stability.py`：跨参数验证；`check_material_validation.py`、`check_sacrifice_replay.py`：得子/弃子证据；`check_review_evidence.py`、`check_review_features.py`、`check_review_lab.py`、`check_three_tier_fallback.py`：其他脚本式核验。
- `scripts/check_coach_api.py` 对运行中的测试服务发 HTTP 请求，默认 `127.0.0.1:8767`；会做真实分析并写 `data/benchmarks/coach-api-result.json`，不能仅因文件头说“no review writes”就认为没有写入/耗时。
- 未发现项目根 pytest.ini/pyproject.toml/setup.cfg 或 `.github` CI 配置；`scripts/check_*.py` 不符合默认 `test_*.py` 发现规则，单跑 `pytest tests` 不覆盖这些复盘回归。设计实验、review-lab、教程原型的结果不能替代正式 SPA/教程的浏览器验收。

### 8.2 本次实际验证结果

| 检查 | 结果 | 范围限制 |
| --- | --- | --- |
| Python 语法 | `src/` 与 `tests/` 共 51 个 .py 文件以 ast.parse 检查，0 个语法错误 | 不执行模块，不验证导入依赖和业务逻辑 |
| 轨迹单元测试 | 用 sdk-demo 解释器、`-B`、runpy 加载 `tests/test_agent_trace.py`，运行 `TraceTests`，2 passed | 只测轨迹排序、未知字段、未完成工具状态；不调用 SDK 网络或写产物 |
| 直接脚本运行方式 | 首次直接执行 `python -B tests/test_agent_trace.py` 报 `ModuleNotFoundError: src` | 已用仓库根目录的 runpy 方式修正；体现直接路径执行与模块/pytest 的 sys.path 差异，未改测试代码 |
| SQLite 结构/历史 | 只读查询完成，表及样本字段见第 4 节 | 未做写入、迁移、全量业务质量评估 |
| FTS5 | 内存数据库可创建 FTS5 虚表 | 不代表知识索引已存在或中文检索已合格 |
| SDK/CLI 条件 | 解释器、发行包、源码 API、打包二进制、CLI help 已核对 | 未验证当前登录、额度、远端工具调用与实际模型响应 |
| Stockfish | `engine/stockfish/stockfish-windows-x86-64-avx2.exe` 存在，79,835,136 字节 | 没有执行 UCI 握手、性能或分析；README 的 17.1 版本本次未通过运行确认 |

未运行完整 pytest、API 集成、浏览器、Stockfish 搜索、ASR、下载或真实 SDK 请求。原因是本阶段只读且不做耗时测试：不少现有测试会在项目 `.tmp`/data 中写文件，app 导入也有副作用。不能将历史“61 passed”等交接记录当成本次通过结果。

### 8.3 建议后续启动与验收方式

现有已安装环境可从项目根使用以下 PowerShell 命令启动：

```powershell
cd D:\py\chess-projects\chess-coach
.\sdk-demo\.venv\Scripts\python.exe run.py
```

无需重新执行 README 的 fetch_puzzles；本机已存在题库，下载不属于本次审计。应用启动会写日志/初始化状态，因此以上仅记录，未执行。更新后需停止旧进程再启动；`reload=False` 不会自动载入新代码。

后续在隔离临时数据库、产物目录和禁网/模型 mock 的测试环境中先运行 `.\sdk-demo\.venv\Scripts\python.exe -B -m pytest tests -q -p no:cacheprovider`，再单独执行 scripts 下与变更有关的检查。当前 DB_PATH 为模块常量，正式隔离方案需明确，不要直接对真实库跑会写数据的 API 测试。

阶段 1 必测：黑白评分视角、起始 FEN+历史、重复/五十步规则、同着、将杀/和棋/终局、推荐/实战角色、PV 合法回放、全部候选/概念保留、旧数据兼容、精简 UI 不删 raw、高亮与返回真实主线。后续增加导入幂等、取消进程树、任务恢复、记忆编辑/删除、检索 Top-5、视频时间定位和各页面回归。没有新变更前无需反复运行昂贵引擎测试。

## 9. 风险、开发依赖与建议实施顺序

| 风险 | 影响 | 处理依赖/验证要求 |
| --- | --- | --- |
| 历史只有摘要、重复导入 | 画像缺证据或样本重复 | 先明确 game 身份、导入事件、重分析版本；缺 PGN 标记 unavailable，不重建虚假历史 |
| 原始引擎输出截断/MultiPV 丢失 | 与需求“完整保留”冲突，工具描述误导 | 首先修复结果契约与兼容层，再做 UI；保存实际可获得数据，不能补造旧数据 |
| 将杀快捷路径丢展示概念 | 诊断与 raw 边界不清 | 分离不可变分析和展示策略，回归将杀、弃子与交换案例 |
| 概念与评分被过度解释 | 误诊战略弱点或心理原因 | 启发式、采样、pending 和规则失败继续显式标识；验证 21/30 可视化覆盖边界 |
| 单引擎全局锁和同步长分析 | 侧栏响应等待、取消迟缓 | 队列协调引擎资源；不要把 task.cancel 等同已停止同步搜索；明确进程退出与缓存一致性 |
| SDK 与 CLI 两套配置/模型名 | 设置页面与真实调用不一致 | 统一服务配置并记录 actual model；当前 SDK 不使用 learning 的全部设置 |
| 假流式/非持久会话 | 用户看到整块输出、恢复丢上下文 | 适配 partial events；应用 conversation 持久化与 SDK resume 分别验收 |
| 请求断线但任务继续 | 已启动任务仍消耗资源 | 保留显式 stop，侧栏展示后台状态；不等同允许自动新建后台研究任务 |
| 子进程取消范围不同 | 残留 ffmpeg/识谱进程 | video_tool 用 taskkill /T /F，parser_tool/probe 仅 kill 直接进程；需要进程树实测，SDK terminate 也不能证明所有后代已退出 |
| 确认只写在 prompt | 模型可直接触发下载/长分析 | 服务端 job 确认票据和预算先于开放写/重工具 |
| 同级目录、解释器和模型硬编码 | 换目录/换机器即失效 | 增加启动依赖诊断和可配置路径，保留独立解析项目，不复制算法 |
| 包版本漂移 | SDK 固定但其他多为范围依赖；安装 OpenCV 已高于常见 4.x | 在实际选定解释器做导入/兼容检查，形成可复现依赖清单；本阶段不升级 |
| 单库无迁移版本/跨库事务 | 迁移丢数据、断电不一致 | 备份恢复演练、版本化迁移、行数与 hash 校验、事件重放，最后再分库 |
| 本地素材规模未核实 | 误把目标数据当已可检索 | 先盘点路径、许可、格式和来源，不自动下载；分批离线清洗评估 |
| 测试入口分散 | 只跑 tests 漏复盘脚本和正式 UI | 建立测试清单及隔离环境，按阶段验证，不以原型截图替代正式页面 |

建议按需求的阶段顺序推进，每阶段单独验收：

1. **阶段 1：复盘契约与展示。** 先补原始分析保留/评分视角/稳定 ID/历史关联，保持旧接口兼容；再基于现有 main 实现双 PV、关键节点投影、点击与高亮。验收不丢数据和原复盘回放。
2. **阶段 2：Agent 基础。** 固定 SDK 环境和模型；复用轨迹，补纯只读棋盘/复盘/题库工具，统一会话与错误；建立常驻侧栏和 UI 指令白名单。此时不开放自动下载和批量分析。
3. **阶段 3：画像记忆与历史检索。** 先做 PGN 身份/去重、事件和分析证据，再做统计/推断、用户可编辑记忆及结构化相似位置索引。迁移保留旧 learner 关系和缺失状态。
4. **阶段 4：训练闭环。** 补个人错题/复习计划、逐步答案和耗时记录、动态计划提案与确认，以后续实战同类错误变化评估效果，不能仅凭练习正确率宣称棋力提高。
5. **阶段 5：知识与视频。** 本地材料清单和来源先行，逐批清洗 FTS5、字幕片段/棋谱/时间索引，接视频学习记录。需要长采集前完成持久队列、确认、进度、取消和重试；复用现有独立 parser 接口。
6. **阶段 6：公开棋局库。** 在已有检索与评测框架上增加中等规模公开 PGN、逆转/对攻/弃子等特征；仅在结构化召回不足且已有评测证据时加入向量/重排。

本阶段无需下载、重构或替换棋盘与引擎。进入开发前的必要依赖是：确定使用的运行解释器、明确 analysis 与数据库迁移契约、建立隔离测试环境；真实 SDK 冒烟和耗时引擎/视频验收另行获得许可。未完成这些验证时，可以做本地确定性增量开发，但不能宣称远端模型、全量素材、完整原始分析或端到端取消已验收。

# 阶段 4：个性化训练实施与验收

后续更新（2026-12-10）：训练工具及计划草案已通过真实 DeepSeek 验收，此前登录限制已解除，见 [真实模型验收记录](coach_live_validation.md)。

日期：2026-12-09。方案合理，已在阶段 1–3 上增量实施，保留原练习棋盘、题库和接口，没有扩大为界面重构、素材下载或模型训练。开发前快照：`.tmp/training-baseline-20261209/`。

## 1. 已实现的训练闭环

1. **复盘生成建议**：`app.do_review()` 和 `personal.store_analysis()` 完成保存后调用 `training.reconcile()`。从当前档案的真实复盘与画像提取主题依据，生成个人合格失误题和计划调整建议；不自动改变正式计划。
2. **选择练习**：复盘页增加本盘练习入口，训练页按画像、主题、难度、到期、错题或个人来源筛选；每题带来源、排序理由和证据引用。没有匹配题时明确告知，不偷偷放宽难度或凑题。
3. **原棋盘答题**：`openPuzzleModal()` 继续使用原 `Board`、预先一手、方向、合法着法和提示组件，接入可追溯会话。服务端检查每次 UCI 答案、返回固定对手应手、记录错误/提示与服务端耗时。
4. **保存效果**：会话、逐步答案、旧 attempt、知识点进度、复习日程及任务积分在受控事务中保存。每步 request_id 去重，重试不重复写答案或统计；并发提交由 SQLite 写事务串行处理。
5. **更新建议**：结束后画像的训练证据实时可查，重新生成推荐与计划草案。少量练习不改变实战弱点判定；实战证据和练习表现仍分开显示。
6. **确认调整**：用户预览、确认后应用新计划。新版本保留旧版本、原始练习和积分来源，并迁移当天仍符合新主题/难度的已完成进度，不重复计数。草案不会自动应用。

## 2. 数据与迁移

新增 `src/training.py`，主要函数：`migrate()`、`exercise()`、`refresh_personal()`、`recommendations()`、`start_session()`、`session_action()`、`summary()`、`reviews()`、`proposal()`、`apply_plan()`、`reconcile()`。

`personal.migrate()` 调用独立的训练迁移。训练首次迁移前，用 SQLite backup API 写入 `<数据库路径>.before-training-v1.bak`，保留已有表和记录。`training_schema` 记录版本，不改变旧表字段；旧练习按原 learner_id/attempt_id 纳入历史，标记为未逐步核验的 legacy，而非伪造新答案。

| 表 | 内容 |
| --- | --- |
| training_schema | 加法迁移版本 |
| training_personal | 合格个人失误题、来源位置、当前有效性 |
| training_session | 独立一次练习的题目快照、进度、结果、错误、提示、耗时、attempt 和任务关联 |
| training_answer | 逐步操作、答案、正确性、响应、幂等 request_id |
| training_review | 每题到期时间、间隔、连续独立完成次数、错误次数、归档状态 |
| training_plan / training_task | 正式计划版本、目标、每日任务和进度 |
| training_credit | 计划内不同题目的完成积分及原会话引用，防止重复刷题灌进度 |
| training_proposal | 自动建议、用户批准记录及被替代建议，供诊断 |

旧 attempt 继续作为兼容统计来源。`db.insert_attempt()` 是新旧流程共用的事务写入原语；`record_attempt()` 的原返回行为保留。旧 `/api/attempt` 返回仍为 `ok/progress/stats`，不要求旧调用方提交逐步答案。

## 3. 记录与复习规则

- 新版每次打开题目建立新会话，重复做同题保留多次记录；关闭空白会话只记退出，不虚构失败。
- 错后退出或用提示后退出，会保留错误并进入短间隔复习；错误操作不会因退出而消失。
- 首次无错且未用提示才计为独立完成。错后重试成功会记录 solved，但 correct 为 false；提示也单独计数。
- 错误类型包括 wrong_move、missed_mate、illegal_move、hint_used、abandoned；legacy_unknown_error 表示旧记录无法细分，interrupted 表示重启中断。
- 连续三次错误结束本次练习；完成或失败只创建一次最终 attempt。退出时会等待已提交的本步操作，再发送放弃，避免在途答案与退出互相覆盖。
- 未独立完成：约 10 分钟后复习；独立完成：1、2、4、8…天，最长 60 天。连续三次独立完成标 mastered，但到期后仍会再出现；归档题不主动推荐，可恢复复习。
- 同一题在同一计划中最多贡献一次积分，重复练习仍完整记录；有错误或使用提示不增加独立完成进度。
- 原数据只有客户端最终上报，保留 legacy 标记，不计入新版“独立完成”和难度提升依据。

## 4. 个性化与个人失误题

推荐优先使用本盘 verified_findings 及画像 candidate 的主题、近期错误主题、到期日程和用户明确筛选。对单盘可验证失误，证据范围标为 this_game，不升级成长期弱点。无具体战术证据时显示基础混合练习，而不是编造失误原因。

默认难度取原三档区间。最近至少五道不同的新版题目有记录后，独立完成率达到 80% 可建议上调 100 分，低于或等于 40% 可建议下调 100 分；这只是选题参数，不是用户棋力或 Elo。显式难度筛选严格遵守，个人题未标定 rating，不混入指定数值难度范围。

个人转题目前只接受：当前档案的已分析个人棋步、verified_findings 为 missed_mate、推荐首手可由 python-chess 直接验证将杀。保存 review_id、position_id、原局面和验证信息；重复同步不会重复生成。删除来源后不能新开失效题，已完成历史快照保留。凡仅有分数下降、一般战略概念或有歧义的得子路线，均不自动出题。

一步杀练习允许任何合法的一步将杀，避免把等价将杀误判为错误；其他多步题沿题库提供的固定解法校验，不宣称穷尽所有等价获胜变化。

## 5. 计划和 Agent

新增页面 `#/training`，并支持 `#/training?review_id=<id>`。包含目标/天数/每日数量/主题/难度、任务进度、推荐、错题、重复历史及诊断。原自由练习、课程题目和复盘棋盘保留；主要改动是给原练习弹层接入记录服务。

正式计划每次应用需 confirmed=true，并携带 base_revision，旧草案不能覆盖新版本。旧计划保留为 superseded。修改计划时，仅迁移当天符合新条件的原积分，不把历史练习重新当作新答题。

Agent 新增三项 MCP 工具，继续使用已安装 SDK 的 `tool/create_sdk_mcp_server`：

| 工具 | 能力与边界 |
| --- | --- |
| get_training_plan | 只读查询目标、任务、进度和近期效果 |
| recommend_puzzles | 只读推荐本地题，带当前复盘上下文，无下载、引擎重分析 |
| propose_plan_update | 生成草案和证据，侧栏显示确认卡片；工具本身不写计划 |

侧栏卡片只有用户点击并确认后才调用受控计划 API；应用后训练页同步刷新。仍无任意代码、SQL 或自动修改重要数据的工具。阶段 3 的七项工具保留，注册列表扩展为十项。此前 CodeBuddy 401 登录限制未解除，本阶段没有再次调用付费模型；SDK 注册和交互以本地调用、模拟 Agent 事件验证。

## 6. 接口

前缀 `/api/training`：

| 方法与路径 | 用途 |
| --- | --- |
| GET /meta | 本地可用主题 |
| GET /recommendations | themes、rating_min/max、mode、limit、review_id 筛选 |
| POST /sessions | puzzle_key 与可选 task_id 开始练习 |
| POST /sessions/{id}/move | request_id + uci，逐步校验及幂等响应 |
| POST /sessions/{id}/hint、/abandon | 提示或退出，均使用 request_id |
| GET /sessions/{id}/history | 当前档案会话的逐步历史 |
| GET /history、/reviews | 重复练习及复习日程 |
| POST /reviews/state | 确认后归档/恢复复习 |
| GET /plan、POST /plan/preview | 正式计划与建议/用户草案预览 |
| POST /plan | 确认后应用，检查版本 |
| GET /diagnostics | 汇总、原计划版本、批准/建议和复习日程 |

所有个人对象按当前 learner_id 限定。题目键为 `lichess:<原ID>` 或 `personal:<派生ID>`。训练汇总同时出现在 `/api/coach-v1/profile` 的 training 字段，供画像和 Agent 使用。

## 7. 修改文件清单

- 新增后端：`src/training.py`、`src/training_api.py`。
- 修改后端：`src/app.py`（路由和复盘/旧练习反馈）、`src/db.py`（共用事务原语）、`src/personal.py`（迁移、画像、历史分析反馈）、`src/coach_api.py`（同步旧复盘后更新训练）、`src/coach_agent.py`（三项训练工具）。
- 新增前端：`web/js/training.js`；修改 `web/index.html`、`web/js/app.js`、`web/js/coach-sidebar.js`、`web/js/coach-profile.js`、`web/coach-sidebar.css`。原棋盘组件未重写。
- 新增测试：`tests/test_training.py`、`scripts/check_training_flow.py`、`scripts/check_training_browser.cjs`；原 `tests/test_coach_integration.py` 更新预期工具数量。
- 文档：`README.md`、本文件。其他已有未提交改动未重置。

## 8. 验证

```powershell
.\sdk-demo\.venv\Scripts\python.exe -B -m pytest tests -q -p no:cacheprovider
.\sdk-demo\.venv\Scripts\python.exe -B scripts/check_coach_analysis.py
.\sdk-demo\.venv\Scripts\python.exe -B scripts/check_material_validation.py
```

本地测试共 107 项通过，其中新增阶段 4 测试 20 项；概念语义回归 25 项通过，得子/交换/弃子/升变证据检查 10 项通过。测试涵盖备份、幂等、事务回滚、逐步答案、等价将杀、错误后重试、提示、退出、隔离、个人题资格、严格筛选、复习到期、重复刷题不涨进度和正式计划确认。

`scripts/check_training_flow.py --regression` 在新建 `.tmp/training-browser/*.db` 上运行：只读复制真实本地 Lichess 题库的四行及其主题，启动仅监听本机的测试服务，并在最后自动停止。无下载，无付费模型调用。浏览器需要已有 Node/Playwright（本次使用捆绑运行库）和已安装 Edge。

真实 Stockfish 验收：一盘短局面中漏掉一步杀，自动生成合法个人复习题；用户在原棋盘完成后记录效果、更新计划进度。训练浏览器共 12 项通过，覆盖提示复做、短间隔复习、画像更新、确认式 Agent 草案、调整后保留进度和移动端布局；预览等待时禁用字段并移除旧确认卡，防止快速点击确认旧草案。原阶段 1–3 的 13 项浏览器回归再次通过，pageerror 为 0。结果与截图：`.tmp/training-browser/result.json`、`desktop.png`、`mobile.png`；旧页面回归结果：`.tmp/coach-browser/result.json`。

## 9. 使用与限制

正常使用需重启服务，新增页面在顶部导航「训练计划」。首次正常启动才迁移真实数据库并备份；本轮测试不迁移或写入 `data/chess_coach.db`。

- 个人自动出题限于经验证的漏一步杀，尚未覆盖一般得子、长期战略、不同但等价的多步解法。
- 评分区间调整是启发式，不等于棋力提高；训练效果和之后实战中的同类错误仍需分别观察，目前未做大规模效果或人工相关性评测。
- 会话耗时为服务端墙钟，包含网络等待；未引入反作弊或隐藏解法协议，本地用户仍可查看题目数据。
- 空白退出不算失败；有错或有提示后退出会进入复习。服务重启中断会话保留历史，不自动后台续练。
- 计划更新保留符合新规则的已完成积分；若用户在旧计划练习尚未结束时更换计划，该在途会话不自动计入新版本。
- 旧最终结果无法补回历史逐步答案或提示次数；它们仍明确标记 legacy。
- Agent 的真实模型端到端验收仍需有效 CodeBuddy 登录，本阶段未重试此前 401 请求。

# 个性化教练阶段 1–3：实施与验收

后续更新（2026-12-10）：下文记录的历史 401 阻塞已解除，真实模型工具、棋盘控制、多轮训练与取消测试通过，见 [真实模型验收记录](coach_live_validation.md)。

日期：2026-12-09。依据 `docs/coach_integration_audit.md`，在当前有未提交改动的工作区上增量实现，未重置原有改动、下载数据或更换棋盘/识谱算法。开发前源码快照位于 `.tmp/integration-baseline-20261209/`。

## 1. 方案判断与状态

先统一复盘分析，再接 Agent，最后建立画像与历史检索，依赖顺序合理。本轮保留现有单库，使用独立表和服务边界做加法迁移；没有提前实施知识库分库、全量素材清洗或视频队列重构。

阶段 1 和阶段 3 已通过本地数据、真实 Stockfish 及浏览器验证。阶段 2 的 SDK 集成、工具、安全边界、会话、流式输出、超时/取消与受控 UI 已实现并通过模拟回归；真实 DeepSeek Flash 验收被当前登录状态阻塞：用户允许的一次 120 秒有界请求约 4.2 秒后返回 `401 Authentication required`，未自动重试，不能宣称模型端到端验收完成。

## 2. 阶段 1：双 PV 与标准分析

新增 `src/analysis_contract.py`：

- `comparison()` 将现有两条最佳应对 main 投影为 `played_best_response`、`recommended_best_response`，不把采样候选树传给普通展示。
- `review_decision()` 从保存的复盘读取两条 PV，并把 `actual_game_continuation` 独立返回；不会为页面查询自动启动引擎。
- `select_nodes()` 按概念重要性、出现/变化、验证强度、战术后果、已有引擎评分差和用户弱点相关性打分，按 family 去重，每条最多 3 个；保留全部候选节点及 score_components，不为凑数选择未知证据。
- `highlights()` 复用现有静态空间见证；没有实现空间见证的规则返回 deferred，不制造棋子高亮。

`engine.analyse_positions()` 不再把 PV 限制为 8 半步，并保存引擎实际返回的全部 MultiPV info；`serialise_info()` 规范化 PovScore/PovWdl/Move 为 JSON。`review._attach_eval()` 保存 `engine_before/engine_after`。`mcp_server.analyse_position()` 返回真实候选，纠正原“前三候选”只返回一个汇总的行为。

`move_explanation` 保留 `raw_engine/raw_concept_analysis/raw_round_events`，将杀展示快捷路径仍可清空展示列表，但不再丢失原始概念。最佳应对主线仍沿用原来的逐局面重新搜索方式；保留搜索记录与 horizon，不冒称完整无限搜索树。相同着法保留 same_move 语义，不作优劣判断。

`web/js/coach-review.js` 的 `CoachPV.render()` 默认并列两条路线，每步可点，支持起点/上一步/下一步、关键概念跳转、其余概念展开；开发者折叠区按需显示原始数据。复用大棋盘试走树、返回主线、箭头、键盘及既有 Stockfish 按钮。

标准结果版本为 `coach-analysis-v1`，包含 decision_id、根 FEN、initial/history、评分视角、features、lines、concept_changes、key_nodes/all_nodes、evidence、quality、rule_version、engine_identity、search 和 limitations。保存复盘查询另有 review_id、ply、mistake_evidence、loss/tag、真实后续及 PV 完整性标签。新分析不会替历史截断数据编造缺失部分。

## 3. 阶段 2：SDK Agent 与侧栏

已实际核对本机 SDK 0.3.303 的 `CodeBuddyAgentOptions/query/StreamEvent/AssistantMessage/ResultMessage/tool/create_sdk_mcp_server`，实现使用真实存在的 API，没有调用假设的 SDK 方法。

`src/coach_agent.py`：

- 模型固定 `deepseek-v4.1-flash`，检查返回 AssistantMessage 的模型身份，无替代模型自动回退。
- 应用会话保存在 SQLite，最近 12 条消息重建上下文；SDK 每轮使用 query、`persist_session=False`，不声称已用 SDK resume 保存会话。
- `tools=[]`、仅 allowlist 自建 MCP 工具、`setting_sources=[]`，无 Shell、代码执行、网页、下载或任意 SQL 工具。
- 120 秒全局超时、8 轮上限；支持 text delta、完整回答、工具诊断、错误和耗时的 NDJSON 输出。
- 断开侧栏请求即取消；显式停止、启动前立即取消、超时和服务关闭均有清理逻辑。
- 401 标记 `auth_required/retryable=false`；普通界面显示可采取的登录行动，技术详情留在开发者诊断，Bearer 凭据做遮盖。

注册的 7 项工具：

| 工具 | 数据与边界 |
| --- | --- |
| get_current_position | 读取本轮校验后的页面、复盘、FEN、initial/history、选中棋步与 PV role |
| analyze_position | 在独立可取消进程中分析当前局面，最多 0.6 秒 Stockfish 搜索，保留棋步历史、引擎原始信息与局面特征 |
| get_review_comparison | 读取已保存复盘及最近 Decode 标准结果，不隐式启动重分析 |
| get_user_profile | 读取证据化画像与计数；工具输出限制证据数量，完整数据仍在库中 |
| search_user_positions | 当前布局/兵形相似度与开局、主题、失误条件检索，返回位置证据 |
| search_memories | 只查询用户确认的目标、偏好、重要对话，无写入能力 |
| request_ui_operation | 仅允许 jump_ply/select_pv/highlight_concept，变化和概念必须引用工具查询到的真实 ID |

`web/js/coach-sidebar.js` 常驻在 SPA 页面容器外，支持新对话、历史会话、停止和诊断。所有模型文本用 textContent 渲染。`CoachBridge` 对页面 revision、review_id、动作枚举及棋步范围进行检查；用户切页/走子后，过期操作被拒绝。侧栏不会执行模型生成的 JS 或 SQL。

`src/coach_compute.py` / `coach_worker.py` 仅接受预定义计算操作；超时或取消时 Windows 用 `taskkill /T /F` 清理本次计算进程树，不触及其他引擎进程。Agent 不提供导入、下载、批量分析或记忆修改工具，需用户到页面确认这些操作。

## 4. 阶段 3：画像、长期记忆与历史索引

`src/personal.py` 提供加法迁移、规范化 PGN 身份、历史索引、事实事件、画像聚合和记忆 CRUD。

迁移记录在 `coach_migration`。新增业务表：`personal_game/personal_position/personal_event/personal_memory/personal_memory_revision/coach_conversation/coach_message/coach_job/coach_analysis_record`。首次迁移前用 SQLite backup API 生成同目录 `.before-coach-v1.bak`；保留旧表、旧 learner 归属及原始 PGN，未直接改写旧摘要为虚构完整棋局。

PGN 导入按规范化起始 FEN + 主线 UCI 序列 + learner 唯一约束去重，元数据或注释改变不会新增样本。每批至多 100 盘、2,000,000 字符；明确本批执棋颜色，颜色不同应分批。非法棋局、空着和 python-chess 原本会忽略的未知词元被隔离。导入只建索引；引擎分析另行确认。已有复盘通过「纳入已有复盘」确认同步，重复纳入不重复统计。

历史分析任务每批最多 20 盘，默认深度 10；相同深度且已有结果时跳过，明确 force 才重算。任务保存 queued/running/completed/cancelled/failed/interrupted、进度、结果和错误；可取消，失败后用户确认重试，重启不自动恢复执行。每盘完成即持久化，取消保留已完成棋局；不完整搜索不覆盖已有结果。

画像覆盖开局、中局、残局、战术、战略、决策习惯：

- 阶段统计依据实际引擎可评估决策及该阶段失误。
- 战术仅使用原有 verified_findings 的棋规证据。
- 战略候选需已保存的比较分析中可用的成对规则变化，缺失时保持未知。
- 决策习惯只描述重复遗漏已验证强制着的观察模式，不从评分下降推断注意力、时间管理或心理原因。
- 至少 6 个可评估样本、3 个不同棋局出现问题且问题比例达到阈值，才形成 candidate；一次失误不能形成长期弱点结论。
- 保存/返回样本数、不同棋局数、来源 position/game/analysis IDs、置信度、窗口和更新时间。置信度是保守启发式，未经过统计校准。
- 重分析替换同一棋局的当前分析，而非增加样本；删除关联复盘时清理当前衍生画像证据。

练习仍以 attempt 为事实来源，事件引用真实 attempt_id，正确性和耗时标为客户端上报。历史提问、显式概念查看等写入幂等事件。长期记忆分 preference/goal/important_dialogue，用户确认保存，可编辑/删除，编辑保存修订，删除清理对应记忆修订。LLM 综合解释通过对话呈现，系统推断不会自动写成“用户确认”的记忆。

历史检索使用精确局面、棋子布局、兵位重合、子力组成、阶段和结构标签（孤兵/叠兵/通路兵/无后/车残局）以及已验证战术、开局与失误文本。返回分项评分和真实位置证据。目前是确定性结构与词项检索，不是向量语义搜索；长期记忆查询也是关键词/中文字符匹配，未安装 embedding 模型。

## 5. 新增与兼容接口

统一前缀 `/api/coach-v1`：

| 路径 | 行为 |
| --- | --- |
| GET /reviews/{review_id}/decisions/{ply} | 标准比较，纯读取；ply 为从 1 开始的实战着序号 |
| GET /reviews/{review_id}/decisions/{ply}/raw | 原复盘着法数据与已保存分析记录 |
| POST /highlights | 查询某 FEN/概念的空间见证，无见证返回 deferred |
| POST /agent | 固定模型会话 NDJSON 流 |
| POST /agent/{run_id}/cancel | 取消当前 Agent 运行 |
| GET /conversations，GET /conversations/{id} | 当前档案历史会话和消息 |
| GET /profile，GET /memories | 画像和已确认记忆 |
| POST /memories，PUT/DELETE /memories/{id} | 确认后添加/修改/删除记忆 |
| POST /history/preview | 预览 PGN 数量、重复与错误，无导入或引擎计算 |
| POST /history/import，POST /history/sync | 确认后导入/同步已有完整复盘 |
| POST /history/analyse | 确认后创建可取消的增量引擎任务 |
| POST /history/search | 布局、兵形、主题、开局、失误检索 |
| GET /jobs，POST /jobs/{id}/cancel | 任务和开发者诊断、取消 |
| POST /learning-events | 记录受约束的概念/课程/视频学习事实，无画像/记忆任意写接口 |

原 `/api/review`、`/api/analysis/position`、`/api/analysis/explain-move`、`/api/analysis/decode-position` 等保留。explain-move 增加可选 review_id/ply 并保存比较记录；不传仍兼容原型。`CHESS_COACH_DB_PATH` 与 `CHESS_COACH_LOG_DIR` 可把测试数据库和日志隔离，正常启动仍使用原位置。

## 6. 文件清单

| 类型 | 文件 |
| --- | --- |
| 新增分析契约 | `src/analysis_contract.py` |
| 新增 Agent/计算边界 | `src/coach_agent.py`、`src/coach_compute.py`、`src/coach_worker.py` |
| 新增接口/个人数据 | `src/coach_api.py`、`src/personal.py` |
| 后端增量修改 | `src/app.py`、`src/db.py`、`src/engine.py`、`src/review.py`、`src/move_explanation.py`、`src/mcp_server.py` |
| 新增前端 | `web/js/coach-review.js`、`web/js/coach-sidebar.js`、`web/js/coach-profile.js`、`web/coach-sidebar.css` |
| 前端入口/控制器修改 | `web/index.html`、`web/js/app.js` |
| 新增测试 | `tests/test_coach_integration.py`、`scripts/check_coach_browser.cjs`、`scripts/check_personal_api.py` |
| 回归隔离修复 | `scripts/check_coach_analysis.py`：语义 mock 测试不使用生产缓存，防止相同请求键串用其他测试的规则数据 |
| 使用与交付说明 | `README.md`、本文件；`.gitignore` 增加数据备份忽略规则 |

以上是本轮修改范围，其他原有未提交改动不属于本轮。

## 7. 验证与复现

所有真实数据写入和启动测试使用 `.tmp/integration-server.db`，未启动或迁移 `data/chess_coach.db`。没有下载棋谱、模型或视频，也没有扩大成全库引擎分析。

```powershell
.\sdk-demo\.venv\Scripts\python.exe -B -m pytest tests -q -p no:cacheprovider
.\sdk-demo\.venv\Scripts\python.exe -B scripts/check_coach_analysis.py
.\sdk-demo\.venv\Scripts\python.exe -B scripts/check_material_validation.py
```

本地测试：87 passed；原概念语义回归：25 passed；交换/弃子/升变等得子证据脚本：10 项通过。pytest 仅出现现有 Starlette/anyio 的弃用提示。JS 使用 node --check 校验。

真实 Stockfish API 回归 `scripts/check_coach_api.py --base http://127.0.0.1:8767 --output .tmp/integration-api-result.json` 已通过输入拒绝、30 规则/7 特征、主线角色、同着以及单局面 Decode。真实历史回归 `scripts/check_personal_api.py` 已通过三盘短 PGN 导入、深度 10 分析、可追溯开局弱点、重复导入零新增、重复分析跳过和 Top-5 局面检索。测试样本的开局指标为 12 个决策、3 个不同棋局出现问题；不是用户真实棋力结论。

浏览器脚本使用已安装 Edge 和捆绑 Playwright，不下载浏览器。最终 13 项浏览器检查通过，pageerror 为 0；包含真实静态概念格子高亮与移动端导航。默认不调用模型：

```powershell
node scripts/check_coach_browser.cjs
```

需设置 NODE_PATH 为本机捆绑 Playwright 的 node_modules，或在已有 Playwright 环境运行。覆盖默认双 PV、大棋盘回放、键盘主线导航、Decode 节点、静态高亮、原始数据、侧栏受控操作、过期上下文拒绝、六维画像、确认式记忆 CRUD、跨页侧栏和移动端。截图、浏览器结果、真实历史回归结果位于 `.tmp/coach-browser/` 与 `.tmp/personal-api-result.json`。

`node scripts/check_coach_browser.cjs --live-agent` 会额外发起真实模型请求，必须得到用户许可后运行。本次只执行一次，返回 401；详情保存在 `.tmp/coach-browser/live-agent.json`。不能把模拟受控 UI 通过当成真实模型工具调用通过。

## 8. 仍存在的限制与后续行动

1. 当前 CodeBuddy 认证失败，重新登录后才能完成真实模型工具调用及棋盘控制验收。可由用户在项目根终端运行 `.\sdk-demo\.venv\Scripts\python.exe scripts/sdk_login.py --no-browser`，按链接登录。本轮没有自动登录或再次请求模型。
2. 不恢复旧版截断 PV；旧数据明确标记 legacy。完整原始数据是引擎本次实际返回的 info，不是整个搜索树。
3. Default 双 PV 展示不代表后台删除采样分析：原概念算法仍保留并可能生成其他候选，普通界面只投影两条主线，开发者可查看全部。Decode 仍可能较慢；Agent 的只读比较不会自动执行它。
4. 静态空间见证只覆盖现有 21 个规则，其余 deferred；战术事件节点不保证有独立空间见证。概念和引擎证据不等于解释出人的心理原因。
5. 历史检索和记忆检索未使用 embedding/重排；结构索引与画像聚合目前按用户数据线性扫描，适合本地中小规模历史，尚未做大规模性能及人工相关性评测。
6. 批量导入按单一用户执棋颜色处理一批；同一棋局的不同注释/元数据不会额外计数，目前保留第一次规范化 PGN，而非管理所有来源版本。
7. 练习记录仍是原客户端汇报的 correct/ms，尚未增加逐着解题校验、时间管理或生物反馈数据；不能从它推断心理弱点。
8. 此轮采用兼容单库加表，无四库物理迁移、全量知识语料索引、训练计划重写或视频长期队列。旧视频助手保留原接口，新教练不注册视频下载工具。
9. 任务重启标 interrupted，需显式重试，不做自动后台恢复。SDK 应用会话保留消息，未实现 SDK 原生 session resume；未通过当前401条件下的真实多轮/取消验证。

正常使用前需停止旧服务再按 README 指定解释器重启；第一次正常启动才迁移真实数据库并生成备份。项目原有功能和新增本地功能的验证已完成，真实远端 Agent 验收仍待有效登录。

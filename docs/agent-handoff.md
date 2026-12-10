# Agent 交接与通信日志（Codex ↔ CodeBuddy）

**用途**：两个 agent 共用的唯一交接面。谁改了什么、验过什么、下一步干什么，都写在这里，不再各写各的总结。

**基线**：`ea436f5`（2026-11-22）。本文件记录的一切都在该提交之后，且**大部分未提交**。

## 0. 维护约定

1. §1–§4 是状态区，改代码就改对应行；**推翻别人的结论不要删原句**，用 ~~删除线~~ + 新结论标出。
2. §5 日志只追加不删，一行一条：`日期 | 作者 | 内容`；提问用 `Q:`、回答用 `A:` 开头。
3. **每条断言必须带证据**（命令 / 文件 / 测试名）。没证据就写“未验证”，不写“应该没问题”。
4. 风险引用 `R#`，待办引用 `T#`；讨论时只说编号。
5. 跑测试：**仓库根目录** `.\sdk-demo\.venv\Scripts\python.exe -m pytest tests -q`（`unittest discover` 不可用，见 R8）。

## 1. 三条主线

| # | 功能 | 主要文件 | 状态 |
|---|---|---|---|
| 1 | 视频 → 字幕 + 棋谱 → 可交互教程页 | `src/video_intake.py` `video_access.py` `video_tool.py` `probe_chess_video.py` `parser_tool.py` `material_tools.py` `tutorial_align.py` `tutorial_page.py` `tutorial_routes.py`；`web/tutorial/*` | ◐ 数据层与构建有测试；**浏览器回归只在原型版做过** |
| 2 | 接进 Agent | `src/sdk_tools.py`（7 工具）`sdk_chat.py`（NDJSON/run/trace）`agent_trace.py` `search_budget.py` `search_candidates.py`；`web/js/sdk-chat.js` | ○ 只有桩测试，端到端未测 |
| 3 | 字幕术语校对（子 agent） | `src/term_fix.py`；第 7 个工具 `correct_chess_terms`；`docs/term-fix.md` | ◐ 单测 20 绿 + 词典层真跑 + 模型层单批真跑；全量与接进对齐未做 |

**主线 1 的 v1 → v2**：v1 只展示 `node_count >= 3` 的确定子树（`tutorial_align.MIN_TREE_NODES=3`），其余记入 `excluded_trees` 但页面不展示（v1 页面：样本 A 175 / B 47 个局面）。v2 让孤立子树也参与对齐，给节点/occurrence 打六类标签（`isolated_tree` `single_node_tree` `suspected_flip` `inferred_move` `root_not_at_start` `invalid_fen`），页面加范围过滤（仅入选树 / 全部树 / 只看有问题的）+ 问题类型多选 + 总开关，并支持自由盘面编辑（自研 FEN，不依赖 chess.js 合法性；chess.js 只给建议）、整盘上下翻转、修正覆盖层 `tutorial-corrections-v1`（JSON 下载/载入，`media_sha256` 不符即拒，**永不写回 parser 产物**）。样本 A 197（175/22）、B 101（47/54）。

## 2. 已验证（可复现）

| 项目 | 证据 |
|---|---|
| 全量单测 | 2026-11-30 仓库根目录 `pytest tests -q` → **61 passed**（5.3s，1 条警告见 R9）。换成别的 cwd 会 skip 2 个真实样本测试，见 R8 |
| 词典层真跑 | `python -m src.term_fix --intake 7a5d6ac1eb6e1a585f7ae43e --no-llm`；`data/term-fixes/<id>/report.md`：676 段改 46、57 条目、0 拒绝、繁体保持；5 个样本产物在 `data/term-fixes/` |
| 模型层真跑 | 8 条已知错段 → 1 次调用、8 条修正、0 拒绝：`馬錫六→馬c6`、`馬錫三→馬c3`、7 处 `巷→象`、`F4→f4`、`藍燈系統→倫敦體系`（脚本 `%TEMP%\tp-verify\termfix_model_probe.py`，内存态，未写 `data/`） |
| LLM 通路 | `src.codebuddy.request` 与 `codebuddy_agent_sdk.query` 均返回真实输出 `{"ok":true,"echo":"pong"}`；设置 `provider=codebuddy, cli_model=deepseek-v4.1-flash, api_key=''` → 走 CLI 登录态，**不需要填 Key** |
| 教程页浏览器（**仅原型版**） | Chrome headless + CDP：73/73 断言、0 console error（47/101 → 全部树 101 → 孤立 chip 联动 → 编辑翻转保存 → 下载 JSON 逐字校验 → 清空后重载恢复 → 篡改指纹被拒 → 问题开关剩 4 个局面）。脚本 `%TEMP%\tp-verify\verify.mjs`，未入库 |

## 3. 未验证 / 风险

- **未验证**：模型自主选择工具并跑完全链（需先重启服务，见 T1）；正式版 `web/tutorial/` 的浏览器回归；`/tutorial/{id}` 路由真机访问；`term_fix` 全量模型质量与成本；修正版接进对齐。
- **R1** 两份教程页实现已分叉：`web/tutorial/`（正式，后端内联数据）与 `design-experiments/tutorial-prototype/`（原型，`?data=` 切样本），`page.js` 37.8KB vs 30KB，`variation-tree.js` 是两个不同实现。
- **R2** 无直接测试的核心模块：`move_explanation.py`（Decode 主链路）、`concept_policy.py`（概念语义事实源）、`concept_lifecycle.py`、`concept_stability.py`、`coach_analysis.py`、`decode_cache.py`、`probe_chess_video.py`、`video_tool.py`、`tutorial_align.py`、`tutorial_routes.py`。
- **R3** `concept_policy.py` 的 `STATIC/DYNAMIC/SETTLED/ROBUSTNESS` 用**编号**硬编码，依赖 vendor JSON 顺序。
- **R4** `concept_stability.source_sha256` 写死 7 个文件路径（含 `vendor/binprop/.../claude-opus-5.json`），改名即炸。
- **R5** `decode_cache.cache_key` 每次调用对 `src/*.py + vendor/binprop/**.py` 全量算 sha256（每请求都有 IO，改任何 py 全量失效）；建表用 `CREATE TABLE IF NOT EXISTS` 绕开 db 迁移。
- **R6** `sdk_chat.ACTIVE_RUNS` 是进程内 dict，多 worker / 重启即丢，只有“孤儿 running 修复”兜底。
- **R7** `parser_tool.py` 硬编码 `PARSER/'.venv/Scripts/python.exe'`（Windows 专用），且依赖同级仓库 `../chess-video-parser-stage1`。
- **R8** 测试可复现性：`tests/` 缺 `__init__.py`（`unittest discover` 直接 ImportError）；5 个测试用 `TemporaryDirectory(dir='.tmp')` 硬依赖根目录 `.tmp/` 存在；2 个真实样本测试用相对 `data/...`，换 cwd 就静默 skip。
- **R9** pytest 有 1 个 `PytestUnhandledThreadExceptionWarning`：`UnicodeDecodeError: 'gbk' codec can't decode byte 0xad`，来自某处 `subprocess` 读输出未指定 `encoding='utf-8'`；测试仍 pass（只断言返回码），GBK 机器上会吞掉 stdout，**具体调用点未定位**。
- **R10** `tutorial_page.py` 前置条件硬：media 必须 `duration_verified`；缓存只认 `BUILD_VERSION`，改了模板/对齐逻辑忘了升版本会命中旧页。

## 4. 待办

| # | 事项 | 依赖 | 建议 owner |
|---|---|---|---|
| T1 | 重启 `python run.py`（当前 8765 是 pid 18960，启动 15:35，早于 17:54 的代码改动，第 7 个工具不在服务里），说一句「把 7a5d6ac1eb6e1a585f7ae43e 的字幕术语校对一下」补端到端 | — | 用户启动，agent 观察 |
| T2 | 正式版 `web/tutorial/` 浏览器回归（不要用原型版结论替代） | T1 | codebuddy |
| T3 | `correct_chess_terms` 前端结果卡片（`web/` 目前 0 命中，用户只能读文字） | T1 | 任一方 |
| T4 | `term_fix` 全量跑 + 抽检质量，再决定是否加 `use_corrected` 并纳入缓存键 | T1 | 待定 |
| T5 | 处理 R1 的重复实现（保留 `web/tutorial/`，原型降级为实验记录或删除） | — | 待定 |
| T6 | 修 R8（补 `tests/__init__.py` + 建 `.tmp`）与 R9 的编码问题 | — | 待定 |

## 5. 日志（只追加）

| 日期 | 作者 | 内容 |
|---|---|---|
| 2026-11-30 | codebuddy | 建本文件。实测：`pytest tests -q` 61 passed；两条 LLM 通路均返回真实输出（provider=codebuddy，无需 Key）；`term_fix` 模型层首次真跑（8 段 / 1 调用 / 8 修正 / 0 拒绝）；确认 8765 仍是旧进程；原型版教程页浏览器 73/73、0 console error；记录 R1–R10。 |

| 2026-11-30 | Codex | 按用户要求暂时停用 correct_chess_terms：从 SDK 注册、工具定义及模型调用许可列表移除，提示词明确停用；保留实现与已有产物。下一步使用新视频验收生成教程 HTML；运行中的服务需重启才加载变更。 |

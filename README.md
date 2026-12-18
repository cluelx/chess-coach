# Chess Coach · 私人棋院

一个本地跑的国际象棋教程与复盘网站。本地引擎、棋谱和课程可离线使用。AI 教练通过已登录的 CodeBuddy 请求模型，资料可选仅本地。

- 三档水平（入门 / 进阶 / 高级），每档六到七节课，题目难度跟着档位走
- 课程讲解原创撰写；**演示局面全部来自题库真实题目**（逐题标注题号，可点回 Lichess 核对），
  战略类内容用手工构造局面并明确标注
- 题库来自 Lichess Puzzle Database（CC0），按主题和难度筛选入库 3.4 万题
- 每课的验收题是**固定**的同一批，隔几天回来重做才可比
- 下载安装后打开即用。练习记录、学习计划、完整复盘和上次停留的棋步保存在本机 SQLite。
- 导入 PGN 后**逐步回放**：棋盘可点、评估曲线、转折点标出「你走的」与「引擎认为更好的」两条箭头，
  同时把失误映射到知识点并给出对应练习题

## Windows 免安装包

直接从本仓库构建。请在 Windows x64 上安装 PowerShell 7、Node.js 与 uv，然后在仓库根目录运行：

```powershell
pwsh -NoProfile -File scripts/build-windows.ps1
```

成品 ZIP 和 SHA-256 位于 `desktop/dist/`。完整解压后打开 `Chess Coach.exe`。FFmpeg、Stockfish、视频识谱、Whisper 转写、FENShot 和干净的题库种子随包交付。AI 教练由测试者在设置中获取 CodeBuddy 并登录。桌面构建与测试数据说明见 [desktop/README.md](desktop/README.md)。

[教练、课程与计划迭代](docs/agent-learning-iteration/STATUS.md) · [私人棋院界面规范](docs/ui-redesign/DESIGN_SYSTEM.md) · [源码和便携版回归说明](tests/ui-redesign/README.md)

## 跑起来

### 知识库与统一教练（阶段 5 主线）

导航「AI 教练」和常驻侧栏共用会话，支持会话管理、断连恢复、开局聚合、分页证据、真实资源卡片与确认后的异步视频任务。首页可填写学习需求；训练页包含多资源学习任务，站外打开链接不计完成。

首次启动会备份数据库并添加数据表。五项并行交付已整合：数据审计、ECO 识别、122 条术语展开、教程片段索引和工具基线。正式库有 9,016 条 Praxis 证据及 25,940 条可检索问答；另外 763 条仅保留元数据。按用户要求，25 条项目原创知识不加入知识库，原课程保留。使用新界面需重启原服务。

Agent 检索为空会调整策略并继续；混合模式满足条件时补充在线检索，仅本地模式不联网。开局区分已收录线路与大类识别；资料许可、教程质量和测试范围见 [阶段 5 报告](docs/phase5-mainline-report.md)。

### 个性化训练（阶段 4）

从「训练计划」进入画像推荐、个人漏杀复习、错题与到期复习。原题库练习和复盘中的题目仍使用同一个棋盘，现在会逐步记录答案、提示、错误和耗时；错后做对与首次独立完成分别统计。新计划和计划调整都需确认，调整会保留符合新条件的当天完成进度。

复盘完成后可直接打开本盘练习。个人自动出题目前限于棋规验证的漏一步杀，不把所有引擎替代着都当成唯一答案。已有完整复盘可在画像页「纳入已有复盘」后生成相关复习题。迁移会先备份数据库，旧 `/api/attempt` 仍兼容。

详见 [阶段 4 实施、接口与验收](docs/coach_training_implementation.md)。训练工具已于 2026-12-10 完成后续真实 DeepSeek 验证，见 [真实模型验收记录](docs/coach_live_validation.md)。

### 个性化教练（2026-12-09 增量集成）

已增加默认双 PV、标准分析接口、常驻教练侧栏、画像与记忆页面、历史 PGN 去重导入和可取消的增量分析。保留原复盘接口与完整原始数据；已有完整复盘可在「画像与记忆 → 纳入已有复盘」确认后加入画像。

本机已安装 CodeBuddy SDK 的环境是 `sdk-demo/.venv`，可在项目根目录运行：

```powershell
.\sdk-demo\.venv\Scripts\python.exe run.py
```

首次加载新增数据库表前会用 SQLite backup API 生成 `data/chess_coach.db.before-coach-v1.bak`。新教练只开放固定的只读工具和受控棋盘操作；批量历史分析和记忆编辑由用户在页面确认。主教练和辅助模型默认均为 deepseek-v4.1-flash，可在设置分别配置已接入的模型。普通资料查询默认允许联网，选择“只使用本地资源”后不启动网页工具；该选项不影响 CodeBuddy 模型本身的联网认证。2026-12-10 已通过真实模型工具调用、推荐 PV 定位、多轮训练草案与执行中取消验收；此前的 401 阻塞已解除。见 [真实模型验收记录](docs/coach_live_validation.md)。

接口、文件清单、测试结果及限制见 [三阶段实施与验收记录](docs/coach_integration_implementation.md)。旧数据被截断的 PV 无法凭迁移恢复；战略和决策习惯没有足够证据时显示未知，画像置信度是启发式。

```bash
cd D:/py/chess-projects/chess-coach
python -m pip install -r requirements.txt
python scripts/fetch_puzzles.py   # 第一次：下载 + 建题库（约 5 分钟）
python run.py                     # http://127.0.0.1:8765
```

`data/chess_coach.db` 保存题库和个人数据。已有题库时直接运行 `python run.py`。复盘页的「本地复盘」可以打开多盘已保存的棋局。原浏览器还有旧版缓存时，可以用「载入旧版缓存棋谱」填入 PGN，再点「开始复盘」入库。旧数据库里只有摘要的复盘需要原 PGN 才能重新回放。

### 旧学习助手兼容接口

原独立入口已合并到「AI 教练」；旧学习接口及设置保留兼容，下面描述其原有能力。当前统一教练固定使用 CodeBuddy SDK 和 DeepSeek Flash。

- **CodeBuddy CLI**：在「设置」选 CodeBuddy，沿用本机 CLI 登录状态。默认模型 `deepseek-v4.1-flash`、推理档位 `high`，模型 ID 必须在该账号的 CLI 支持列表内。分别点击「保存并测试模型」「保存并测试搜索」；测试模型会回显实际使用的模型名。
- **自定义 API**：填写支持 Chat Completions 的服务地址、模型名和密钥。联网搜索另填 Brave Search 密钥。配置保存在本机 SQLite，设置接口不回传密钥。

一次学习请求就是一次完整的 CodeBuddy Agent 运行：同一轮里它可以先用 `search_local_materials` 查站内资料，缺什么再用 `WebSearch`/`WebFetch` 找网络来源，读到棋谱就调用 `parse_pgn_or_fen`，需要判断局面就调用 `analyse_position`（Stockfish），最后据此给建议。工具只开放网页和棋课自带的这四项 MCP 能力，默认最多 10 轮、120 秒（实测一次「查资料+解析棋谱+引擎核验」约 80 秒）；页面显示当前是在搜索、读取还是分析，可随时点「停止」。模型返回的资料 ID、来源链接和棋谱都会在本地再核验一遍，再交给棋盘回放。

对话支持直接粘贴来源链接、PGN、完整 FEN，或附上棋盘图、PGN、FEN 文件。识图使用项目内置的 FENShot 模型（`src/fenshot/`，开发模式回退读取 `models/fenshot/current`，桌面版随包分发并支持独立模型更新），图片结果仅表示棋子摆放。Lichess 对局链接可尝试导出棋谱，CodeBuddy 模式可通过网页读取整理其他来源。复盘讲解 Beta 复用 Stockfish 和 BinProp。收藏与主动保存的文案保存在当前浏览器。

### 旧档案与备份

停止服务后在项目根目录运行下面的命令。用 `list` 找到旧账号或游客档案的 ID，再用 `adopt` 将它选为个人版档案。现有记录留在原档案下，切换前会自动备份。要切回默认档案，执行 `adopt local`。

```powershell
python scripts/local_data.py list
python scripts/local_data.py adopt 旧档案ID
python scripts/local_data.py backup data/my-backup.db
python scripts/local_data.py restore data/my-backup.db
```

### 关于引擎

复盘的评估与「更优走法」由本地 **Stockfish 17.1** 提供，放在 `engine/stockfish/`。
它是传统的 alpha-beta 搜索引擎（不是语言模型），离线运行。

没放引擎仍可浏览课程和回放棋谱；评估、引擎应手与转折点需要引擎。
引擎二进制不入库（77 MB），需要的话从
https://github.com/official-stockfish/Stockfish/releases 下载
`stockfish-windows-x86-64-avx2.zip`，解压到 `engine/`。

## 目录

```
src/knowledge.py    知识点（25 个）+ 课程（20 节）的全部文案
src/demos.py        把题库里的真实题目组装成课程演示
src/motifs.py       确定性战术检测器（python-chess，无引擎、无模型）
src/engine.py       Stockfish 封装（可缺省）
src/review.py       PGN → 评估曲线 → 转折点 → 知识点
scripts/local_data.py  选用旧档案、备份和恢复 SQLite
src/puzzles.py      题库检索与固定/随机抽样
src/app.py          FastAPI 接口
web/                前端（原生 JS + 自制棋盘 + chess.js 走法校验）
scripts/            建库、选题、生成来源文档
docs/SOURCES.md     文案与棋谱的来源审查清单（由脚本生成）
docs/agent-handoff.md  Codex ↔ CodeBuddy 的交接与通信日志（状态、风险、待办、日志）
```

## 复盘怎么判定

两条独立链路：

| 链路 | 负责 | 依据 |
| --- | --- | --- |
| 引擎 | 每步评估、整盘曲线、更优走法 | Stockfish 17.1，本地，默认 20 层 |
| 棋规核验 | 把有直接证据的失误对到知识点 | 漏掉一步杀、允许对手一步杀、经核验的直接得子 |

复盘结果默认显示经棋规核验的战术解释，其他转折点显示评价变化与更优走法。

选中有替代着法的转折点后，点击「Decode 这个转折点」，按“局面概览 → 双方计划 → 走法影响 → 变化证据 → 教练总结”比较推荐着与实战着。
也可从顶部「教练分析」打开独立教学原型，输入FEN和两手棋、调整深度及分支数，并运行跨参数对照。
Stockfish 默认按两层对方应对3×2采样；BinProp 的30个概念区分持续战略与瞬时战术，去重证据保留可回放局面。
当前状态、直接变化与后续机会分别显示；采样频次不是概率，规则失败显示未知。功能在本地运行，依赖现有的 Stockfish 和 python-chess。
实现步骤、接口、测试方法与验收边界见 [教练式棋局分析](docs/coach-analysis.md)。

[BinProp](https://github.com/oripress/BinProp/tree/6c3e1a709dae51adef00b4abd17a1cc2ce90b7ed) 的国际象棋函数库及所用运行代码位于
`vendor/binprop/`，使用 MIT 许可。

## 数据与版权

| 内容 | 来源 | 许可 |
| --- | --- | --- |
| 题库 | Lichess Puzzle Database | CC0 1.0 |
| 课程文案 | 本项目原创 | — |
| 棋子图形（cburnett） | lichess-org/lila | GPLv2+ |
| chess.js | jhlywa/chess.js | BSD-2-Clause |
| Stockfish | official-stockfish | GPLv3 |

完整的逐课题目编号、每条规则、每处引用的核对方法：见 [`docs/SOURCES.md`](docs/SOURCES.md)。

## 视频识谱及 Windows 免安装包

探测和转 PGN 共用仓库内的 [Stage1 解析器](vendor/video-parser/README.md)。默认无需仓库外的 Python 环境；开发者可显式覆盖解析器目录或模型。兼容性检测会区分访问受限、分集不符、抽帧与识别故障，不下载付费或试看内容。见 [集成与验收](docs/video_parser_integration_20261216.md)。

在项目根目录运行 PowerShell 命令 pwsh -NoProfile -File scripts/build-windows.ps1，可生成 Windows x64 免安装 ZIP。见 [桌面版构建文档](desktop/README.md)。

## 教学教练与变化分析

- **AI 推荐**：输入学习主题、水平、时长和周期，生成一次学习或逐日计划；可修改计划、标记完成、继续之前的长期计划。
- **通用三档**：保留原课程，并可标记已读。
- **全部内容**：浏览知识点、经典开局及变化，或按主题、难度、开局标签、练习状态分页浏览本地题库。
- **复盘**：在棋盘直接试走，用“引擎应手”走一手，用“返回主线”回到分叉位置。只有经核验的战术才显示知识点；短将杀相似题需匹配布局、应手序列与王区攻防，并通过有上限的合法防守枚举。找不到时不凑数。

未设置密钥时会尝试使用本机 CodeBuddy CLI（需要在 CLI 中完成登录）；不可用时使用本地规则。课程、题库与复盘无需联网。需要启用模型时，在启动前配置 PowerShell 环境变量（密钥只放在后端环境）：

```powershell
$env:CHESS_COACH_API_KEY = '<你的 DeepSeek API Key>'
$env:CHESS_COACH_MODEL = 'deepseek-flash'
python run.py
```

也可设置 `CHESS_COACH_API_BASE` 使用兼容 Chat Completions 的服务。模型仅接收课程目录及推荐所需的近期对话与学习摘要，返回课程 ID；后端过滤无效 ID。模型调用失败时会回到本地规则。当前保守战术解释覆盖漏一步杀、允许对手一步杀与少数直接得子；相似题覆盖有合法且可验证变化的一到三步杀，覆盖率与精确率尚未做人工标注评估。

### 使用 WorkBuddy / CodeBuddy 的 DeepSeek

参照旧 demo，默认调用已登录的 CodeBuddy CLI，模型 ID 为 `deepseek-v4.1-flash`，推理档位默认 `high`（`codebuddy --help` 里 `--model` 与 `--effort` 会列出当前账号可用的模型与档位；`dpsk-flash` 这类简称本机不可用）。可用 `CHESS_COACH_CODEBUDDY_BIN` 指定 CLI，或用 `CHESS_COACH_WORKBUDDY_CLI` 指定 WorkBuddy 自带的 JS 入口。桌面端登录不一定等于 CLI 登录；如返回 Authentication required，启动 CodeBuddy CLI 后执行 `/login`。如模型 ID 不可用，设置 `CHESS_COACH_MODEL` 为 CLI 中可用的 DeepSeek ID。

### 棋谱导入与同步

复盘页和「画像与记忆」页均提供导入入口：
- Lichess / Chess.com：填写公开用户名，选择最近 10、25、50 或 100 局，一键导入；逐盘识别用户执白或执黑。
- 本地 PGN：上传单局或多局文件，每批最多 100 局、2 MB；同一文件需选择统一执子颜色，混合颜色请拆分。
- 已有棋局自动去重；平台 PGN 自带的时钟和评估注释会保留，不代表已经完成本地引擎分析。
- 复盘页可选一盘「载入复盘」后开始分析；「画像与记忆」可分析未分析棋局。
- 目前为手动触发同步，仅支持公开的标准国际象棋对局，不设置后台定时同步。

平台接口参考：[Lichess API](https://lichess.org/api)、[Chess.com PubAPI](https://www.chess.com/news/view/published-data-api)。平台失败、限流或网络超时会显示提示，可稍后重试或上传本地 PGN。已运行的旧服务需重启以加载新接口。


## 公共分析棋盘与复盘（2026-12-10）

- 导航「分析棋盘」或 `/#/analysis`：加载 FEN、PGN（保留注释与原变化）或完整棋谱树 JSON。试走与引擎变化单独标记，源棋谱不被覆盖。
- 设置中配置平台用户名/别名；本地混合执子 PGN 可自动匹配，未匹配逐盘选择。棋盘方向、分析视角与用户真实身份互不覆盖。
- 初始复盘默认深度20，实时目标30；设置可调整深度、Threads、Hash 和并发。实时分析固定 MultiPV=1，支持停止、继续、点击PV；切换局面取消旧搜索。
- Decode 改为手动触发：初始复盘和打开转折点不自动计算概念，已有结果仍可读取。Decode 仅重放现有PV或用户已有变化，调用完整概念库并保留原筛选机制，不重新搜索或延长变化。旧数据缺失PV时明确标记，可按需重新分析。
- 从复盘、历史证据、训练题/错题、资料、视频教程棋谱及受控教练工具进入同一个分析工作台。战术题进入引擎探索前明确结束独立练习，解答树需单独揭示。
- 算法版本：`engine-service-v3` / `winchance-v2`；旧数据保留，不自动批量重算，重复导入和复盘采用幂等更新。

测试：`python -m pytest tests -q`。可选浏览器/性能验证依赖见 `requirements-dev.txt`。
浏览器验收先使用 `CHESS_COACH_DB_PATH` 指向测试数据库副本启动服务，再运行 `python scripts/check_analysis_board_browser.py`（默认127.0.0.1:8771，可通过 `COACH_TEST_URL` 改地址）。浏览器脚本会写入测试棋局，不要对正式数据库运行。
性能复测：`python scripts/benchmark_analysis_overhaul.py`，读取 Git 基线 `0ec8045`，结果写入 `docs/analysis-overhaul-performance.json`。
完整改造、测试与边界见 [专项改造报告](docs/analysis-overhaul-report.md)。

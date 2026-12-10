# 视频教程 Agent 实施方案

实现位置：chess-coach；入口：现有学习助手。单 Agent + 确定性工具，固定 JSON 渲染，不动态生成 HTML。保留孤立子树。

|阶段|交付|验收|
|---|---|---|
|1 SDK 最小验证|deepseek-v4.1-flash 多轮对话；工具、MCP、搜索、结构化与消息流探针|真实响应、历史有效、失败明确、停止释放任务；五项能力分别记录证据|
|2 媒体与字幕|指定视频，人工字幕→自动字幕→faster-whisper|分集正确、音轨有效、全片处理、保留原始字幕与完整时间戳、缓存命中|
|3 parser 封装|复用 chess-video-parser-stage1 CLI 和恢复机制|图节点、来源时间、不确定状态、孤立根无丢失；不重复识别算法|
|4 对齐|时间候选+LLM语义选择|至少30个人工标注片段；报告候选召回、接受准确率、拒绝率；引用节点的具体出现次数|
|5 教程 JSON|章节、讲解、字幕与节点引用|schema通过；节点引用有效率100%；路径均存在；模型不得新增FEN/PGN/UCI驱动棋盘|
|6 展示|复用Board和VariationTree|章节切换、文字棋盘联动、变例回放、视频定位、孤立树可选|
|7 搜索闭环|自然语言搜索筛选单视频|3个主题跑通；失败换候选；记录来源和选择理由|

## 数据契约
media.json保存平台、视频ID、分集、媒体指纹、音视频路径与时间偏移。transcript.json保存完整字幕段、起止时间、来源和语言。alignment.json保存字幕段与graph_revision/node_id/occurrence_id的对应关系，允许未匹配。tutorial.json只引用已有节点与连续路径；原始graph独立保存。

## 运行与缓存
下载、ASR、识别由普通Python任务执行器负责。阶段保存输入指纹、配置、产物hash、状态和错误。有限重试，支持恢复。缓存覆盖媒体、模型、代码、提示词和schema版本。措辞变化不重跑识别。

## 当前实现
新增src/sdk_chat.py、web/js/sdk-chat.js及样式，学习助手切换为SDK对话预览。固定模型deepseek-v4.1-flash；工具暂为空。旧学习助手函数保留以便后续迁移。SDK锁定0.3.303。当前输出完整AssistantMessage；token级增量尚待接线验证。多轮历史仅保存在当前页面内存。

OJO参考检查：现有FastAPI+原生JS，缺少真实OJO导出基线；未转换、上传或验证OJO运行时。当前采用本地实现。


## 阶段2实现与验收记录（2026-11-29）

使用：直接在聊天消息中粘贴B站BV链接（支持p分集）或YouTube watch/youtu.be链接，并要求获取完整字幕；Agent决定调用acquire_video_transcript。定位参数不会截取媒体，始终获取全片。运行详情可下载media.json和transcript.json；完整产物及原字幕/ASR逐段文件位于data/video-intake/<id>/。普通聊天不会自动下载媒体。独立视频URL输入框与后端按字段自动触发方式已取消。

提示词要求平面2D棋盘：正面俯视、8×8网格、二维棋子，排除3D和透视实物棋盘。当前获取阶段不做画面核验，board_verified=false。工具返回带时间戳的字幕正文和产物地址，原始逐词数据留在完整产物中；尚未进行棋谱对齐。

字幕依次尝试原始轨、自动轨、faster-whisper；优先中文、英文。保留重叠时间戳和原始文本。平台字幕标记unverified_platform_track；ASR全部迭代完成标记full_audio_processed。末尾超过60秒无字幕会提示审核，不以时间覆盖率冒充准确率。

安装：在运行服务的Python环境执行python -m pip install -r requirements.txt。已在sdk-demo/.venv安装。PyAV固定>=14,<17以兼容faster-whisper，imageio-ffmpeg提供媒体合并程序。默认small/CPU/int8，可用CHESS_COACH_WHISPER_MODEL指定模型名或本地模型路径，首次使用需下载模型。CHESS_COACH_VIDEO_COOKIE_FILE可指定用户自己导出的cookie文件，不自动读取浏览器凭据。

运行支持下载重试、缓存和失败保留。停止会终止Windows子进程树。ASR失败重试重新处理全音轨；暂不支持从ASR中断时间续跑。缓存校验媒体指纹，平台字幕更新不会自动刷新缓存。

验证：5项unittest通过（URL/分集、字幕格式与重叠时间戳、产物路径限制、模拟三路回退及缓存）；Python编译和JS语法检查通过。真实BV1qh4y1R7Bd第1集获取649.509秒含音轨视频，无平台字幕，tiny模型完成369段全片转写（0.27–648.89秒），缓存再取约0.57秒。tiny仅用于工程验证，不代表默认small精度。真实人工/自动字幕、YouTube、浏览器交互和字幕人工准确率尚未验收。


## 页面导航与运行生命周期修复

后端使用独立asyncio任务执行运行，消息流只负责订阅；页面离开或HTTP断连不会中止任务。停止通过/api/sdk/runs/<id>/stop显式取消并落盘。站内返回复用当前聊天视图；刷新根据sessionStorage中的运行ID从服务端恢复历史、输出和阶段，运行中持续轮询。服务重启后遗留running记录读取时修正为interrupted，不假设任务仍活跃。当前设计用于本机单进程服务。

3项异步回归测试通过：订阅断连后继续完成、显式停止持久化cancelled、孤立running修复。浏览器手动导航尚未实测。


## Agent工具注册闭环（已实测）

src/sdk_tools.py通过SDK @tool和create_sdk_mcp_server注册parse_pgn_or_fen，复用src/mcp_server.py中的已有棋谱解析能力。模型可发现并调用工具，最大6轮；内置能力仅开放工具发现/延迟执行，不开放Shell或文件编辑。一般知识问答不强制调用；用户要求PGN/FEN校验时提示词要求使用工具。视频获取已迁移为acquire_video_transcript Agent工具，见下文。

运行记录保存完整tool_definitions及其hash；tool_events包含应用call_id、工具名、参数、成功结果或错误、耗时，并保留SDK原始事件。界面显示调用状态，运行详情默认展开工具调用记录。

真实deepseek-v4.1-flash验证：请求校验1.e4 e5 2.Nf3 Nc6，模型调用工具，收到4个半回合结果后完成回答；普通介绍请求未调用工具。运行ID分别为03cbd848edd24cfd8bdeae98014d27a8和f9f52cc0d0c14619b9dec5fd176af601。5项SDK相关回归测试通过（工具注册/成功记录、错误返回/记录、断连继续、停止、孤立状态修复）。浏览器视觉交互尚未实测。


## 视频字幕Agent工具迁移（2026-11-29）

acquire_video_transcript(url)已加入同一个SDK MCP server。只通过Agent调用；ChatInput.video_url及旧自动触发分支、独立URL输入框已删除。复用原有video_intake流程、完整字幕文件与缓存，子进程适配器位于src/video_tool.py。工具结果提供字幕段正文（保留时间戳，不把逐词概率大数组放进模型上下文）、媒体信息、完整产物下载地址、缓存和2D核验状态。较长字幕可能受CLI工具输出上下文限制；完整文件始终保留，不应将模型可见内容等同于全片语义审核。

运行记录保存tool_started/tool_progress/tool_completed/tool_failed/tool_cancelled，参数、结果和耗时。视频阶段由真实工具事件驱动，重新进入页面仍可从运行记录恢复。取消或超时会清理子进程。视频子进程上限7200秒，Agent运行上限7320秒；MCP_TOOL_TIMEOUT与SDK request_timeout_ms相应延长，配置写入运行记录。

真实deepseek-v4.1-flash测试运行d3ada191340144299ac0d1121656474f：模型从用户消息主动提取URL并调用工具一次，命中tiny缓存，返回369段字幕及产物链接，模型引用前两段原文并注明board_verified=false。8项SDK回归测试通过，包括视频工具进度、结果、错误和取消。此前真实全片下载/ASR已单独验证；本次Agent集成的真实测试使用缓存，未重新执行长时ASR。浏览器视觉交互未实测。


## 联网搜索与稀疏兼容性探测

新增SDK工具probe_chess_video(source)，命令行：python -m src.probe_chess_video <URL或本地路径> --samples 12。复用同级parser的localize.detect和Fenshot predict/权重，不运行建树或全片解析。URL通过yt-dlp提取媒体流再远程seek抽帧，不调用完整字幕工具。远程流随机访问可能传输较多数据，尚无字节预算控制。

SDK开放WebSearch/WebFetch；提示词要求搜索后探测候选，通过再获取字幕。检测输出三态、逐样本定位/非空格置信度/低分位数/静态局面检查、位置离散度。位置稳定性仅作诊断，不因布局变化否决；不要求局面连续。模型与朝向误差可能导致误判，board_verified始终false。阈值experimental-v1-unvalidated。

本地BV1qh4y1R7Bd样例4帧全部通过，约1.83秒；三维、实体棋盘及无棋盘真实对照集尚未完成，阈值未校准，不能视为正式筛选器。真实DeepSeek运行b5f33430688c4ca58528e4bce9d76cde已完成：出现WebSearch SDK事件且probe_chess_video调用成功。合成无棋盘视频被判为incompatible；8项SDK回归测试通过。真实三维/实体棋盘对照与阈值校准仍待完成。


## 搜索候选到URL探测的来源闭环修复

src/search_candidates.py只从成功的WebSearch工具结果提取候选，保存candidate_id、规范URL、search_call_id和query。工具绑定校验拒绝改用未搜索到的链接/分集或未由用户指定的本地路径。运行详情展示搜索候选。

远程抽帧采用yt-dlp获取同一URL的媒体信息，FFmpeg携带HTTP headers远程seek，保存JPEG截图及SHA256、请求时间与showinfo实际时间。核对B站video_id及分集，不读取已有本地样片，不使用缓存。每次探测80秒抽帧预算、外层120秒限时，每轮最多3次，首次探测开始后300秒不再接受新探测。网络成本目前按时间限制，downloaded_bytes=null，尚无严格字节计量。位置稳定性仍为诊断指标，阈值仍未校准。

首次自然语言无链接测试60a9d897c38f4d7ab8935a02b0eba22e从真实搜索结果完成远程抽帧，但因原max_turns=6耗尽未形成最终回答，记为失败。已改为12轮并要求找到相关兼容候选即结束，重新验收。


最终无缓存验收通过：bed03c33d07f473981ef06b3a9826222，输入仅为“帮我找一个适合转成棋谱的B站伦敦体系国际象棋教学视频……”，不含URL或本地路径。Agent搜索后检测BV1AtQJB4E48第1集；candidate绑定call_32945014379e43c8825583a9，远程FFmpeg抽帧，cache_used=false。12个请求点，11帧成功且全部通过综合检查，1帧提取失败；请求/实际时间匹配，耗时16.05秒。最终状态completed，回答引用同一视频与指标。截图证据及原始JSON位于data/video-probes/1e8229bbb921432396d9317d12faefc2/。

第二次验收还发现Windows读取运行记录时原子替换文件偶发PermissionError；状态落盘现使用唯一临时文件及短暂重试。4项来源/状态写入测试与8项SDK回归通过。仍未完成真实3D/实体棋盘阈值校准，无严格网络字节预算，不能保证全片棋谱正确；LLM自然语言解释可能有计数误差，以结构化结果为准。


## 2026-11-30 编码与付费试看修复

probe子进程显式使用-X utf8/PYTHONIOENCODING=utf-8，CLI自身也固定stdout/stderr UTF-8；父进程显式解码UTF-8，探测stderr作为诊断记录。字幕子进程同样明确编码。

新增video_access.py，在探测和下载前通过B站view API检查is_upower_exclusive及付费/试看rights，按p选取原始分集时长；访问未知、充电专属或受限时拒绝自动处理。下载先extract_info(download=False)核验，再process_info下载。下载后从媒体容器读取实际时长，与原始时长比较，容差max(3秒,2%)，不匹配时拒绝转写或标记完整。media.access与media.media_completeness独立保存，字幕处理状态与原媒体完整性分开。仅能保证时长匹配，不能证明逐帧内容无损。

缓存版本升级video-intake-v2-access-check，新流程不复用旧版本缓存；命中新缓存仍重新检查访问情况与时长。旧缓存/历史记录不删除、不改写，其中旧full_audio_processed不得作为全片完整性证明。

按用户要求，探测前置条件只强化系统提示词（包括直接指定链接也须探测成功且compatible；uncertain/失败换候选；不能用改尾斜杠重试编码错误），没有新增board_verified/compatibility代码强制关卡。board_verified仍表示二维属性未严格核验。

验证：GBK环境中文路径CLI、充电标志但pay=0、分集时长、260/873秒不完整、未知时长等测试通过；视频相关10项、SDK相关8项测试通过。真实BV1KvSVB6E7v在下载前返回access_restricted，没有执行媒体下载或ASR。

免费样片BV1qh4y1R7Bd真实重跑完成：原始分集650秒，下载媒体649.509秒，通过时长核验，tiny模型全片转写369段。


## 视频转棋谱Agent工具

新增parse_chess_video(artifact_id)，仅接受acquire_video_transcript已取得并通过完整时长核验的媒体；校验SHA256后，使用chess-video-parser-stage1/.venv/Scripts/python.exe调用现有正式CLI。结果保存在data/video-parses/<media_sha256>/，重复调用走原有resume机制；不重写识别或建树算法。返回源URL、分集、图摘要、节点/着法预览、PGN/graph/review完整路径与pending_reviews。完整graph保留孤立子树、节点ID及视频时间来源。运行详情增加识谱结果，监控面板增加识别棋谱阶段。

测试输入示例：请联网搜索一个免费完整可看的B站伦敦体系国际象棋教学视频，检测兼容性，通过后获取完整字幕并转换棋谱。最后只展示前3条字幕和前几条有来源的棋谱节点，说明识别限制及完整产物位置。

新增3项适配器回归测试通过（无效产物、不完整媒体、指纹不一致拒绝），既有8项SDK测试通过。真实自然语言全链路验证进行中，结果另附。


### 完整流程与并行验收

首轮真实Agent运行af307e04cbce4c27b8feca5ecfae07e3完成搜索→URL兼容性检测→完整字幕→完整识谱，视频BV1AtQJB4E48第1集：676段字幕；19棵树、162节点，16个分支节点；状态completed_with_pending，保留孤立树、条件连接与推断来源。字幕获取约399秒、识谱约186秒（首轮串行，不能作为并行耗时）。PGN重新读取19盘，0解析错误，仅证明棋规/格式检查，不证明画面识别准确。

按用户要求新增include_pgn参数：同时要字幕与棋谱时Agent调用acquire_video_transcript(url, include_pgn=true)。共享媒体下载与完整性核验，子进程发media_ready后同时启动字幕/ASR与parse_chess_video分支。两条分支各自记进度；部分失败返回partial并保留成功分支。独立parse_chess_video工具仍用于已有媒体单独识谱。只有前几条展示，不截短完整媒体处理。

并发顺序及字幕失败保留识谱结果2项测试通过，3项parser适配器测试与8项SDK回归通过。真实Agent复验1a8d012bc1c8406db89196ab35384bc9完成：自主搜索并检测同一视频后设置include_pgn=true，成功返回两类产物并完成回答。此次媒体、字幕及parser均复用缓存，因此不宣称它是首次并行计算性能基准；实际无缓存端到端并行耗时尚未测量。

完整产物：data/video-intake/7a5d6ac1eb6e1a585f7ae43e/transcript.json；data/video-parses/83b7a1219157f01b2a608f320e66860a296767868c82ff0d6c4e1523da5bf212/result/graph.json、all.pgn、review.html。


## 2026-11-30 筛选语义与批量搜索调整

兼容性只约束自动转棋谱（独立parse_chess_video以及include_pgn=true）；不约束单独获取字幕。uncertain或未探测的视频仍可取字幕，访问受限/完整性检查仍按原规则拒绝。兼容性要求维持提示词约束，未新增强制识谱门禁。

新增probe_chess_videos(sources)，每批1至6个视频，共用Semaphore(3)，与单视频工具共用整轮12个不同视频预算及规范URL/分集去重结果；首次探测开始10分钟后不再接收新探测。单个失败返回独立error，不中断其他候选；同一视频尾斜杠变化不重复消耗预算。

搜索最多4次，由SDK PreToolUse Hook计数并阻止超额搜索；最多32个Agent轮次。提示词要求未找到且预算未耗尽时继续探测已有候选或换中文/英文/别名/布局教学关键词；找到即停止。搜索记录显示search_summary：实际搜索数、候选数、探测数与上限；“未找到”仅描述已覆盖的范围。

批量并发/去重/12视频预算与4搜索次数/换词测试通过，8项SDK回归通过。

真实Agent测试5f267db19b3d4a849004e69897cbb8db状态completed：4次不同查询（含中文、Ruy Lopez及变例关键词），批量同时探测BV1KvSVB6E7v与BV1384y1U7qC；前者access_restricted、后者uncertain。批量耗时约11.35秒，独立有效探测约11.34秒。最终解释搜索配额耗尽与已测范围，明确uncertain可以单独取字幕。运行结构化统计提取3个候选、实测2个；模型只报告2个主题候选，因此进一步明确要求区分提取总数与相关候选数，避免混淆。


## 教程页生成工具（2026-11-30）

原型已正式化，agent 可在同一次对话内产出可打开的教程页。`design-experiments/tutorial-prototype/` 保留为算法快照，不再修改。

实现：`src/tutorial_align.py`（确定性对齐，原 align.py，逻辑未改）、`src/tutorial_page.py`（页面数据 + 落盘 + 模板注入 + 缓存）、`src/tutorial_routes.py`（`GET /tutorial/<artifact_id>`、`GET /api/sdk/video-parses/<sha256>/review`）、`web/tutorial/`（页面资源，复用 `/static/js/board.js`、`/static/vendor/chess.min.js`、本目录 variation-tree.js）。SDK 工具 `build_tutorial_page(artifact_id)` 注册在同一个 MCP server，`record` 事件与取消/错误沿用既有模式。

不生成动态 HTML：页面为固定模板，服务端把该产物的 data 内嵌进 HTML，资源走静态路径。产物落 `data/tutorial-pages/<intake_id>/{alignment.json,tutorial-data.json,meta.json}`，缓存键含 intake、media sha256、graph_revision、align 参数、页面 schema 与 build 版本，识谱产物变化即自动重算。直接访问 `/tutorial/<id>` 会按需构建，不要求先调工具。

失败语义：非法 id → ValueError；媒体完整性非 duration_verified → 拒绝；缺 graph.json → 错误并提示先 `parse_chess_video` 或 `include_pgn=true`，不返回空页面。工具只返回 `url/stats/warnings/artifacts/cache`，正文渲染与讲解由模型负责；`warnings` 覆盖 board_verified、待复核状态、疑似翻转、未附着局面、无文本证据。

验收：`tests/test_tutorial_page.py` 10 项通过（非法 id、未知产物、媒体不完整、缺 graph、真实样本统计与缓存、模板内嵌无占位符残留、缺页返回 None、工具记录/失败/空参数）；既有 SDK、parser、material、batch 回归 15 项通过。真实样本统计与原型一致：A（BV1AtQJB4E48）197 局面 / 175 入选 / 168 覆盖段 / 676 段 / 37 待复核节点 / 19 树入选 3；B（BV1XC4y1F7Z4）101 / 47 / 54 / 231。headless Chrome 在 `/tutorial/<id>` 渲染正常（A 130 个可见树节点、148 段字幕、32 枚棋子图，B 5 节点 / 31 段），静态资源全部 200，`/api/sdk/video-parses/<sha>/review` 返回 2,061,634 字节 review.html。

未完成：本机新起进程中真实模型调用因缺少 SDK 登录态失败（Authentication required），“自然语言一句话触发 build_tutorial_page”的模型决策需在用户自己的服务上复验；此前所有真实运行均在同一登录环境完成，故未把它视为代码缺陷。人工修正覆盖层仍只存内存，尚未进入正式数据流。

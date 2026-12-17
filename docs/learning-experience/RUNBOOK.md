# 私人棋院学习体验：使用和重复验收

从独立分支 feat/private-academy-learning 启动，不需要合并 main。源码用项目原开发环境在仓库根执行 `python run.py`。Windows 便携包整包解压后，双击 `Chess Coach/Chess Coach.exe`；不能仅复制 exe。首次需要真实教练时，从设置选择对应国内版 CodeBuddy SDK 并在应用内自行授权。无模型也能读课、练题、实战和回顾已有计划。

## 从哪里开始
- **首页 / 继续学习**：先建档或自由探索。保存不会请求模型，也不会创建或覆盖计划。主动请教练制定计划后先检查草稿，再采用整份。
- **其他学习入口**：独立的棋力小测、非评分棋风选择和开局建议，以及电脑实战、个人开局库、成长日历和教练成果。每页的情境帮助可关闭再打开。
- **执行与回顾**：从学习计划打开具体材料，完成记录和旧版本仍可回看。棋谱、文章或网页可自行确认读完；实际做题和保存对局需要真实完成凭据。重复请求或重练不再增加原任务数。过期任务可补学、跳过或改版重排。
- **学习与练习**：入门课和开局可试走、标注或问教练，返回不改变原课。做错题可继续或重开，查看答案不等于做对。互动复盘先尝试再看一选。视频工作台需用户主动选择任务，暂停在明确的安全阶段边界生效。
- **实战**：可选标准、开局、历史半步或自定义合法 FEN，也可执黑/随机执子。有独立的保存和复盘操作；难度标识对应程序的引擎设置，不等于人类等级分。

## 构建与验收
以仓库原有 `tests/ui-redesign/README.md` 准备绝对路径环境变量。路径指向专用测试目录、实机 Edge 与开发 Python；不要指向个人学习库。`ACADEMY_QA` 应有几个 GiB 空闲，完整打包工作根可另指定。测试截图、日志、模型用量和生成包不要提交 Git。

```powershell
pwsh -NoProfile -File tests/ui-redesign/learning-release-gate.ps1 -Gate build -WorkRoot <独立构建目录> -CacheRoot <依赖缓存>
# 输入源码和真实 Electron 必须来自同一 git rev-parse HEAD。
# 将 ACADEMY_DESKTOP 设为 ACADEMY_QA/report/gates/<提交>/package.json 的 app。
pwsh -NoProfile -File tests/ui-redesign/learning-release-gate.ps1 -Gate regression
pwsh -NoProfile -File tests/ui-redesign/learning-release-gate.ps1 -Gate new-source
pwsh -NoProfile -File tests/ui-redesign/learning-release-gate.ps1 -Gate source
pwsh -NoProfile -File tests/ui-redesign/learning-release-gate.ps1 -Gate new-desktop
pwsh -NoProfile -File tests/ui-redesign/learning-release-gate.ps1 -Gate desktop
```

真实 DeepSeek 测试需要额外授权并会消耗模型额度。仅用现有受权 CodeBuddy，不更改地区，不复制账号文件或填写真实密钥。用合成提示执行，测试回执只保留模型、流式时间、回答长度、分支及材料种类等可检查指标。

```powershell
node tests/ui-redesign/real-coach.cjs --authorized-live --source-existing-login --learning-intents
node tests/ui-redesign/real-coach.cjs --native --authorized-live --learning-intents
```

历史升级测试仅接收本次 P0 旧版基线生成的 `p0-multi-*/独立 测试配置/qa.db`（必须有旧训练、无错误抵扣）；把 `ACADEMY_OLD_SYNTHETIC_QA` 和 `ACADEMY_OLD_SYNTHETIC_DB` 指向它。执行 `node tests/ui-redesign/historical-upgrade.cjs`，再加 `--native` 重跑。内部仅打开只读基线、复制到独立档案并实际启动两次，校验内容摘要、完整性、外键和原件不变。

旧评测与最终发布候选的证据分开。完整测试并不代替真实长期使用的教学有效性评价；模型推荐也不是稳定的同一篇文本。未获得桌面授权时不能用 mock 或源码账户冒充打包版真实对话。

### 针对发布候选的补充检查

正式成绩以 REPORT.md 记录的**运行提交**为准；全部日志或修改报告有可能是之后的文档提交。复现新一次构建请用自己的空 QA 目录，避免覆盖历史证据。源码/原生 `verify.cjs` 已包含 `--verify-pause` 媒体测试，无需重复下载或专门轮询。

```powershell
node tests/ui-redesign/study-calendar.cjs
node tests/ui-redesign/study-calendar.cjs --native
node tests/ui-redesign/restart-learning.cjs
node tests/ui-redesign/restart-learning.cjs --native
python -B scripts/smoke_desktop_backend.py --entry
python -B scripts/smoke_desktop_backend.py --binary (Join-Path $env:ACADEMY_DESKTOP 'resources/backend/chess-coach-backend.exe')
python -B tests/ui-redesign/archive-learning-evidence.py <本轮的report目录> <完整运行提交> <新证据ZIP路径>
```

`study-calendar` 只调整本次新建的合成计划起始日期；`restart-learning` 会在同一独立档案中实际退出并重新启动；`historical-upgrade` 在拷贝件上做逐表内容校验。证据打包器仅白名单收取合成页面 PNG 和挑选过的数值/状态，拒绝覆盖输出包，不包含浏览器缓存、数据库、模型会话全文、凭据及日志。若需要在线教练，须在正确隔离账号中授权；其他功能不以此为前置。

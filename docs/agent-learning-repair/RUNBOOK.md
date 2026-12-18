# 2.2.1 修复回归复现

## 环境隔离
- 从这份报告指定的运行时提交建立独立工作树。使用 Windows x64、PowerShell 7、本机 Edge、Node 和项目 Python。设置 ACADEMY_QA 为独立且不在源码树内的新目录；不要指向个人数据库。测试夹具会新建合成数据目录。
- ACADEMY_PYTHON 指向项目可用 Python，QA_BROWSER 指向 Edge。NODE_PATH 指向已安装 playwright-core 的测试依赖目录。ACADEMY_LIVE_PROFILE 必须是显式授权、带测试标记的国内 CodeBuddy 隔离档。不发送、不复制凭据，不把默认日常设置改成测试档。
- 设置 ACADEMY_OLD_SYNTHETIC_QA、ACADEMY_OLD_SYNTHETIC_DB 指向旧版测试夹具，不要拿真实学习库替代。真实联网/转换仅用于获准的材料，不要求绕过任何鉴权或平台限制。

## 构建及离线门禁（PowerShell）
先用项目的正式脚本：pwsh -NoProfile -File tests/ui-redesign/learning-release-gate.ps1 -Gate build -CacheRoot <已核验的缓存> -WorkRoot <独立构建目录>。它调用 scripts/build-windows.ps1，计算完整 ZIP SHA-256，解压 ZIP，并在外部 QA 目录 report/gates/<提交>/package.json 记录提交、可执行目录、字节数与哈希。不要拿旧包或替换部件的包代替。

令 ACADEMY_DESKTOP 指向上述专用 QA 内的解压目录。运行：
- node tests/ui-redesign/regression.cjs：完整 Python + Node。将经批准的旧媒体库样本的两个 media.json、两个 transcript.json 及伦敦 graph.json 放到 ACADEMY_QA/historical-media-samples；设置 ACADEMY_HISTORICAL_FIXTURE_DATA 为该目录，可执行全部历史测例。脚本仅接收白名单内的五个文件并校验复制，不能指定日常数据库根。
- 项目 Python 执行 scripts/smoke_desktop_backend.py --binary <解压目录>/resources/backend/chess-coach-backend.exe，并运行 tests/ui-redesign/verify-packaged-web.py <解压目录> <QA 内输出 JSON>。应包含的静态文件按 SHA-256 全比对；不应分发的第三方历史素材也必须确实不在包内。
- node tests/ui-redesign/verify.cjs --web 和 node tests/ui-redesign/verify.cjs --native 分别执行完整旧矩阵与流程。对两种入口依次执行 historical-upgrade、restart-learning、agent-iteration、onboarding-experience、curriculum-journey、puzzle-journey、decision-journey、lesson-variation、play-journey、growth-works、learning-details、personas、study-calendar（均为 tests/ui-redesign/*.cjs；桌面加 --native）。
- 公有兼容分集完整转换：node tests/ui-redesign/agent-iteration-media.cjs --authorized-media；再加 --native 测实际包。此项会真的请求公开视频；取消需零任务，确认后必须能打开实际本地视频及下一棋盘。失败必须记录影响，不能改成假视频。

## 真实模型门禁
从项目根在两端分别执行两轮，每轮涵盖 plan、video、opening、london、basic、position。每种都用正常 UI 按钮/真实模型，独立 QA 数据库：
    node tests/ui-redesign/repair-live.cjs --authorized-live --journey=plan --round=1 --attempt=full
按场景和轮次替换参数，桌面加 --native。计划覆盖首次问卷、采用、只改第二天、再采用与历史状态；视频覆盖普通联网、保留第 2 项、补查新视频、仅用本地；课程逐章实际回放；局面由 PGN 导入后追问、确认并运行深度研究。测试不会自动视截图合格，必须读回答与逐章内容。

将运行结果独立交叉检查：
    python tests/ui-redesign/audit-repair-journeys.py <专用QA> --attempt full
    python tests/ui-redesign/check-public-recommendations.py <专用QA> --attempt full
    node tests/ui-redesign/export-repair-evidence.cjs <QA内尚不存在的导出目录> full
平台元数据只代表 BV/分集和平台标题可以查证，并不意味着观看过所有推荐视频。只导出经过选择的合成截图、清单与去敏收据，勿把 SDK 档、个人记录、完整浏览器档或日志打进交付包。

## 最终门禁：保留失败、选择连续通过的真实轮次

请先在 `tests/ui-redesign` 使用锁文件安装浏览器测试依赖（`npm ci`，本轮为 playwright-core 1.56.1、axe-core 4.10.3）；设定 `NODE_PATH`、`ACADEMY_PYTHON`、`ACADEMY_DESKTOP` 及全新专用 `ACADEMY_QA`。必须同时安装 Edge 及实际要检查的解压包。对照以下命令，每份真实收据保留原始 attempt 名；失败同类重跑时切换新名，不覆盖失败，不重复调用通过的模型。所有示例路径均为参数，不对生产数据库操作。

```text
python tests/ui-redesign/repair-attempt-ledger.py <本版QA>
python tests/ui-redesign/audit-repair-journeys.py <本版QA> --ledger
python tests/ui-redesign/check-public-recommendations.py <本版QA> --attempt full
python tests/ui-redesign/repair-delivery-evidence.py <本版QA> <前一版QA> <前一版运行时完整提交> <不存在的新证据目录> --runtime 9b60a0651e091a2a2353ebc2e4bc316e1bbdecf3
node tests/ui-redesign/reopen-real-plans.cjs <留存两份已采用的旧版合成QA>
node tests/ui-redesign/reopen-real-plans.cjs <留存两份已采用的旧版合成QA> --native
```

最后两条只复制已标注的独立合成测试库，启动真实新版并从旧对话重新打开两份计划；不访问真实个人档案，也不调用模型。公网视频元数据核对不等于完整观看视频。真实 SDK 随时可能超时，应披露；没有模型/没有草稿不能视为通过。双端原始回归失败若是环境问题，保留该收据，以同一二进制、原断言、全新隔离目录有针对性重试。

# Chess Coach 1.1.2：Stage1 视频识谱集成与验收

## 这次遇到的失败

在 Windows 主仓库原先实际使用的 sdk-demo Python（3.13.5，yt-dlp 2026.11.23、OpenCV 5.1.0.95、ONNX Runtime 1.24.4）里，匿名检测用户报告的 B 站 BV1KvSVB6E7v 第 1 集。未用浏览器 Cookie、账号、令牌或付费权限。

| 探测入口 | 配置的模型 | 实际返回 |
| --- | --- | --- |
| 修改前默认 vendor/video-parser | MIT chess-tiles-v2.onnx | 退出 1；access_restricted |
| 同一 Python 和同一分集，显式指向原 stage1 工作区 | v3 finetuned.onnx | 退出 1；同一原始原因 |

B 站元数据标记为 **is_upower_exclusive（充电专属）**。两条路径都在访问核验处停止，没有读流、正式下载或生成字幕。这次指定样例的失败不是两份解析器之间的算法回归，不能据此判断其它视频是否存在不同问题。没有绕过访问限制。修改后从源码实际任务调用层复验，用户界面收到访问受限及“未开始下载”的中文原因，本地诊断保留了该平台标记。

## 采用了什么

- 主仓库 vendor/video-parser 维护一份 Stage1。修改前 19 个上游运行文件中 16 个与原 stage1 逐字节相同，其余已有 Windows 图片 I/O、文件名与定位指纹适配。整合后保留全部 19 个原模块，其中 13 个仍逐字节一致，加原有 Windows 文件 I/O 辅助模块。定位、抽帧频率、ONNX 分类、稳态、拼接、局面树重建和导出算法没有另写一套。原始及维护版指纹见子目录 PARSER-MANIFEST.json。
- 探测和完整本地识谱由同一个应用 Python / 同一个冻结 sidecar 通过统一适配器启动，使用同一份代码和模型选择规则。源码模式默认不走旁边仓库的 .venv；不隐式寻找其它副本。
- 区分了访问限制、分集不符、元数据、FFmpeg、抽帧和识别等错误。页面只显示阶段和短原因。日志按任务 ID 写入 app 的 logs/agent.log（源码默认为 data/logs/agent.log）。不输出 Cookie、授权头或带签名的播放地址。
- 保留原 CLI 的 parse、resume、extract-images、PGN/图/复核页和待复核格式。保留中文路径的 OpenCV 编解码和短图片文件名（清单仍存完整 SHA-256）。实物 QA 发现 Windows 前端轮询可能短暂锁住 manifest.json，已加有上限的 Win32 共享冲突重试，并保留原子替换。
- 源码仓库里维护 release-files.json 白名单。PyInstaller 用**当前源码的实际字节**生成并内置 SHA-256 清单；已解包成品的 20 个解析器文件与仓库逐字节相同。源码开发可直接改代码，不必手动更新每个文件的哈希才能运行；新文件要加入白名单，新依赖也要更新打包锁和冻结配置。

## 模型、路径和许可

| 模型 | 文件 / SHA-256 | 行为 |
| --- | --- | --- |
| 应用原版 FENShot，MIT | chess-tiles-v2.onnx，883f6a8e639e6d6b6399b3fda0508ad772e3c6f9cefa2e678a13f27b9fa6248d | 源码与便携包默认从应用已完整性校验的模型中选取，原版包括在 ZIP 内 |
| Stage1 私有工作区 v3 | finetuned.onnx，eaa548a06387b37452143dfb44dcda44c2f207ed8b4aced1e0f3bb9d7fee0327 | 不同权重同样是 13 类 ONNX；没有确认完整分发授权，不复制到主仓库或 ZIP；可显式使用已获授权的本机文件 |

原 Stage1 工作区中另外有从视频帧取得的游标模板，不随包分发。继续使用原 CLI 的可选 --cursor 时，可指定有权使用的本机目录 CHESS_COACH_VIDEO_CURSOR_TEMPLATES。普通视频识谱不依赖游标模板。训练数据、样本视频、私有历史、凭据不在包内。内测所用 Stage1 源码没有据此获得公开分发许可；公开前另核授权。

### 源码和便携版如何选用本机模型

在 PowerShell 中，仅在确实想替换**视频**模型时设置路径：

```powershell
$env:CHESS_COACH_VIDEO_MODEL = 'D:\某个已获授权的模型目录\finetuned.onnx'
# 源码开发在同一终端启动自己的应用 Python：
python run.py
# 便携版是在同一终端启动已经解压的 Chess Coach.exe；先退出旧实例。
# 使用完移除变量，下次启动恢复应用默认模型：
Remove-Item Env:CHESS_COACH_VIDEO_MODEL
```

模型路径必须是本机已有的绝对 .onnx 路径。视频模型不替换截图模型。独立的原 CLI 仍支持 FENSHOT_MODEL。开发时如需启用独立 Stage1 目录，可另设 CHESS_COACH_PARSER_ROOT 为该目录的绝对路径，探测和识谱均用应用当前 Python，默认取那个目录的 v3；找不到时会明确报错，不静默回落。冻结版不接受解析器目录覆盖，只接受显式的本机 ONNX。

源代码直接运行时使用仓库 sdk-demo 的既有虚拟环境（新环境可安装 requirements.txt）。可从仓库根目录调用同一适配器：

```powershell
$py = '.\sdk-demo\.venv\Scripts\python.exe'
& $py -X utf8 desktop/backend_entry.py --worker probe-video 'D:\中文目录\棋局.mp4'
& $py -X utf8 desktop/backend_entry.py --worker video-parser parse --source 'D:\中文目录\棋局.mp4' --output 'D:\输出\棋局' --json
```

原 Stage1 命令见 [子目录说明](../vendor/video-parser/README.md)。原 CLI 直接运行时保持其原始定位，不自动启用 Chess Coach 的定位回退；本样例的原 CLI 支持完整产物结构和恢复 6 张观测图，但本样例未重建出走法。常规使用建议走两种应用入口；它们都启用已有定位回退，样例实测一致输出 5 个半回合；原独立 Stage1 CLI 在同一自制视频上也为 0 节点，属于定位限制，不是此次功能退化。

## 构建和交付

在主仓库根目录运行：

```powershell
pwsh -NoProfile -File scripts/build-windows.ps1
```

首次需要公开的锁定下载；本次复用了构建缓存目录，可用 -WorkRoot 或 -CacheRoot 选择空间较充足的盘。保留旧版 ZIP，后续发新版本改 VERSION、desktop/package.json 和 desktop/package-lock.json 的两个根版本字段。ZIP 下载后完整解压，双击 Chess Coach.exe。FFmpeg、Stockfish 和 CPU Whisper tiny 随新 ZIP 提供，CodeBuddy 仍由设置页按需下载及由用户自己登录。

- 产物：desktop/dist/chess-coach-1.1.2-windows-x64-portable.zip（649,464,840 字节）
- 校验：desktop/dist/chess-coach-1.1.2-windows-x64-portable.zip.sha256
- SHA-256：46b2bc06663f6a9730f69c78a9c350f94befd0e5b02e069f3fb68a1053055a00
- 原 1.1.1 ZIP 未覆盖；实测原文件 SHA-256 仍与原 sidecar 相符。

## 验收

- 源码：中文路径的自制 H.264/AAC MP4，本地探测 12/12 帧均定位且通过质量阈值，实际 PGN 为 1.e4 e5 2.Nf3 Nc6 3.Bc4；原片哈希未变。实际 SRT 交互教程返回 HTTP 200，保留视频的 Range 请求返回 206，1024 字节。识谱结果带待复核，不等于对任意视频保证准确。
- 源码原教程任务：离线重放 B 站传输，真实任务队列触发探测、字幕保存、并行 Stage1、图与 PGN、教程和保留的播放媒体；保存平台字幕分支 3 条，图 6 节点。仅替换了传输，不声称真实公开视频下载已验证。
- 主应用的显式 v3 模型：源码探测和解析写出的模型 SHA-256 一致，样例图仍为 6 节点。未将 v3 文件复制入仓库。
- 回归：源码全仓 246 通过、5 跳过（隔离环境没有历史样本数据），无失败。另检查 Git diff 空白问题。源码、打包和隔离验收日志见 .build/video-parser-integration-20261216（未纳入发行包）。
- 便携实物：从最终 ZIP 解压、校验全部 680 个 ZIP 条目与 20 个解析器源文件，再启动真正的 Electron 应用。冻结端兼容性探测同样 12/12；通过工作台选择中文路径 MP4，导出同一 5 个半回合的 PGN；使用真实包内 FFmpeg 读音轨、离线 Whisper CPU 产生 1 段带时间戳的字幕，已有 SRT 也成功生成交互教程并在 Chromium 实际解码播放（206、1024 字节、14.4 秒、1120px 宽）。此前导出的教程可再次导入播放。另实测隔离配置下从 Windows 应用启动指定本机 v3，运行清单证明所用模型 SHA-256 与指定文件相符。Stockfish 可用、题库 34,745 题、CodeBuddy 国内版默认；未用真实账号。
- 不在本轮验证范围：真实 CodeBuddy 登录和计费请求、真实可下载 B 站视频的在线下载、macOS、签名、公网发布。

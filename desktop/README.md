# Chess Coach 桌面封装

Electron 启动同一仓库内的 FastAPI 后端和 Web 前端。Windows 免安装包使用 PyInstaller 冻结当前工作树的 Python 代码。源码开发仍可用 `python run.py`。

## 构建 Windows 测试包

先安装 PowerShell 7、Node.js 和 uv。在本仓库根目录运行：

```powershell
pwsh -NoProfile -File scripts/build-windows.ps1
```

首次构建联网获取锁定的构建依赖和资源，可用参数 `-WorkRoot` 和 `-CacheRoot` 选择有足够空间的构建和缓存目录。脚本读取 `VERSION` 和 npm 锁文件，构建后在 `desktop/dist/` 写入一个完整的 Windows x64 ZIP 及对应的 `.zip.sha256`。重复运行可重建同一版本。构建阶段逐个校验打包文件，并运行包内 FFmpeg 和 FFprobe。

## 测试者使用

完整解压 ZIP，双击 `Chess Coach.exe`。在「视频工作台」可直接处理本地视频、生成 PGN、导入字幕或离线转写、创建交互教程。题库、Stockfish、FENShot、Whisper 和 FFmpeg 从包内加载。公开 B 站视频功能需要网络和可访问的视频源，访问受限的分集不会下载。在「设置」可获取 CodeBuddy 并完成登录，默认为国内服务。默认视频模型无需配置；如需使用有权使用的本机 ONNX，退出应用后可在 PowerShell 中设置环境变量 CHESS_COACH_VIDEO_MODEL 为该文件的绝对路径，再从同一终端启动 Chess Coach.exe。这个设置不影响截图模型。

Windows 测试包写入独立的 `%APPDATA%\chess-coach-portable`，使用公开题库、开局参考线和数据表初始化应用。复用已有测试资料时，可从界面导入 PGN、获得授权的资料和交互教程。第三方许可在 `resources/THIRD_PARTY_NOTICES.md`，FFmpeg 与 Stockfish 对应源码随包提供。

## 成品验收

从 ZIP 解压到新目录。使用隔离的测试账户目录，验证首次启动、题库、真实 Stockfish 分析、复盘概念、截图识别、视频转 PGN、内置 FFmpeg 解码、Whisper 及教程播放。CodeBuddy 可使用固定的官方 SDK 资产做安装和入口测试，真实登录及模型回答需要测试账号。

## 私人棋院 V2 日常使用

源码版和便携版都可从侧栏打开「视频工作台」与「收藏与课程」，从首页打开入门棋谱课。桌面外观独立保存在当前应用档案，重启后恢复；浏览器外观按站点保存。浏览器选片只在本机服务建立临时副本；便携版仍走系统选片。完成教程后可直接打开或收藏，收藏回答和课程走统一学习库；旧资料收藏继续在页面下方单列。

源码使用已安装项目依赖的 Python。如果系统的 python 没有视频依赖，可在项目根用 ./sdk-demo/.venv/Scripts/python.exe run.py 启动，或先为该解释器安装 requirements.txt。启动会保留已有知识库，不再自动清除早期项目标签对应的旧资料。

完整源/包实际运行、公开 B 站三条样本、回归矩阵、环境限制和独立升级保护见 [1.1.3 QA 验收报告](../docs/QA-FINAL-REPORT.md)。

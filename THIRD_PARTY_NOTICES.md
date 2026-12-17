# 第三方组件与许可声明

本项目桌面安装包（`Chess Coach`）随附以下第三方组件。各组件版权归原作者所有，
许可全文随包或在对应路径提供。

| 组件 | 用途 | 许可 | 版权 / 来源 | 随包位置 |
| --- | --- | --- | --- | --- |
| FENShot（ONNX 棋子分类模型 `fenshot`） | 棋盘图棋子识别 | MIT | Copyright (c) 2026 SORTINO LABS S.R.L. (kibitzo.com) | `resources/models/fenshot/LICENSE`；许可全文亦见仓库 `models/fenshot/LICENSE` |
| Stockfish | UCI 国际象棋引擎 | GNU GPL v3.0 | Copyright (c) Stockfish developers；<https://github.com/official-stockfish/Stockfish> | `resources/engine/stockfish(.exe)`；声明 `resources/engine/STOCKFISH_NOTICE.txt`，许可全文 `resources/engine/GPLv3.txt` |
| BinProp 棋理概念库（`vendor/binprop`） | 复盘棋理分析 | MIT | Copyright (c) 2026 Ori Press and Alexander Golubev | 后端冻结资源（`vendor/binprop/LICENSE`） |
| python-chess | 棋规与 PGN 解析（后端依赖） | GPL-3.0-or-later | <https://github.com/niklasf/python-chess> | 打包进后端可执行文件 |
| chess.js 0.13.4 | 浏览器端棋规 | BSD-2-Clause | Copyright (c) 2022 Jeff Hlywa；<https://github.com/jhlywa/chess.js> | `web/vendor/chess.min.js` |
| cburnett 棋子 SVG | 棋盘棋子图形 | GPL-2.0-or-later | Copyright (c) Colin M.L. Burnett；来自 <https://github.com/lichess-org/lila/tree/master/public/piece/cburnett>，未修改 | `web/vendor/pieces/*.svg` |
| Lichess Puzzle Database | 题库数据（按主题/难度筛选 3.4 万题入库） | CC0-1.0 | <https://database.lichess.org/#puzzles> | 种子数据库 `resources/seed/chess_coach.db` |
| Lichess chess-openings | 开局名称与归类 | CC0-1.0 | <https://github.com/lichess-org/chess-openings> | 知识库（仅当随包或由知识库索引构建时） |
| FastAPI / uvicorn / NumPy / ONNX Runtime / Pillow / zstandard | 后端框架与推理运行时 | MIT / BSD / Apache-2.0 等 | 各自项目 | 打包进后端可执行文件 |

## Stockfish 与 GPLv3

Stockfish 以 GPLv3 发布。安装包内的 Stockfish 是未经修改的官方 Release 二进制，
来源与版本记录在 `resources/engine/engine.json`，源码对应
<https://github.com/official-stockfish/Stockfish> 的同一 tag。GPLv3 要求随分发提供
许可证全文，因此 `GPLv3.txt` 与 `STOCKFISH_NOTICE.txt` 会出现在：
- 安装包的 `resources/engine/`（直接作为只读资源运行）；
- 开发仓库的 `desktop-resources/engine/GPLv3.txt`。

`scripts/fetch_engine.py` 在下载引擎时会同时写入上述声明与许可证文件（若本地已有
`GPLv3.txt` 则直接随包携带）。

## 未纳入桌面安装包的内容

- `web/tutorials/` 下的旧课程目录（包含版权未确认的第三方教学材料）不会进入桌面安装包；
  `desktop/chess_coach_backend.spec` 在收集 `web/` 资源时显式排除了 `web/tutorials/`。
- Windows 免安装包随附主仓库的 Stage1 视频解析器、ONNX Runtime、OpenCV、PyAV、yt-dlp
  和 faster-whisper，以及 Systran/OpenAI Whisper tiny（MIT）；其他精简构建不一定包含这些组件。
  依赖许可证请见包内通知；视频模型使用上列经授权的 MIT FENShot 原版。原项目的 v3
  微调权重、旧视频提取的游标模板和历史产物未复制到包内；本机可以配置自己有权使用的副本。
  Stage1 用户提供的工作区源码可按本次内测用途使用，不据此主张公开发布许可。
- CodeBuddy Agent SDK 和 headless 二进制不复制进分发包。测试者在“设置”中直接从
  [官方 PyPI](https://pypi.org/project/codebuddy-agent-sdk/0.3.303/) 获取固定版本，
  或选择此前从官方获取的原始 wheel。SDK 及服务适用[腾讯服务协议](https://www.codebuddy.cn/agreement/)。
  本应用不提供模型 API Key 接入，不包含开发者凭据。
- 内测包同时附上官方 Stockfish 版本对应的源文件（`resources/engine/stockfish-source.zip`）、
  python-chess 源文件和 Python 依赖许可（`resources/notices/python-dependencies.zip`）。
  模型网络权重与引擎编译说明请查阅 Stockfish 官方归档内的说明和下载脚本。

## 项目自身许可

项目自有代码的发布许可（如适用）请以仓库根目录的 LICENSE 文件或仓库说明为准；
若仓库尚未添加 LICENSE，分发前请由作者确认并补充。

## FFmpeg (Windows portable)

The portable build includes unmodified FFmpeg and FFprobe programs and shared
FFmpeg libraries from the FFmpeg-Builds Windows x64 LGPL build
`n8.1.4-24-ge1b5b997de` (release `autobuild-2026-12-15-12-47`).
Chess Coach invokes FFmpeg as a separate command-line program.
The build's license and notices, exact FFmpeg source snapshot, and pinned
FFmpeg-Builds scripts are under `resources/backend/_internal/vendor/ffmpeg`.
The binary, source and build-script archives are pinned in
`desktop/locks/media-assets.json`.

- Binary build: https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/tag/autobuild-2026-12-15-12-47
- FFmpeg source: https://github.com/FFmpeg/FFmpeg/tree/e1b5b997de
- Build scripts and dependency recipes: https://github.com/FFmpeg-Builds/FFmpeg-Builds/tree/0b392d468c422feddf541738819e53fcc5a857c4

# Chess Coach 桌面版（Electron 封装）

本目录把现有 FastAPI + 原生前端项目封装为可分发的 Windows / macOS 桌面应用，
复用仓库原有 `web/` 界面、SQLite 数据和本地 Stockfish，不另起一套前端。

## 1. 整体结构

```
Electron 主进程 (desktop/main.js)
  ├─ 选择空闲端口 + 生成随机 32 字节本机 token
  ├─ spawn 后端：开发= sdk-demo/.venv Python + desktop/backend_entry.py
  │              安装版= resources/backend/chess-coach-backend(.exe)（PyInstaller onedir）
  ├─ 轮询 http://127.0.0.1:<port>/health 直到就绪
  └─ BrowserWindow 加载 http://127.0.0.1:<port>/?token=<token>
       后端校验 token 后设置 HttpOnly + SameSite=Strict 的 chess_coach_session Cookie
```

- 后端只监听 `127.0.0.1`，并校验 `Host` 仅允许 `127.0.0.1 / localhost / [::1]`。
- 除 `/health` 外，所有请求都必须携带会话 Cookie 或 `x-chess-coach-token` 请求头；
  未带 token 直接访问本机端口返回 `401`。
- 窗口开启 `contextIsolation`、`sandbox`，关闭 `nodeIntegration`；`preload.js` 只暴露
  `window.chessDesktop`（保存密钥、更新检查等白名单 IPC）；外部链接交给系统浏览器。
- 单实例锁：重复启动会聚焦已有窗口。后端异常退出时弹窗可重启。

### 后端 worker 分派

PyInstaller 冻结后不能再用 `python -m src.xxx` / `-c` 启动子进程，统一走
`src/runtime.py::worker_command()`，由同一个 exe 的 `--worker <name>` 分派：

| worker | 用途 |
| --- | --- |
| `mcp-server` | CodeBuddy MCP 服务（开发模式旧能力；桌面版默认改自配 API） |
| `coach-auth` / `coach-worker` | 教练鉴权与后台计算 |
| `probe-video` / `video-intake` | 视频探测与入库（桌面精简版缺依赖时明确报未集成） |
| `binprop-review` | 棋理概念分析（`vendor/binprop/run_chess_review.py`） |
| `model-smoke` | 独立进程加载 ONNX 并跑一次固定输入推理 |

### 用户数据目录

Electron 将 `userData` 固定为系统应用数据目录下的 `chess-coach/`：
Windows `%APPDATA%\chess-coach\`，macOS `~/Library/Application Support/chess-coach/`。

```
database/chess_coach.db       主数据库（首次启动从随包种子库复制，之后只增不覆盖）
knowledge/                    知识库 zip 与教程索引（首次启动复制缺失文件）
models/fenshot/current|previous   FENShot 模型（current 生效，previous 供回滚）
engine/                       Stockfish（从安装资源复制）
logs/desktop.log backend.log   运行日志
secrets.bin                   API Key 密文（Electron safeStorage：DPAPI / Keychain）
data/                         运行期缓存（agent 运行、视频任务、引擎预算等）
```

应用更新或重装不会清空上述目录。升级安装包只替换只读的 `resources/`。

## 2. 开发环境运行

前置：Node.js 20+，Python 3.12/3.13 且已安装 `desktop/requirements-desktop.txt`、
`onnxruntime`、`numpy`、`pillow`、`fastapi`、`uvicorn`、`python-chess`、`zstandard`。
仓库里的 `sdk-demo/.venv` 已满足要求，Electron 会自动优先使用它（也可用环境变量
`CHESS_COACH_PYTHON` 指定别的解释器）。

```bash
cd desktop
npm install          # 首次
npm start            # 启动 Electron 开发窗口
```

开发模式同样走随机端口 + token + 用户数据目录（不读写仓库里的 `data/chess_coach.db`）。
想用仓库的 Stockfish，可先执行
`python scripts/fetch_engine.py --output desktop-resources/engine`，
Electron 启动时会把它复制到 userData 的 `engine/`。没有引擎时应用仍可运行，
仅引擎相关功能提示不可用。

## 3. 本地构建安装包

以 Windows x64 为例（在仓库根目录执行）：

```powershell
# 1) 后端构建依赖
.\sdk-demo\.venv\Scripts\python.exe -m pip install -r desktop\requirements-desktop.txt "pyinstaller>=6.11,<7"

# 2) Stockfish（GPLv3，随包分发；必须在 electron-builder 之前执行）
.\sdk-demo\.venv\Scripts\python.exe scripts\fetch_engine.py --platform win --arch x64 --output desktop-resources\engine

# 3) 可选：放入知识库压缩包（缺失时应用降级运行，不打包该文件）
#    把 chess_kb_collection.zip 复制到 desktop-resources\knowledge\

# 4) 冻结后端（onedir，产物在 dist-backend\chess-coach-backend\）
.\sdk-demo\.venv\Scripts\python.exe -m PyInstaller desktop\chess_coach_backend.spec --noconfirm --clean --distpath dist-backend --workpath build\backend

# 5) 冻结产物端到端冒烟
.\sdk-demo\.venv\Scripts\python.exe scripts\smoke_desktop_backend.py --binary dist-backend\chess-coach-backend\chess-coach-backend.exe

# 6) 生成 NSIS 安装包（desktop\dist\）
cd desktop
npm ci
npm run dist:win
```

macOS（在 Mac 上）：`fetch_engine.py --platform mac --arch arm64`，然后
`npm run dist:mac`，产物为 `chess-coach-<version>-<arch>.dmg` 与同名 zip
（zip 供 electron-updater 使用），以及 `latest-mac.yml`。

`desktop/electron-builder.yml` 的打包内容：

- `desktop/{main.js,preload.js,package.json}`
- `../dist-backend/chess-coach-backend` → `resources/backend`
- `models/fenshot/current/**` 与 `models/fenshot/LICENSE` → `resources/models`
- `desktop-resources/engine` → `resources/engine`（Stockfish + `STOCKFISH_NOTICE.txt` + `GPLv3.txt`）
- `desktop-resources/knowledge` → `resources/knowledge`
- `desktop-resources/seed/chess_coach.db` → `resources/seed`（34,745 题干净题库，无个人数据）

桌面版**不包含**：视频识谱/转写相关重型依赖（torch、cv2、yt-dlp、faster-whisper、
CodeBuddy SDK 等）以及 `web/tutorials/` 下版权未确认的旧课程。相关入口在桌面版会给出
明确提示，不影响刷题、复盘、开局、教练对话、FENShot 识图与知识库检索。

## 4. 软件更新与模型更新（两条独立通道）

### 软件更新（electron-updater）

- 触发：推送 `v*` 标签（如 `v1.0.0`），或手动运行 `build-desktop` 工作流。
- `build-desktop.yml` 在 Windows 与 macOS runner 上构建后端和安装包并上传 artifact；
  `release-app.yml` 在该工作流成功后汇总 artifact，创建 **Draft Release**。
- 在 GitHub 上手动点击 **Publish release** 后生效。发布后 Release 资产包含
  `latest.yml`（Windows）、`latest-mac.yml`（macOS）、安装包与 `.blockmap`。
- 应用内 `electron-updater` 只读取已发布的最新正式 Release；启动 6 秒后自动检查，
  也可从菜单「检查软件更新」手动触发。下载完成后再询问是否重启安装；
  失败不影响当前版本。

### 模型更新（FENShot，独立版本）

- 触发：GitHub Actions 手动运行 `release-model`，填写 `version`（如 `1.0.1`）与
  `min_app_version`；工作流会校验 ONNX（固定输入、输出 `(64,13)`、标签合法）、生成
  `manifest.json` / `SHA256SUMS`，并发布 tag 为 `fenshot-v<version>` 的 Release。
- **该 Release 标记为 prerelease 且不是 latest**，因此不会干扰 electron-updater 使用的
  `/releases/latest`；应用侧 `src/model_manager.py` 自行遍历 Releases，只筛
  `fenshot-v*` 前缀并用语义版本选出最新非 draft 版本。
- 应用更新流程（菜单「检查模型更新」或 `POST /api/desktop/model/update`）：
  1. 读取 Releases 列表，按 `fenshot-v*` 选最新版本与 `manifest.json`；
  2. 校验 `model_name / model_version / model_file / sha256 / runtime /
     runtime_version / preprocess_version / postprocess_version / min_app_version`，
     并核对本机 onnxruntime 版本（当前要求 `>=1.20.0,<2.0.0`）与本机预处理/后处理版本；
  3. 下载到 `models/fenshot/.staging-*`（上限 256MB，校验 Content-Length）；
  4. 计算 SHA256 与 manifest 比对；
  5. 用独立进程 `--worker model-smoke` 加载并推理，失败则中止；
  6. 原子切换：旧 `current` 保留为 `previous`，`staging` 改名为 `current`，并释放模型缓存；
  7. 任一步失败都不影响当前版本；成功后可在菜单「回滚模型」切回 `previous`
     （旧的 `current` 会保留为新的 `previous`，可再次回滚）。
- 首次启动时 `ensure_seeded()` 把随包模型复制到 userData 的 `models/fenshot/current`；
  已有模型永不覆盖。用户目录模型缺失或损坏时，识图会回退到随包模型。

模型目录结构：

```
models/fenshot/
  current/manifest.json + chess-tiles-v2.onnx     # 生效版本
  previous/manifest.json + chess-tiles-v2.onnx    # 上一个版本（可回滚）
```

## 5. 密钥与安全

- 桌面版设置页隐藏 CodeBuddy 选项，默认 provider 为自配 API（`CHESS_COACH_DEFAULT_PROVIDER`
  可覆盖）。
- 用户在设置页保存的 `api_key` / `brave_key`：
  - Electron 通过 `safeStorage` 加密写入 `userData/secrets.bin`（Windows DPAPI，macOS Keychain）；
  - 启动后端时通过环境变量 `CHESS_COACH_API_KEY` / `CHESS_COACH_BRAVE_KEY` 注入；
  - 后端只在进程内使用；**桌面模式下 `learning_settings` 表不写入、也不会读取旧明文密钥**。
    如果旧数据库里残留过明文密钥，桌面版不会使用它们，建议清理。
- `safeStorage` 不可用时保存密钥会报错，而不是退化为明文存储。
- 本地 token 只存在于启动参数与 Electron 内存中，不写入磁盘；页面通过一次性
  `/?token=` 换取 HttpOnly Cookie。

## 6. CI / GitHub 工作流

| 工作流 | 触发 | 作用 |
| --- | --- | --- |
| `build-desktop.yml` | 推送 `v*` 标签或手动 | Windows x64 + macOS arm64：安装依赖 → 下载 Stockfish → PyInstaller 后端 → 冻结冒烟 → electron-builder → 上传 artifacts |
| `release-app.yml` | `build-desktop` 成功后自动 / 手动（需 `tag` 与 `run_id`） | 下载 artifacts，校验版本号与资产，创建 Draft Release（发布需手动点 Publish） |
| `release-model.yml` | 手动 | 校验 ONNX、生成 manifest 并发布 `fenshot-v*` 模型 Release（prerelease、非 latest） |

仓库设置：

- 可选变量 `CHESS_COACH_KB_URL`：知识库 zip 的可公开下载地址；设置后 CI 会下载到
  `desktop-resources/knowledge/chess_kb_collection.zip` 并随安装包分发。未设置时构建
  照常进行，只是桌面包不带知识库内容（应用内显示为空/降级）。
- 可选 Secrets（配置后 electron-builder 自动签名/公证）：Windows 代码签名证书
  （`CSC_LINK` / `CSC_KEY_PASSWORD`），macOS `CSC_LINK` / `CSC_KEY_PASSWORD` 及
  Apple 公证凭据（`APPLE_ID`、`APPLE_APP_SPECIFIC_PASSWORD`、`APPLE_TEAM_ID`）。
  未配置时产物未签名，首次打开可能触发 SmartScreen / Gatekeeper 提示。
- 工作流默认使用 `GITHUB_TOKEN` 创建 Release，无需额外 PAT。

## 7. 测试与验证

```bash
# 开发入口端到端冒烟（临时数据目录、随机端口与 token）
python scripts/smoke_desktop_backend.py --entry

# 冻结产物端到端冒烟
python scripts/smoke_desktop_backend.py --binary dist-backend/chess-coach-backend/chess-coach-backend.exe

# 模型发布包自检
python scripts/package_model_release.py --version 1.0.0 \
  --model models/fenshot/current/chess-tiles-v2.onnx --output release-model
```

`smoke_desktop_backend.py` 覆盖：`/health` 版本、无 token 401、token 访问 `/api/health`、
`/?token=` 设置 HttpOnly Cookie 并返回首页、模型已安装且兼容、桌面模式密钥不落 SQLite、
无知识库时 `/api/bootstrap` 正常、无 `previous` 时回滚返回 400、模型检查离线不崩、
非法图片返回 400/422。

本次实现过程中已在本机实际验证：

- FENShot 棋盘检测从 `detect.ts` 移植为 `src/fenshot/detect.py` 后，23 张测试图与原 Node
  实现逐字节一致；完整识图输出与旧子进程版本在 5 张图上一致（单图约 0.55–3.3 秒）。
- 模型更新全流程用本地模拟 Release 验证：检查更新 → 下载 → SHA256 → 独立进程冒烟 →
  切换（保留 previous）→ 回滚；坏 SHA256 被拒绝且当前版本不受影响。
- `binprop-review` worker 输入一个初始局面，可输出 `evaluated: 30/30` 的棋理分析 JSON。
- 开发入口与 Electron 开发模式共用 `scripts/smoke_desktop_backend.py --entry` 通过。
- PyInstaller 冻结后端已在本机实际构建（Windows onedir 约 129MB）：`--version` 输出
  `1.0.0`，`--worker model-smoke` 输出 `ok shape=(64, 13)`，冻结产物通过
  `scripts/smoke_desktop_backend.py --binary ...` 全套冒烟（在受限沙箱中需加
  `--workdir` 指向后端可写目录；普通环境无需该参数）。
- `src/`、`desktop/backend_entry.py`、`src/fenshot/*`、`scripts/*.py` 通过 `py_compile`；
  `desktop/main.js`、`desktop/preload.js` 通过 `node --check`；三个工作流与
  `desktop/electron-builder.yml` 通过 YAML 解析。

**尚未在本机验证**（需要 CI 或带网络/签名的环境）：

- 本机到 GitHub Release 资产 CDN 的下载连接被重置，`scripts/fetch_engine.py` 的真实下载
  未在本地跑通；已用离线用例验证资产名匹配与压缩包解压逻辑。CI 在 GitHub runner 上执行。
- electron-builder 的 NSIS / DMG 安装包未在本地生成（仓库未提交 `desktop/node_modules`，
  且本机未验证 Electron 窗口实际启动）；对应步骤写在 `build-desktop.yml` 中，
  本地构建命令见第 3 节。
- macOS 产物未在真实 Mac 上启动验证；当前 CI 只构建 Apple Silicon（arm64）。
- 代码签名、公证、electron-updater 的实际在线升级尚未配置与验证。
- 桌面版排除了视频识谱/转写依赖，因此视频生成教程在桌面版不可用（会提示未集成）。

## 8. 常见问题

- **启动后提示后端启动失败**：查看 `userData/logs/backend.log` 与 `desktop.log`。
- **引擎显示不可用**：确认 `userData/engine/stockfish.exe`（mac 为 `stockfish`）存在；
  首次构建前需运行 `scripts/fetch_engine.py`，Electron 启动时会从安装资源复制缺失文件。
- **识图提示模型缺失**：确认 `userData/models/fenshot/current/manifest.json` 与 onnx
  文件存在；可在菜单里检查/回滚模型，或删除该目录后重启让随包模型重新播种。
- **想彻底重置本地数据**：退出应用后删除 `userData` 整个 `chess-coach` 目录即可
  （会丢失个人学习记录，请先备份 `database/chess_coach.db`）。

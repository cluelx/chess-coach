# 国际象棋入门：只吃一个兵，怎么就赢了？

这是一节样板课，时长 **4 分 51.2 秒**。第一次看，留意开场从 c4 指向 f7 的白象；最后一节从初始局面重走七步，答案就在这条斜线上。

## 直接看，或者自己摆一遍

- [播放独立 MP4](out/first-game.mp4)：普通话旁白、内嵌中文字幕。另有[独立字幕](out/first-game.zh-CN.srt)，给剪辑或检索使用。播放本片时不需要再开一条字幕。视频与源码包单独交付。
- [双击独立网页](out/first-game.html)：只需这个文件，可以断网。选择知识点，点棋谱任意一步，棋盘和解说随之切换。右上角的视频时间用于手动对照片子，不加载视频。
- 现有网站：在 Chess Coach 仓库根目录运行 `python run.py`，点击 **首页 → 国际象棋入门**。也可从 **收藏与课程 → 入门棋谱课** 或旧版教程目录进入，直接路由为 `#/first-game`。
- **重新开始**回到当前小节的起始局面。点一次棋盘使它获得焦点，按 ←、→ 切上一步或下一步，Home 回到本节开头。在章节边界可以继续切换小节。

导读：[完整脚本](out/script.md) · [逐句分镜与时间轴](out/storyboard.md) · [15 段注释 PGN](out/first-game.pgn) · [课程 JSON 副本](out/course.zh-CN.json) · [视觉规范](DESIGN.md) · [测试报告](TEST-REPORT.md)

## 导演和教学设计

| 时间 | 看什么 | 可以自己验证的问题 |
|---|---|---|
| 00:00 | 白后吃兵，先停在将死局面 | 为什么黑王就在旁边，却不能吃后？ |
| 00:14 | 棋盘、摆法、轮走与吃子 | 从白方看，浅色角格在哪边？ |
| 00:51 | 王、后、车、象、马、兵 | 哪些棋子会被挡住，为什么黑兵正前方的白王是安全的？ |
| 02:38 | 应将、将死和逼和 | 从同一局面把后放在 g7 或 f7，结果为什么不同？ |
| 03:26 | 易位、过路兵、升变 | 吃过路兵后白兵占 d6，哪一格的黑兵消失？ |
| 04:07 | 完整短局 | 回到开场问题。黑方第三回合原本还有别的办法。 |

时间显示按秒向下取整；完整帧号与小数秒保存在 JSON 和分镜中。第 15 节演示 `1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6 4. Qxf7#`，不是白方必胜定式。前面各节是独立教学摆例，**不要把 15 段 PGN 首尾拼成一盘棋**。`*` 表示演示停止，不宣称已经分出胜负。

## 文件怎么分

以下路径以仓库根目录为准；拿到 `first-game-source.zip` 后也按这个相对目录展开。请解到**新目录**，不要直接覆盖已有项目。

| 路径 | 用途 |
|---|---|
| `web/first-game/course.zh-CN.json` | **唯一课程源**。分镜、棋谱、语音文本、网页和视频都从这里读取。 |
| `web/first-game/{player.js,player.css,pieces/}` | 两种网页共用的播放器、样式和 12 个原创 SVG 棋子。 |
| `web/js/board.js`、`web/vendor/chess.min.js` | 复用原项目棋盘、走法和标记层。制作包保留这两个文件以便单独重建 HTML。 |
| `lessons/first-game/audio/` | 68 条干声和 `takes.json`，一条语句一个 WAV，24 kHz 单声道，带设置与 SHA-256。 |
| `lessons/first-game/tools/` | 课程编译、插画、分镜、动效、录音、配乐、编码、验证及打包工具。 |
| `lessons/first-game/out/` | 镜像 JSON、HTML、视频、PGN、SRT、讲稿、分镜、集成补丁。在成品目录另有源码 ZIP 和 `SHA256SUMS.txt`。 |
| `lessons/first-game/qa/` | 验收记录和可重新生成的中间文件。源码 ZIP 只保留必要的证据，不含整个临时目录。 |

网站只新增 `web/first-game/` 下的 15 个文件。制作工程、干声、语音模型、混音和视频都不在站点静态目录，不需要把制作依赖装到 Chess Coach 的运行环境。

## 重建

只查看 HTML 或 MP4 不用安装任何依赖。制作端本次使用 Windows x64、Python 3.13.5、Skia CPU、FFmpeg（带 libx264 与 AAC）、Chrome 和 Node.js。中文字体需要本机有微软雅黑或 Noto Sans SC，以及 Noto Serif SC 或宋体。数字使用 Consolas 和 Bahnschrift，也可用 DejaVu Sans Mono、DejaVu Sans。未随包分发字体。

在仓库或源码包展开后的根目录打开 PowerShell：

```powershell
Set-Location lessons/first-game
python -m venv .venv
$py = (Resolve-Path .venv/Scripts/python.exe).Path
& $py -m pip install -r requirements.txt
$env:PYTHONUTF8 = '1'

# 不生成视频：仅从现成干声同步课程、棋谱、讲稿和 HTML，执行棋规和数据一致性校验。
& $py -B tools/make.py

# 先试做开场 19 秒和全片分镜缩略图，检查 qa/pilot-0.mp4 和 qa/board-*.jpg。
& $py -B tools/make.py --pilot

# 全片编码完成后自动完整解码验收；默认 4 个编码线程。
& $py -B tools/make.py --movie --threads 4
```

默认不会重录或访问语音服务。制作工具优先使用 `CHESS_LESSON_FFMPEG` 指向的可执行文件，然后查找系统 FFmpeg、项目测试依赖、imageio-ffmpeg 自带版本。若只用现成 WAV，可不安装 requirements 中最后的 sherpa-onnx。不同 FFmpeg 版本、字体和平台可能改变图像和编码字节；`SHA256SUMS.txt` 是用来核对**本次交付文件**的，不是不同平台重新编码的通用校验值。

可选浏览器验收，需要安装 Chrome 和 Playwright Core。可用 `QA_BROWSER` 指定 Chrome 的绝对路径。QA 脚本使用临时浏览器配置，不接触用户真实数据库。主站演练要在已有可运行 Chess Coach 的原仓库执行，脚本会复制干净的题库种子到临时目录；`QA_PYTHON` 可以指定应用自己的解释器。

```powershell
npm install --prefix . --no-save --no-package-lock --ignore-scripts playwright-core@1.65.2
node tools/browser.cjs standalone
node tools/playback.cjs

# 以下两项仅在完整主仓库运行（不要在只含课程的源码包内运行）
node tools/browser.cjs both
python -B tools/regression.py
```

`playback.cjs` 会以正常速度播放约 291 秒，不拖进度条，浏览器静音；`verify_media.py` 另外解码并分析真正的音轨。检查之前务必试听。不要用 Python 的 `-O` 参数运行验收脚本。

## 改一段课程

1. 只编辑 `web/first-game/course.zh-CN.json`，不要手改 `out/` 中的镜像。`chapters[].position` 可以是 `start`、从开局走起的空格分隔 UCI，或完整 FEN。`note` 对应起始局面，`moves[].uci/comment` 对应某个着法和讲解。编译器会重新推导 PGN、SAN、FEN、吃子和将军标识。
2. `cues[].step` 表示这段解说到达的半步编号，0 是起始局面。`text` 同用于口播和字幕；若有发音覆盖字段 `talk`，改口播时一并核对。`callout` 是画面上的短提示。`effect` 关联视觉层；`marks/arrows` 用于网页标记。同一步可以对应多句解说，真正走子只发生在第一次进入该步时。
3. 只改网页解说：运行 `python -B tools/make.py`。改了口播：先运行 `python -B tools/make.py --record --pilot`，试听变更的 `audio/<章节>-<序号>.wav`，确认后再执行 `--movie`。合成器只重录发生变化或摘要校验失败的句子。要保留旧版本请先另存，重建会替换此课的派生产物。
4. 新的语音合成在本机完成。第一次使用 `--record` 时，若缺少指定版本的模型，会下载约 365 MB 的 [Kokoro 公共 ONNX 归档](https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_1.tar.bz2)。默认缓存为 `%TEMP%\chess-first-game-v1`，可设 `CHESS_LESSON_CACHE`。`tools/fetch_voice.py` 校验归档和关键文件的 SHA-256，不需要 API Key。
5. 时间轴按 30 fps 编排。`frame/untilFrame` 是镜头区间，`voiceFrame/start/end` 绑定讲话与字幕，`moves[].startFrame/endFrame` 绑定棋子和音效。`tools/timing.py` 的 `TIMES` 控制每步在一句话中的入点和长度；`score.py` 按同一帧号混音。配音长度不同会自动移动后面的片段。
6. `tools/art.py` 定义棋子（显式传 `--art` 才会重画），`palette.py` 处理字体和材质，`motion.py` 驱动合法局面，`highlights.py` 负责箭头及危险格，`panel.py` 负责放大镜和讲解区，`render.py` 合成并以管道送入 FFmpeg。调整棋型或增删章节时需要同步检查这些镜头专用的坐标和 `verify_course.py` 的基准例，不能只改一串着法就盲目输出。修改后请重新完成 `--movie`、双网页验收、正常速度回放和人工内容检查。

## 接回现有网站

主仓库已接好，不要重复应用补丁。迁移到别的同源工作副本时，复制新增的 `web/first-game/` 文件夹，然后检查 [website.patch](out/website.patch)。它只包含三处原文件的增量：`web/index.html` 引入样式与脚本，`web/js/app.js` 注册路由及入口，`web/js/board.js` 允许静态棋子前缀或 SVG 解析函数。普通页面仍使用原资源前缀。

在目标仓库运行 `git apply --check --ignore-space-change <补丁路径>`；仅在检查通过且确实需要迁移时才应用。若已有其他修改，手工合并对应代码即可，不要用套件中的 board.js 覆盖新版主仓库。运行网页无需新增后端路由、视频文件、数据库或登录。网站资源与安装包收集规则由 `tools/verify_course.py` 检查。`python -B tools/pack.py --proof --pilot --browser` 可从隔离目录重建课程试样；`python -B tools/pack.py` 用于在主仓库验收记录和交付文档齐全后生成不含 MP4 的制作源码包。

## 素材和规则依据

- 规则核对：[FIDE Laws of Chess](https://handbook.fide.com/chapter/e012023) 第 1–5 条。教学局面和解说自行编排；全片从白方视角讲解，胜负只讲常见情况，不代替比赛规则全文。
- 棋子 SVG、棋盘纹理、动效、分镜、旋律、伴奏和落子声均由本课代码生成，无外部视频、音乐采样或棋盘截图。配乐根据段落在 87、94、102 BPM 之间切换。
- 普通话为合成语音，使用 [Kokoro-82M-v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) 与 [sherpa-onnx Kokoro](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/kokoro.html) 本地推理。下载的 ONNX 归档附 Apache 2.0 许可。音色 76，常速参数 1.105，部分句子放慢。源码包只包含已合成的 WAV，不含权重或运行时二进制。
- 离线网页复用原项目的 Board 和 chess.js；chess.js 的 Jeff Hlywa 版权、BSD 两条款及免责声明完整保留在原脚本和 HTML 内。课程包用于已有 Chess Coach 项目及其维护者，发布前另行核对项目整体授权。


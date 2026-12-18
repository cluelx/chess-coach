# 私人棋院 · 第一期原创棋课
本目录位于原 Chess Coach 工作树。交付用 **out/index.html** 双击浏览全部本地成品；每片有 MP4、字幕、可下载 PGN、封面、分镜、讲稿、署名资料。**out/academy-offline.html** 完全独立，拷贝此一个文件即可离线学棋；它不内嵌任何视频。原导论仍在 ../first-game/out，未重剪。

**网站入口**：按项目原流程运行 `python run.py`，首页点「本地课程中心」，或「收藏与课程」中的同名链接。路由 `#/academy-courses`，稳定深链例如 `#/academy-courses/london`。旧 `#/first-game` 保留其原有播放器。无需登录线上 AI 或打开外网。浏览课程、跳分支、查看答案均不会自动判定完成。

## 数据与进度
- 每个视频课的制作源在 content/{id}.json；导论使用已交付的 ../first-game 数据，经只读适配用于新页面。六部新片共用 build.py、film.py 和样板的绘画、棋子、合成音色、音乐/音效组件，不再为每节复制代码。
- 小课的可维护源是 workbook.py 与 tactical.py。tactical 仅用发行种子题库的只读模式；不读取个人学习数据库。课内题区分设置局面的上一手和解题者的第一手。transfer.json 存开局等课程的**网页迁移练习**，不更改电影，不另写影片棋谱。
- publish_catalog.py 产出含稳定课程/场景/节点 ID 的 web/field-guide/courses.json；PGN 每个独立示例是一局，不人为串联。存在完全相同局面才挂接跨场景父 ID。每一节点有 FEN、SAN/UCI、解说和标记；影片时间从实际旁白与渲染时间轴导出。两边棋谱来自同一源。
- 源码/桌面服务用原学习者 ID，在现有 SQLite 中延迟新建独立 academy_course_progress 表，保存章节、步数、练习状态和用户主动完成标记。刷新、更换后端端口或服务重启不影响已有进度。独立 HTML 使用浏览器本地存储；不同浏览器/文件副本不保证共享，清除站点存储会清空离线版进度。两者刻意不互相覆盖。
- 在棋盘中按起点/终点或拖动；文本按钮可用键盘，原棋盘支持方向键与回车。练习答案是题面指定的教学选择，不必是引擎第一；“一步将死”的所有等价解独立枚举。可进入下一课、清除筛选、返回上次位置、主动完成与撤销。

## Windows 本机重建（仓库根目录 PowerShell）
已有依赖沿用仓内 sdk-demo/.venv、.tmp/test-deps、.tmp/first-game/py；没有时按 ../first-game/README.md 环境准备指引安装到隔离环境。不要升级全系统依赖。离线中文模型只放用户缓存，不入网站。首次获取需按原制作说明核对许可和哈希。以下为实际使用的入口：
```powershell
$py = 'sdk-demo/.venv/Scripts/python.exe'
$env:PYTHONIOENCODING='utf-8'
$env:CHESS_LESSON_CACHE=Join-Path $env:LOCALAPPDATA 'Temp/chess-first-game-v1'
& $py lessons/academy/tactical.py
# 单独改一部时只重建那一部；旧导论不需要重渲染
& $py lessons/academy/build.py london --movie
# 全部六部新增课：
foreach ($id in 'safety','queen-box','opening-choices','italian','london','caro') {
  & $py lessons/academy/build.py $id --movie
  if ($LASTEXITCODE) { throw "课程 $id 构建失败" }
}
& $py lessons/academy/publish_catalog.py
& $py lessons/academy/offline.py
& $py lessons/academy/source_notes.py
& $py lessons/academy/rules_qa.py
node lessons/academy/browser.cjs
& $py lessons/academy/legacy.py
& $py lessons/academy/regress.py
& $py lessons/academy/medium_qa.py
node lessons/academy/play.cjs first-game safety queen-box opening-choices italian london caro
& $py lessons/academy/listen_check.py first-game safety queen-box opening-choices italian london caro
& $py lessons/academy/rebuild_check.py
& $py lessons/academy/crosscheck.py
& $py lessons/academy/manifests.py --release
& $py lessons/academy/report.py
```
- 产品路由已落盘；**无需**重新运行 integrate.py。它仅为幂等的精确锚点迁移说明，不能拿去盲改有差异的工作树。
- 模型/音色在 build.py 改 speed、speaker 或口播时需清楚改动的输入签名；建议保留旧发布版本再重新制作。语音逐条签名缓存；每部电影签名见 out/{id}/build.json。没有无压缩帧堆积，压缩临时文件完成后再替换目标。
- 验收证据在 qa/，发布许可、原创范围与人工听音限制见 RIGHTS.md 和 ../../docs/CHESS-ACADEMY-ACCEPTANCE.md。本次未要求编辑原项目对外许可或打包发布软件。

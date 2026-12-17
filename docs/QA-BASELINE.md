# 双版本初始审计与数据保护

- 起点：Windows x64，chess-coach 主仓库 feat/desktop-packaging，Git HEAD 530917f 叠加大量用户未提交改动。工作区、VERSION 及原实物均为 1.1.2；1.1.1 同样保留。整个改造在主仓库，不重建工作树，不提交、不推送。
- 起始 1.1.2 ZIP 校验值：46b2bc06663f6a9730f69c78a9c350f94befd0e5b02e069f3fb68a1053055a00。锁定的 Electron 44.12.2，冻结后端使用 Python 3.12.13；源码实际使用 sdk-demo 下 Python 3.13.5。两版复用当前仓库 web 资源，但实际启用的前端入口、路由和权限条件不同，不是简单的 ZIP 缺文件。
- 备份：编辑前保存范围内原文件的字节快照、Git 状态和 SHA-256，见 .build/qa-1.1.3/before、git-status-before.txt、snapshot-sha256.json。既存真实数据库、账号配置和历史没有读写或迁移，不需要用真实用户文件冒险做测试副本。两个隔离档案各使用干净的内置题库种子另建 SQLite/配置。
- 启动：源码用 python run.py，环回 127.0.0.1；默认端口 8765，验收指定另一随机端口并禁用自动打开默认浏览器。便携包从 ZIP 独立解压，由 Electron 通过随机端口和一次性本机令牌启动冻结 FastAPI，工作目录离开源码目录；没有放宽桌面主进程对本机路径 API 的控制。
- 正常数据位置：源码 CHESS_COACH_DB_PATH 或项目 data/chess_coach.db，便携为 %APPDATA%/chess-coach-portable/database/chess_coach.db；Electron 为测试指定新的 userData，浏览器版指定另一个数据根和数据库。教程媒体、解析、教程 JSON、日志为各自数据根文件；派生检索索引与主 SQLite 分离。
- 事务/迁移：db.init_db 执行可重入的 schema；personal.migrate 初始化历史/训练/学习库；学习 v5 在第一次迁移前对所打开的数据库使用 SQLite backup，目标为 .before-learning-v5.bak。此次测试实际迁移的始终是新档案，学习库版本和旧用户路径不改变。审计发现旧启动机制会自动物理清除某些旧标签知识；最终不再执行该清除，两版用同一来源的隔离旧库分别验证文档、索引和收藏引用都保持。原 desktop_favorite 和浏览器 localStorage 资料保留为「旧版资料收藏」，不篡改/重新解释既存记录。
- 白名单与权限：视频依赖为仓库内 Stage1、ONNX FENShot、FFmpeg、Whisper。B站分集先按匿名官方元数据检查权限再读取媒体。CodeBuddy 主模型本轮不登录、不计费；测试仍可由真实任务生成应用内自带的教练消息，课程、回复收藏及重新打开使用真正存储，不以远程模型推理冒充。
- 起始缺陷定位：web/js/app.js 和 web/js/desktop-media.js 拦截浏览器工作台，src/app.py 只注册桌面媒体路由；收藏页查 legacy 而 Agent 存储新库；回答和课程发起依赖 prompt；桌面在线教程列表仅存在当前页面的 Map。底层任务与数据存在，缺少正确的导航、真实状态和持久查询。

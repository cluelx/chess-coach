# Stage1 视频解析器

这个目录是 Chess Coach 维护的 Stage1 主实现，不再依赖旁边的独立项目或它的虚拟环境。来源是用户的 chess-video-parser-stage1 0.1.0 工作区（无 Git 提交），原始 19 个文件的 SHA256 在 PARSER-MANIFEST.json。保留原来的模块和流程：棋盘定位、抽帧、ONNX 棋子识别、候选拼接、重建、校验和导出；改动限于集成适配和诊断。没有推断未知素材的重新分发权利。

## 原 CLI（用 Chess Coach 开发环境 Python）

在本目录用 python -m chess_video_parser --help。主要命令如下：

    python -X utf8 -m chess_video_parser parse --source "D:/示例/棋局.mp4" --output "D:/输出/本局" --json
    python -X utf8 -m chess_video_parser parse --source "D:/示例/棋局.mp4" --resume-run "D:/输出/本局" --json
    python -X utf8 -m chess_video_parser extract-images --run "D:/输出/本局" --json

原参数含 --keep-images、--review-decisions、--cursor，核心输出仍是 manifest.json、result/graph.json、result/all.pgn、result/review.html 和原审计文件。原 CLI 的 B 站 URL 输入只支持可核验的公开分集，下载的是视频轨；应用的带字幕教程用自己的媒体获取层，不走此快捷下载入口。开发直接运行源码时，可以把原来有权限使用的游标模板目录设为 CHESS_COACH_VIDEO_CURSOR_TEMPLATES 后才启用 --cursor；模板未随包分发。

CHESS_COACH_VIDEO_MODEL（或原 CLI 环境变量 FENSHOT_MODEL）可指向可信本地 ONNX。独立 CLI 会优先用本目录已有 v3 权重，否则用 Chess Coach 仓库中的 MIT 原版模型；不随这个子目录复制私人训练权重。应用模式使用经过模型管理器完整性校验的当前 FENShot 模型，保留 Windows 版定位回退，探测与解析使用同一配置。

改动这个目录还需维护 release-files.json 里的源文件白名单；Windows 构建根据工作区实际内容生成并内置仓库指纹，不用手动重新计算每个修改过的文件的 SHA256。新依赖需要同步应用和 PyInstaller 的依赖配置。请勿把视频、缓存、模型权重或未获授权的素材加入白名单。

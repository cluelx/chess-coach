# 当前架构与源码入口

保留两个独立工作树：`chess-coach` 的 main，以及 `../cc-agent-api` 的 2.3.0 API Key 版。两者未互相合并；本轮只整理文件，不改业务或取消后端。

main：`run.py` 启动本机 FastAPI/uvicorn，`src/` 为业务与 Agent，`web/` 为页面，SQLite 保存本机学习记录。`src/paths.py` 定义源码/桌面资源与可写数据目录。统一教练保留会话、计划、课程、复盘、训练、视频任务及原历史入口；以当前源码为准。

2.3.0：同样保留 FastAPI、SQLite 和网页，通过设置明确选择 API/DeepSeek 或 SDK。凭据只在本机处理，回读不返回密钥；有角色编排、独立同模型审核、隔离草稿和事务发布。细节见本工作树 `docs/ARCHITECTURE-API.md`。API Key 版功能不等于 main 当前实现。

`desktop/` 与构建脚本保留，历史 EXE、安装包和构建输出清除。取消独立后端、源码与打包共用测试流程属于后续工作，尚未实施。

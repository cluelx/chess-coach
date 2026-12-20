# Chess Coach

本地国际象棋学习、训练与复盘项目。当前仍通过本机 Python 服务运行；本轮未取消后端。

## 启动

Windows 源码一键启动可双击根目录 `start.cmd`。前提是已安装 Python 3.11 x64，首次运行需要联网。脚本自动创建 `.venv`、安装依赖、准备 Stockfish、验证 FENShot 模型、导入公共题库，然后打开网页。再次运行复用已有环境和资源。失败后修复网络再运行即可重试。

FENShot 小模型随源码提供，无需另行下载；模型缺失或损坏时请恢复完整源码。种子题库优先使用源码自带文件；Stockfish 使用固定版本官方资产。只导入公共题目，不覆盖个人学习记录。GitHub 无法访问时准备流程会明确报错，不会声称安装成功。AI 登录仍需在应用内完成，视频转写大模型按原功能流程准备。当前启动器面向 Windows x64。

```powershell
python -m pip install -r requirements.txt
python run.py
```

默认访问 `http://127.0.0.1:8765`。同时运行两版时，在第二个终端设置 `$env:CHESS_COACH_PORT = '8766'`。现有本机依赖环境可使用 `D:/py/chess-projects/chess-coach/sdk-demo/.venv/Scripts/python.exe`；不同版本使用各自数据目录，不复制个人数据库进行随意覆盖。

学习记录默认在本工作树 `data/`；资源与配置路径见 `src/paths.py`。题库、Stockfish、模型和媒体依赖继续保留。设置和密钥只在本机配置，不写入 Git。

此目录为 **main**，沿用当前源码设置中的 CodeBuddy 通道。另保留 [2.3.0 API Key 版](../cc-agent-api/README.md)，两版未在本轮合并。

## 文档入口

- [修改与实验记录](agent.md)
- [测试集、指标与结果](bench.md)
- [当前架构](docs/ARCHITECTURE.md)、[产品边界](docs/PRODUCT.md)
- [界面规范](docs/ui-redesign/DESIGN_SYSTEM.md)、[资料来源](docs/SOURCES.md)
- [第三方声明](THIRD_PARTY_NOTICES.md)

旧安装包、EXE 和构建输出已清理；`desktop/` 与构建脚本保留。后续再改造源码和打包运行方式。

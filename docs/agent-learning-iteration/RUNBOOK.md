# 2.2.0 运行和验收

源码仍通过项目已安装依赖的 Python 在仓库根运行 `python run.py`。Windows Full 便携版须先完整解压，再运行 `Chess Coach.exe`；不要只拿走 EXE。FFmpeg、Stockfish、FENShot、离线 Whisper 和 25 节交互课程随包；独立教学 MP4 和录音/模型缓存不进入软件包。国内 CodeBuddy 从设置下载或选择已安装 SDK，由使用者自行授权。

## 功能路径
- 首页「今天学什么」按准确版本和章节打开计划；「其他学习入口」按诊断、实战、资料、成果分组。阅读课程不用登录。
- 设置的主教练和辅助模型共用已授权 SDK。辅助调用默认 DeepSeek Flash、low（SDK 最低档）、仅处理意图和标题，无工具；可关闭。其他模型只有该 SDK/账号实际适用时才可填，不能据配置就算支持。
- 聊天框「只使用本地资源」约束资料搜索，不等于断开模型网络。普通任务直接运行；复杂研究的编辑/确认不更改网络开关。原始请求优先于可展开复查的辅助解读。
- 视频卡片：观看 → 点击「转换为本地棋谱」核对原站公开元数据、分集、本机模型 → 用户确认 → 同一视频工作台。预检不下载内容；不同 B 站域名、跟踪参数与同一分集共享身份。免费公开源也可能因网络不可用、棋盘识别失败而不能处理。
- 收藏回答、加入学习计划、采用新计划按按钮文字直接完成。若采用会替代目前执行的计划，会明确提醒；旧版仍可查看。课程分章按本人可用时长分配，可选择具体章节；同章从任一入口完成都会更新当前计划，显示实际日期，单独重复学习不再计为另一次完成。

## 复现验收
在以前置报告确认的绝对路径环境变量基础上：[原回归说明](../../tests/ui-redesign/README.md)、[2.1 相关旧样本和验证说明](../learning-experience/RUNBOOK.md)。临时档案不得指向个人数据库；使用有充足空间的单一解压目录。

```powershell
pwsh -NoProfile -File tests/ui-redesign/learning-release-gate.ps1 -Gate build -WorkRoot <独立构建根> -CacheRoot <验证过的依赖缓存>
pwsh -NoProfile -File tests/ui-redesign/learning-release-gate.ps1 -Gate regression
pwsh -NoProfile -File tests/ui-redesign/learning-release-gate.ps1 -Gate source
pwsh -NoProfile -File tests/ui-redesign/learning-release-gate.ps1 -Gate new-source
pwsh -NoProfile -File tests/ui-redesign/learning-release-gate.ps1 -Gate desktop
pwsh -NoProfile -File tests/ui-redesign/learning-release-gate.ps1 -Gate new-desktop
node tests/ui-redesign/agent-iteration.cjs
node tests/ui-redesign/agent-iteration.cjs --native
```

经授权才用 `--authorized-live` 执行 `tests/ui-redesign/agent-iteration-live.cjs`，源码和 `--native` 分开。保持仅合成提示；保存模型/权限/真实搜索调用/耗时摘要，不保存密钥、用户原文或原始回复。需要公开 BV 格式/交互教程时运行 `tests/ui-redesign/agent-iteration-media.cjs --authorized-media`（原公开分集可能后来下架或受限）。失败、受限、无权访问应明确标记，不能把本地样本或测试替身描述为真实联网通过。

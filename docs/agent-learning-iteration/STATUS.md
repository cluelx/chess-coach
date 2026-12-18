# 教练调度与学习体验迭代 · 进度

## P0（进行中）
- 正式依据：REQUIREMENTS、PLAN、CLEANUP；实测初始 main/原树 0df1158，开发树 feat/private-academy-learning 3ac6013。原树有课程中心未提交修改及独有报告、源码、素材。后续只按路径逐项合并，不能覆盖其他 WIP。
- D 盘实测 1,462,951,936 B。执行经授权的依赖清理：旧 .tmp/test-deps 859,342,622 B，chess-agent/.venv 2,004,646,040 B，ai-chess-trainer/.venv 173,014,770 B、desktop/node_modules 460,962,627 B。每项确认无 Git 跟踪、续接点和活动可执行文件，核对范围后以同一 shell 删除；D 盘回升至 5,079,621,632 B。原始数据/权重、预览包、旧库样本和课程源未删除。
- 起手核查发现：普通找视频打开研究确认，学习计划在浏览器被无条件缩成 local；后端将交互非研究的 WebSearch 从可用工具移除并在 hook 中拦截。聊天标题主要是问题片段；课程进度和计划任务没有按稳定章节身份协同。P0 浏览器复现脚本已加入，待留存回执。
- 同盘上一轮最新临时解压副本缺少 Electron ICU/动态库，报 Invalid file descriptor to ICU data；正式 ZIP 和 D 盘旧完整对照副本保留。不能把启动故障认作模型登录失败。
- 实际启动源码并用 Edge 隔离档案执行基线：短问题“帮我找几个伦敦体系视频”出现“确认研究计划”；正常“两天学习计划”从 mixed 丢到 local；空对话是“新对话”，缺少辅助模型配置和统一加入计划入口。首页已提供电脑实战、开局库、成长记录，尚无本地课程中心/后台任务直达。基线报告保留在 D 盘原隔离 QA report/evidence/agent-iteration-p0.json。
- D 盘完整旧对照 Electron 实际请求 DeepSeek 首轮返回 auth_required。已向主线程提供原专用档案的国内 CodeBuddy 手工登录路径；其余工作继续。

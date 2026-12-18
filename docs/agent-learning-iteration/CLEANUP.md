# D 盘清理清单
2026-12-18 只读扫描。D 盘 Free 1,465,987,072 bytes（约1.37 GiB）。下表均为逻辑容量，实际释放受硬链接/压缩等影响；执行前重测。目录根 D:\py\chess-projects。当前扫描为只读，未删除文件。

## 第一批，先于打包
| 路径 | GiB | 操作 |
|---|---:|---|
| .chess-coach-learning-qa-20261218 | 4.60 | 保留 delivery-e490669d2/Chess Coach（1.28）直到新产物可用、report（0.039）及 RUNBOOK 所需 p0-multi-* 合成旧库最小样本；核对隔离 QA 无用户数据，归档报告/最终必要证据后删除其余测试环境、重复解压与缓存。预计约3.2 GiB，依留存调整 |
| chess-coach/.tmp/test-deps | 0.80 | 旧测试依赖，确认无运行进程后删，可复装 |
| chess-coach/.tmp/phase5-final | 0.659 | 旧验收快照，确认必要复现记录和日志已留存后删 |
| chess-coach-release-fix-20261216/desktop/dist | 1.07 | 旧 preview-1.0.1 产物，核对没有发布回滚唯一副本需求后删 |
预计约5.7–5.8 GiB，条件满足后优先执行。chess-coach/.tmp 合计1.71，剩余部分逐项审查脚本与评测记录。

## 第二批，旧项目
| 目录 | GiB | 核实情况及动作 |
|---|---:|---|
| chess-agent | 4.05 | 有未提交源码和备份，main 196db55，本地分支无可见远端跟踪记录；不可凭存在 origin 就认为可回溯。先删可重建 .venv 1.87；审阅差异、保护有效代码/独有数据、验证提交或独立归档可恢复后删除整个旧项目。data/raw 1.38 包含公开题库与棋谱，核对下载来源和本地加工数据 |
| chess-video-parser-stage1 | 3.21 | 独立目录没有 Git。正式 app 默认使用 vendor/video-parser；实验 video_screening_v2/backend.py 仍引用旧目录。顶层有3个不同脚本 changes.py、cursor_detection.py、recognize_tiles.py；6个独有脚本 audit_subtitle_breakpoints.py、baseline_subtitle_dataset.py、build_subtitle_dataset.py、evaluate_subtitle_run.py、train_subtitle_fenshot.py、verify_subtitle_dataset.py。保护必要源码、模型、训练数据及最终成果，迁移仍有价值的实验入口。archive/outputs 2.42 分别判断训练样本与可重建中间结果，清理后以内置 parser 实际测一次 |
| ai-chess-trainer | 0.86 | 有未提交源码、REPRO_NOTES、codebuddy_client。先保留有价值的改动并验证恢复，清除 node_modules 和 .venv，再淘汰 |
| chess-video-lab | 0.96 | 包含模型、实验材料，sdk-demo/videos.py、import_silman_course.py 有引用。核实其独有数据、课程源、迁移或归档后清理 |
| qwen3-vl-video-screening | 0.01 | 已删 venv，保留有价值脚本与结果后清理 |
合计上限9.09 GiB，归档后实际净释放另计。归档应可验证恢复，敏感配置不进入 Git。若本地容量有限用已有安全归档位置或征求用户安排。先处理可重建依赖；无需等全部归档才继续。

## 第三批，Chess Coach 工作树与桌面应用
| 路径 | GiB | 操作 |
|---|---:|---|
| chess-coach | 6.59 | 主仓库，.git、用户 data（1.85）、有价值独有实验和未提交文件需保留；整合后切到 main，逐项清理旧生成物 |
| chess-coach-main-v2 | 0.68 | main 当前工作树，存在未跟踪 docs/learning-experience；先核对迁移，再正常解除工作树、把 main 检出在主仓库 |
| chess-coach-learning | 0.70 | 最新功能分支；经 main 集成和验收后清理重复工作树 |
| chess-coach-release-fix-20261216 | 1.39 | 与旧 baseline 关联，60 个状态项，核实已吸收或归档独有更改再清理；其中 dist 1.07 与第一批重叠 |
| chess-coach-v2 | 0.12 | 230 个状态项，保存独有报告/源码后移除 |
| app/Chess Coach | 1.28 | 旧桌面应用，定位真实数据根，迁移用户档案、课程、历史、设置、合法登录方式等必要数据，实际启动最新版本核实后淘汰 |
| app/Chess Coach Full | 0.95 | 同上；最终只保留最新正式版本和必要数据，避免新版与旧版重复占空间 |
旧工作树容量不含主仓库且与第一批重叠，不能直接累加为可释放空间。用 git worktree list、status、diff、log、分支包含关系和数据树检查；无损恢复的重复分支用 Git 正常删除。保留最终发布包及必要验收文件，确认 main 正常启动。

## 其他候选
argus 3.47 GiB 中 .venv 1.63、weights 1.05、Git 约0.64。独立模型/训练项目，核实用途及本地 Git/LFS 历史，优先清可复建环境；模型按实际需求归档。check review-workbench-preview、chess-coach-acl-recovery (<0.01 GiB)；确认预览/ACL 恢复记录无用再处理。不要把个人棋谱、模型唯一副本、训练真值、凭据或未归档工作当成重复文件。删除前逐项核对绝对目标和保留项，核实无运行中构建；删除后检查文件缺失、主仓库状态、测试入口及磁盘容量。

# 私人棋院 · 学习体验升级进度
基线：本地 main 0df1158；开发分支 feat/private-academy-learning，main 和既有 V2 工作树不变。需求存档 f07f5b3。
- P0 进行中：三套隔离的浏览器、用户档案和种子库，从 run.py 的首页进入。使用原 2.0.0 已校验 ZIP 的引擎/模型资源，不接日常学习记录。
- R01–R18 均待本轮验证，不以旧版通过代替本轮验收。P1–P6 待执行。
- 证据：外部 ACADEMY_QA/report/evidence，截图 ACADEMY_QA/report/screenshots；实际路径保留在开发机。
- 操作：按 PLAN.md 和 tests/ui-redesign/README.md 设置隔离环境，运行 node tests/ui-redesign/entry-audit.cjs；后续测试、提交及异常在此追加。

## P0 已完成
- 三个独立 run.py + Edge 档案，从空白档案和同一份 34,745 题种子运行。A 可以跳过问卷进入入门课，未发现电脑对弈入口。B 的 25 分钟被旧模板折算为 8 题；首次练习没有重做按钮。C 实际导入 7 半步 PGN，Stockfish 有候选但无互动复盘。
- 控制实验：009wR（mateIn2），首步正确后走错，V2 会退回正确位置，但继续做对不计原任务（0），刷新后任务中无该题身份；候选版本同样路径保留局面、计 1、可以在原任务找到该题并重做。已修复点击条件切换前旧列表导致的 HTTP 400 竞态。
- R10：新增主动查看答案（不计完成）、逐着演示、重做、计划内题目身份和辅助完成；保留旧客户端、旧计划逻辑和干净/辅助成绩分类。R11：新增逐步合法引擎一选、双方/自己/失误筛选与可揭晓的隔离互动棋盘。真实复盘对照和黑方筛选通过。R10/R11 全场景交叉验证待 P5–P6。
- 证据：learning-p0.json、multi-baseline.json、multi-candidate.json、decisions.json 及 p0/ 截图。下一步 P1。
P1：三项建档、用户自主邀请教练、从零入门、首页继续入口、三类诊断、基础情境帮助和密度设置、入门课章节和着法持久保存已接通。真实 Edge 使用 25 分钟合成档案，未创建训练或调用模型；reload 后第 4 节第 1 着、棋风不记对错、专业模式和关闭指南均通过。证据 onboarding-experience.json。
P2：新增有版本的混合计划，教练可通过 get_study_materials / draft_study_plan 使用档案和具体材料，仅生成草稿；用户确认整份采用。真实页面验证课程定位、固定题目、仅看解答不计成绩、实战先决条件、重复采用、局部改版后保留完成状态与历史。四种任务浏览器证据 curriculum-journey.json；更多材料类型及真实模型待 P5–P6。

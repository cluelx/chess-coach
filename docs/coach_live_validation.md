# CodeBuddy DeepSeek Flash 真实验收

日期：2026-12-10，Asia/Shanghai。用户已明确允许使用 DeepSeek 额度进行测试。模型固定 `deepseek-v4.1-flash`，使用当前已安装的 CodeBuddy Agent SDK，没有使用模拟模型代替以下验收。

## 结果

当前登录有效，此前 401 阻塞已解除。以下四个真实场景通过；浏览器 pageerror 为 0。

| 场景 | 实际验证 | 用时 |
| --- | --- | ---: |
| 复盘工具与棋盘控制 | 模型调用 get_current_position、analyze_position、get_review_comparison、request_ui_operation；回答引用真实评分/PV/决策 ID；前端最终停在推荐 PV 第 1 半步 `Rxe2+` | 13.671 秒 |
| 多轮训练与草案 | 重启隔离服务后恢复同一应用会话；模型正确回顾上一轮推荐着，调用 get_user_profile、get_training_plan、recommend_puzzles、propose_plan_update；真实确认卡显示，正式计划 revision 未改变 | 12.315 秒 |
| 执行中取消 | 真实请求已启动 analyze_position 时点击停止；工具记录 tool_cancelled，运行记录 cancelled，前端恢复可发送状态 | 7.496 秒（含等待模型开始工具） |
| 推荐质量专项 | 模型使用真实工具推荐个人题和 Lichess 题，正确区分前置走法后的白/黑执棋方，不输出解答，并明确小样本不能认定长期弱点 | 22.186 秒 |

第一项真实工具的 Stockfish 返回身份为 17.1。普通复盘与现场搜索深度不同，模型报告了各自的搜索依据和视角，没有把假设 PV 当作实战真实后续。

应用会话是 SQLite 消息持久化后重建上下文；本次没有把它描述为 SDK 原生 resume。确认卡只显示建议，本次没有点击真实模型提出的确认按钮，已验证未自动修改计划。页面上的最终回答和工具事件实际通过 NDJSON 展示，但本轮未测量逐 token 首字延迟。

## 测试中发现并修复

1. **PV 跳步范围被忽略。** 初次模型先 select_pv，再用带 role/decision_id 的 jump_ply 定位 PV，原后端却忽略范围、跳回实战主线。现在完整 PV 范围的 jump_ply 规范化为 select_pv；不完整范围返回错误，无范围的 jump_ply 仍定位实战主线。增加对应单元回归，并经真实模型复验。
2. **推荐工具泄露答案与前置局面混淆。** 原适配器将练习页所需 solution/pre 原样交给模型，真实回答直接给出了答案，还把前置走法之前的 FEN 与之后的解答混用。现在 Agent 只收到题目摘要、已应用前置一手的完整 FEN、to_move、来源和理由，不收到 solution 或个人题原始证据里的解答。练习页面仍使用完整原数据，不受影响。系统提示也明确只推荐时不主动给解答。
3. **不同主题的证据错误关联。** 每道题的 evidence_refs 现在只保留与该题主题相交的证据；用户显式指定主题但未匹配本盘战术时，明确标为用户指定，不声称同类失误。
4. **验收脚本过早结束。** 训练确认卡也有 primary 按钮，原脚本用泛选择器判断“发送结束”，误识别确认按钮并关闭了正在回答的页面。测试定位已限制到聊天 form 的发送按钮，并只续测未完成场景。

诊断过程中共启动 6 次真实 Agent 运行，包含首次 UI 范围问题及脚本提前结束的诊断运行；一次运行内部可能包含多轮模型/工具交互，因此不能把这个数字等同于提供商计费请求数。每次运行最多 120 秒，未升级 SDK、下载数据、自动重新登录或切换模型。当前应用未保存这些请求的精确账单/用量，本报告不估算消费金额或剩余额度。

## 数据隔离和产物

使用 `.tmp/training-browser/seed.json` 指向的合成验收数据库，经 SQLite backup API 复制为 `.tmp/live-coach/live-*.db`。测试服务仅监听 `127.0.0.1:8768`，已自动停止。没有对用户真实历史库执行写入或迁移；检查时仍有 29 条 review_log、2 条 review_detail、7 条 attempt。

- 完整最终用例与回答：`.tmp/live-coach/cases.json`。
- 首次 UI 问题：`.tmp/live-coach/initial-ui-failure.json`。
- 脚本提前结束记录：`.tmp/live-coach/premature-test-end.json`。
- 训练确认卡截图：`.tmp/live-coach/training-proposal.png`。
- 推荐质量截图：`.tmp/live-coach/recommendations.png`。
- 隔离数据库的 coach_job.progress 保留真实工具输入、输出、耗时与取消事件。

最终完整本地回归：**118 passed**，仅有既有 Starlette/anyio 弃用提示；`node --check` 和 `git diff --check` 通过。

## 修改范围与复现

修改：`src/coach_agent.py`、`src/training.py`、`tests/test_coach_integration.py`、`tests/test_training.py`、README 及本报告。新增 `scripts/check_live_coach.py`、`scripts/check_live_coach.cjs`。保留工作区其他已有修改，包括已有重授权功能。

```powershell
# 会实际消耗模型额度；只在用户允许时运行。
.\sdk-demo\.venv\Scripts\python.exe -B scripts/check_live_coach.py
```

需已有 `.tmp/training-browser/seed.json`、Node、Playwright 及 Edge；本次使用捆绑 Playwright 的 NODE_PATH。`--training-only` 可从上一份隔离运行续测训练与取消；`--recommendations-only` 只做推荐质量专项，避免重复消耗已通过场景。

这些结果证明本机、当前账号、当前样例可真实运行，不代替全部棋局类型、网络异常、长会话、所有工具组合与回答质量的系统评测。

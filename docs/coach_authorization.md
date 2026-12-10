# CodeBuddy 页面重新授权

入口：任意页面右下角「AI 教练」。真实请求收到 SDK 的登录失效错误后，侧栏显示「重新授权」。打开侧栏也会读取当前服务进程记录的授权状态，不主动调用模型或探测本地凭据。

使用流程：

1. 点击「重新授权」，确认更新本机 CodeBuddy SDK/CLI 登录。
2. 点击「打开授权页面」，在新标签页完成 CodeBuddy 登录。页面每秒查询一次本地授权进度，最长等待 300 秒；可取消。
3. 完成后点击「恢复上次问题」，检查当前棋盘局面，再点击「发送」。不自动重发或消耗模型额度。

授权状态「已完成」仅表示 SDK 授权流程完成；下一次真实请求成功才记录为「最近一次请求授权有效」。不把缓存凭据存在当作服务端授权有效，也不承诺登录永不过期。普通请求继续使用 SDK 管理的本地凭据，不新增凭据配置文件，不向前端返回账号信息或令牌。授权链接仅保留在当前授权任务的内存中，响应禁止缓存。

## 实现

- `src/coach_auth.py`：状态、用户确认、同源检查、单任务、超时、取消；`GET /api/coach-v1/auth`、`POST /api/coach-v1/auth/start`（`{"confirmed":true}`）、`POST /api/coach-v1/auth/cancel`。
- `src/coach_auth_worker.py`：调用已安装 SDK 0.3.303 的 `logout()`、`authenticate(timeout=300)`、`AuthFlow.auth_url`、等待流程和 `AuthFlow.cancel()`。仅在用户确认后启动。先退出旧登录，避免 `authenticate()` 对失效缓存直接返回。
- SDK 在取得 AuthFlow 前取消时存在清理缺口，因此授权独立运行于子进程；Windows 取消/超时会终止授权进程树。服务退出也会停止授权。
- `src/coach_agent.py`：补齐 `ErrorMessage` 和 `AssistantMessage.error`，错误不再作为正常回答保存；授权期间拒绝新教练请求。
- `src/app.py`：路由注册、停止授权任务。
- `web/js/coach-sidebar.js`：失效提示、确认按钮、授权链接、取消、手动恢复问题。恢复后使用发送时的当前页面上下文。

## 验证与限制

本轮全量 `python -B -m pytest tests -q`：117 项通过，1 项已有 Starlette 弃用警告。`node scripts/check_coach_auth_browser.cjs`：离线浏览器回归通过（所有 API 拦截；覆盖首次不探测、不自动授权、失效提示、取消确认、授权链接、取消流程、手动重发、成功清除提示）。新增 `tests/test_coach_auth.py`，并扩展 `tests/test_coach_integration.py`。

本轮没有运行真实 logout/authenticate，没有操作现有账号或调用模型。新页面授权链路的真实浏览器登录尚未验收。SDK 更新后需重新核对 API；网络或账号策略仍可能导致授权失败。

面向当前单用户本地服务；授权状态和等待任务随服务重启清空，凭据由 SDK 管理。重新授权会影响共用本机 SDK/CLI 登录的其他进程。已知应用内正在运行的 Agent 会阻止授权启动，但无法检测其他终端的 SDK 任务。不要把本地服务直接作为公网多用户服务部署。

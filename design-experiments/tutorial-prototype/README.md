# 教程原型：字幕 ↔ 棋谱 确定性对齐 + 展示页 + 人工修正覆盖层

**状态：原型快照，不再修改。** 正式实现已迁入 `src/tutorial_align.py`（对齐）、`src/tutorial_page.py`（页面数据 + 落盘 + 模板注入）、`src/tutorial_routes.py`（`GET /tutorial/<artifact_id>`），并注册为 Agent 工具 `build_tutorial_page`；页面资源在 `web/tutorial/`。本目录只作为算法与验收数字的参照，请勿在此继续改动。

数据源（两个真实样本，同一套代码）：

| 样本 | 视频 | 字幕 | 棋谱（parser 产物） |
|---|---|---|---|
| A（默认） | `BV1AtQJB4E48_p1` 伦敦体系，1209.8s | `faster-whisper small` 繁体 676 段 | 162 节点 / 19 棵树，入选 3 棵（141 节点），孤立 16 棵（21 节点） |
| B | `BV1XC4y1F7Z4_p1` 西班牙开局，889.4s | `faster-whisper small` 简体 231 段 | 74 节点 / 43 棵树，入选 8 棵（34 节点），孤立 35 棵（40 节点） |

## 运行

```powershell
# 0) 可选：用真实工具函数产出素材（与 SDK 工具同一条代码路径，命中缓存则秒级返回）
python design-experiments/tutorial-prototype/fetch_materials.py "https://www.bilibili.com/video/BV1XC4y1F7Z4?p=1"

# 1) 对齐 -> 2) 生成页面数据（默认样本 A）
python align.py [--intake ARTIFACT_ID] [--out alignment.json]
python build.py [--alignment alignment.json] [--out tutorial-data.js]

# 样本 B
python align.py --intake de0861facf3544ddd8587689 --out alignment-ruy-lopez.json
python build.py --alignment alignment-ruy-lopez.json --out tutorial-data-ruy-lopez.js
```

双击 `index.html` 看样本 A；`index.html?data=tutorial-data-ruy-lopez.js` 看样本 B（file:// 直开或任意静态服务均可；相对引用 `../shared` 的棋盘组件与棋子图）。解释器需含 `python-chess`（本仓库为 `sdk-demo/.venv`）。

## 方法（无 LLM）

1. **树入选与问题标签**：`node_count ≥ min_tree_nodes(3)` 的树记为“入选树”，其余记为“孤立子树”。**孤立子树不再被丢弃**：它们与入选树一样参与字幕对齐，只在每个节点/每次出现上打 `isolated_tree` 标签，页面统一显示“未入选 · 很可能需要修正”，并默认在“仅入选树”范围里折叠。
2. **occurrence 归属**：每个画面出现时刻（`sources[].time_s`）归属到**覆盖它的字幕段**；落在字幕空隙时挂到 2.5s 内最近的段边（本视频 4 个空隙，最大 1.6s）。一个 occurrence 只属于一个段 → “每个局面对应一段话”。
3. **路径一致性**（安全网）：按时间序维护每棵树的“当前节点”，候选与当前节点的关系分为 前进/回退/同父变例/近分支跳变（回溯 ≤8 半回合）/重复；同树内超远距离跳变标 `flagged` 不接受，跨树切换允许并标记。
4. **文本证据**（只加分不造匹配）：在归属段及其前一句（≤2.5s 先导）里找 SAN 记号、中文棋子+格（兼容繁简与 ASR 空格，如“馬 F6”）、易位词、裸格名；命中则 `confidence=text+time`。
5. **数据体检**（不修改数据，只标记）：树根若不是初始局面，parser 未记录“进入树根的着法”，页面标为 `树根·无着法` 而不是假的“起始”；回合号取自 FEN 的 fullmove/行棋方字段（绝对序号），避免树内相对序号从 1 重数造成 `1...Nf3` 这类错位；`flip_sanity` 用启发式（白方平均横线 − 黑方平均横线 ≥3）报告“疑似画面方向读反”的树。

### 问题标签（全部由 parser 产物算出，可复核）

| 标签 | 含义 | 页面文案 |
|---|---|---|
| `isolated_tree` | 节点数 < 3 的树，已对齐但大概率不可靠 | 未入选 / 待修正 / 未入选孤立子树·很可能需要修正 |
| `single_node_tree` | 只有一个节点的树（无法表达一步棋） | 单节点树 |
| `suspected_flip` | 启发式怀疑整盘上下读反 | 疑似方向翻转 |
| `inferred_move` | parser 桥接推断的着法，画面未逐帧确认 | parser 推断着法 |
| `root_not_at_start` | 树根不是初始局面且无进入着法 | 树根非初始局面 |
| `invalid_fen` | 树根 FEN 未通过合法性校验（本两样本均为 0） | FEN 未通过合法性校验 |

## 结果（真实数据）

### 样本 A：伦敦体系

| 指标 | 值 |
|---|---|
| 对齐局面 | 197 / 197（入选树 175 · 孤立子树 22；flagged 0，unattached 0） |
| 覆盖字幕段 | 168 / 676（纯讲解段 508） |
| 单段最多局面 | 3（parser 多步推断同帧） |
| 带文本证据 | 10（仅时间锚定 187） |
| 关系分布 | 首现 19 · 前进 141 · 回退 30 · 变例 4 · 重复 3 |
| 跨树切换 | 25；parser 推断着法 14 |
| 重复出现局面（≥2 次） | 26 个节点（入选树内 25） |
| 带问题节点 | 37 / 162（孤立 21 · 非起始树根 18 · 推断 14 · 单节点树 11） |
| 数据体检 | 非起始树根 18/19；疑似翻转树 0/19（162 节点全查）；非法树根 FEN 0 |

### 样本 B：西班牙开局

| 指标 | 值 |
|---|---|
| 对齐局面 | 101 / 101（入选树 47 · 孤立子树 54；flagged 0，unattached 0） |
| 覆盖字幕段 | 54 / 231（纯讲解段 177） |
| 单段最多局面 | 5 |
| 带文本证据 | 3（仅时间锚定 98） |
| 关系分布 | 首现 43 · 前进 34 · 回退 10 · 重复 14 |
| 跨树切换 | 66；parser 推断着法 1 |
| 重复出现局面（≥2 次） | 21 个节点（入选树内 12） |
| 带问题节点 | 70 / 74（疑似翻转 67 · 非起始树根 43 · 孤立 40 · 单节点树 30 · 推断 1） |
| 数据体检 | 非起始树根 **43/43**；疑似翻转树 **41/43**（67/74 节点命中）；非法树根 FEN 0 |

只有 4 个局面完全不带问题标签 —— 这也是“只看有问题的”默认视图在样本 B 上几乎是全部局面的原因。

## 页面能力

三栏（窄屏自动降为两栏/单栏）：棋盘（最后一步高亮、将军标红）｜棋谱树（复用 `variation-tree.js`，自动居中当前节点，蓝色=同局面多次出现，绿色内描边=已人工修正，琥珀色=待复核，虚线=变例）｜讲解字幕流（全文，带局面按钮的段可点击跳转）。顶部统计条随过滤实时变化，底部“方法与限制”随样本数据自动生成。

### 显示范围与问题过滤

- **范围**：`仅入选树`（默认，样本 A 175 / B 47 个局面）· `全部树`（含孤立子树，A 197 / B 101）· `只看有问题的`。
- **问题类型多选**：勾掉某类标签，带该标签的局面即从字幕流、棋谱树与统计里隐藏。
- **“显示有问题的局面”总开关**：一键全开/全关问题类型（关闭后样本 B 只剩 4 个无标签局面）。
- 隐藏只作用于 DOM 可见性，不重建字幕流，滚动位置与当前选中局面保持稳定。

### 人工修正覆盖层

- 点「修正此局面」（或按 `e`）进入**自由盘面编辑**：64 格点击摆子，13 个调色板按钮（12 种棋子 + 橡皮擦），`Shift`/右键擦除；行棋方、易位权、吃过路兵、半回合数、回合数、整串 FEN 均可直接改；一键「上下翻转盘面」处理疑似方向读反。
- FEN 解析/序列化是自研实现，**不依赖 chess.js 合法性**——破损局面照样能改；chess.js 只给建议性提示（王数量、兵在第 1/8 横线、易位权与底车不匹配等），**不阻止保存**。
- 保存时对下游子孙节点做一致性检查：用 chess.js 逐个验证 `move_uci` 在新父局面下是否合法、走完是否仍等于记录局面，**只报告不改写**。
- 修正存为内存里的 `tutorial-corrections-v1` 覆盖层，可下载/载入 JSON、删除单条、清空；绑定媒体 SHA256，载入外部样本的文件会被拒绝；`graph_revision` 不一致时只提示不拦截。
- 编辑器和页面都区分三态：`parser_raw`（机器原值）／`heuristic_suspect`（启发式怀疑）／`human_verified`（本页保存的人工修正）。**修正永远不写回 parser 产物**，页面同时显示 parser 原值与人工值。

`tutorial-corrections-v1` 片段：

```json
{
  "schema": "tutorial-corrections-v1",
  "kind": "human_overlay",
  "media_sha256": "a5b5bb60…19d",
  "graph_revision": "eb35eabf…444",
  "video_id": "BV1XC4y1F7Z4_p1",
  "source": "human",
  "count": 1,
  "corrections": [{
    "node_id": "1", "tree": "0", "kind": "fen_override",
    "before": "r1bqkbnr/pppp1ppp/2n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R w - - 0 1",
    "after":  "RNBQK2R/PPPP1PPP/5N2/4P3/1B2p3/2n5/pppp1ppp/r1bqkbnr w - - 0 1",
    "issues_at_edit": ["isolated_tree", "single_node_tree", "root_not_at_start"],
    "validation": { "errors": 0, "warnings": 0, "messages": [] },
    "note": null, "edited_at": "2026-11-30T…Z",
    "source": "human", "graph_revision": "…", "media_sha256": "…"
  }]
}
```

### 联动与快捷键

棋步按钮/树节点/出现时刻按钮 三向互跳；上一步/下一步与 `←`/`→` 沿时间轴走；`f` 翻转棋盘；`e` 进入/退出修正模式；每段与每个局面带原视频时间戳链接（B站 `?t=秒`）。

## 本轮浏览器回归（Chrome headless + CDP 实测）

两个样本共 73 项断言全部通过，0 条 `pageerror` / console error：

- 样本 B 默认 47 / 101、43 棵树中 8 棵入选；35 个“未入选”树标签 + 54 个“待修正”chip 只在“全部树”出现。
- 孤立子树 chip → 棋盘/树/字幕联动，徽章显示“未入选孤立子树·很可能需要修正”。
- 编辑 → 上下翻转 → 保存：徽章“已人工修正（覆盖层）”、修正面板 1 条、树节点绿色内描边、统计“人工修正 1”。
- 下载 JSON 字段（`node_id/tree/before/after/issues_at_edit/media_sha256/graph_revision/source`）与 `after` 盘面逐字一致；清空后经真实文件输入重新载入可完整恢复；篡改 `media_sha256` 被拒绝且不清空现有修正。
- **编辑器打开时删除/清空/载入修正**：编辑盘面会重新读取，删除后回到 parser 原值（此前的已知缺陷已修）。
- 关闭“显示有问题的局面”后样本 B 只剩 4 个局面，重开后恢复；样本 A 默认 175 / 197、“全部树”197 / 197 均正常。

## 诚实结论（看效果时必须知道）

- **接受结果实际由时间锚定决定**：两个样本上路径一致性都拒绝了 0 个局面（flagged=0），它此处只是安全网，不提供甄别力。对齐正确性依赖 parser 画面时间戳本身正确。
- **样本 B 的识谱产物本身可疑**：43 棵树里 41 棵疑似画面方向被读反（白方整套棋子在第 7–8 横线、黑方在第 1–2 横线，如树 5 树根 `R2KQBNR/PPP2PPP/8/3PN3/6B1/4pn2/ppp2ppp/rnbkq2r w - - 0 3`，且 fullmove 计数为 3 与局面明显不符），35 棵孤立子树也说明该视频解析质量差。这是**识谱阶段（parser）的问题，不是对齐的问题**；演示用编辑器“上下翻转盘面”可以逐个修，但整树翻转/批量审批本版按产品决定不做，处理它仍属于待办 ④/⑤（兼容性检测校准、识谱准确性评估）。
- **文本证据仅 10/197、3/101**：ASR 把着法读成谐音（样本 A：“馬錫三”=马C3、“巷/箱”=象、“長衣衛”=长易位；样本 B：“F3马C6,然后白方首先走出BB5”命中 3.Bb5），文本匹配只能佐证个别着法，**不能**作为准确率证明。
- 推断着法（parser 桥接）已包含并明确标记：样本 A 14 个、样本 B 1 个，画面未逐帧确认。
- 纯讲解段占比高（A 508/676、B 177/231），属概念型教学视频的正常形态。
- `board_verified=false`：二维棋盘属性未经严格核验。
- 翻转标记是**启发式嫌疑**，不是判定：规则只看双方棋子平均横线差，页面文案也这样写。
- 人工修正只是覆盖层，**没有任何自动化测试把它与 parser 重跑结果对齐**；编辑器自身也不依赖 chess.js 合法性，因此“保存成功”不等于“局面正确”。

## 文件

| 文件 | 说明 |
|---|---|
| `fetch_materials.py` | 驱动真实工具函数 `src.video_tool.acquire_video` + `src.parser_tool.parse_video` 产出素材（缓存/断点续跑感知） |
| `align.py` | 确定性对齐 + 数据体检，含自校验断言，输出 alignment JSON（含全部树与问题标签） |
| `build.py` | 生成页面数据 `tutorial-data*.js`（节点/occurrence 共用同一套 `selected` + `issues` 标签） |
| `index.html` / `page.js` / `page.css` | 展示页（复用 `../shared/board.js`、`chess.min.js`、本页拷贝的 `variation-tree.js`）；`?data=` 切样本；范围/问题过滤、修正覆盖层面板 |
| `editor.js` | 自研 FEN 解析/序列化 + 64 格编辑器 + 建议性校验 + 下游一致性检查 + `CorrectionStore`（JSON 下载/载入/指纹校验） |
| `alignment.json` / `tutorial-data.js` | 样本 A 生成物，勿手改 |
| `alignment-ruy-lopez.json` / `tutorial-data-ruy-lopez.js` | 样本 B 生成物，勿手改 |

## 正式化待办（下一阶段）

- 移入 `src/` 并补单元测试（树筛选/归属窗口/关系判定/文本证据/schema；修正文件的往返与指纹拒绝）。
- 30+ 人工标注片段评估：候选召回、接受准确率、拒绝率。
- 若规则版准确率不足，对 `flagged`/歧义段加 LLM 第二层选择题（候选集+硬校验）。
- 章节语义切分（本版按用户决定不划分章节）。
- 修正覆盖层如何进入正式数据流：作为 parser 重跑的输入补丁（而不是页面内存态），并让下游明确区分 `parser_raw` / `human_verified`。
- 修正覆盖层目前只存内存，刷新即丢；正式化前需要明确的持久化位置（本版刻意只做 JSON 下载/载入）。

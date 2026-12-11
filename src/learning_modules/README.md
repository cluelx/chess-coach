# 外部交付运行时副本

2026-12-11 从 `experiments/phase5_parallel/` 提升已审查的确定性模块：

- `opening_matcher.py`：opening_matcher/opening_matcher.py，调整默认采集包路径。
- `query_expand.py`、`terms.json`：chess_terms/ 同名文件，122 条术语原始数据。
- `tutorial_index.py`：tutorial_index/tutorial_index.py，调整项目根和独立索引库默认路径。

外部源代码和报告保留。应用仅通过 `src/learning_adapters.py` 显式适配，不自动执行实验目录。终点局面识别安全限制、大类回退、中文检索、别名概念交集、来源元数据、删除联动和真实生成页面复用均在主线适配层实现。数据审计和性能基线是验收输入，不是运行时插件。

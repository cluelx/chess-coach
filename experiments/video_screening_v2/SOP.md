# 独立视频筛选 SOP

目的：先找到一批相关视频，再用少量联网抽帧和原有识谱流程挑出值得完整处理的候选。正式 Agent 暂不改动。

## 1. Agent 搜索一次，冻结候选池

把主题、学习水平、语言和学习目的写清楚，用少数查询收集视频。Agent 完成标题/简介的相关性筛选，保存查询、URL、分集、来源及跳过理由到 pool JSON，按语义优先级排列。标题/简介不足以证明视频讲解语言或教程质量，未知项保留。

搜索仍由 Agent 的搜索工具执行，Python 不重复实现搜索。确定性执行器只读冻结的 pool，不再自行召回。实际例子见 `london_pool.json`。

## 2. 少量并行抽帧

先给每个候选取 20%、70% 两帧，并发 3 个。沿用原棋盘定位和 Fenshot。两帧都通过，只表示可以优先试识谱。

没有优先候选时，只给前几个追加到 4、8、12 帧。追加时复用原帧；后续足够好的证据可以挽救前面的误采样。追加后的晋级沿用原 V1 的判断条件，仍是未校准的实验规则。网络失败不是负面画面证据。

## 3. 对优先候选试识谱

从优先候选里按主题顺序选一个，取 20%、65% 附近两个连续 25 秒窗口，调用原 SOP。窗口太静态或失败，则额外取 40% 附近一个窗口，最多 3 个。

记录：直接支持走法数、内部变化机会、孤立树、历史回接、获取/识谱耗时、原视频时间和回放页。保留推断来源；没有走子变化意味着证据不足，不是视频不合格。

## 4. 不行换下一个，不重新搜索

当前候选不够可靠，就从同一池中排除已试者，复用其余候选的帧，再筛选/补帧。每轮最多试 3 个候选。

实验提前停止条件：至少两个动态窗口、每个窗口中变化都获得直接走法支持、累计至少 3 步（`--early-stop-moves` 可调）。这是测试设置，不是已验证的质量门槛。

没达到提前停止条件时，在预算内比较已测候选：先看至少两个动态窗口，再比较最弱窗口的支持比例、走法证据量，最后用主题顺序打破并列。该比例混有正常回退、独立例局和识别问题，只能决定“优先完整处理谁”，不能作为真实错误率。证据不足时允许没有推荐。

## 5. 可选完整识谱验证

对推荐视频重新核验访问、获取完整视频轨、核对时长，用原 SOP 新建完整运行。不做 ASR，不生成正式教程页。这样单独检查“局部较好”能否预测“全片可用”。完整运行结束仍保留 pending 和人工复核提示。

## 执行命令

在 `D:\py\chess-projects\chess-coach` 执行：

```powershell
sdk-demo/.venv/Scripts/python.exe -B -X utf8 -m experiments.video_screening_v2.sop --pool experiments/video_screening_v2/london_pool.json --output experiments/video_screening_v2/outputs/my-topic

sdk-demo/.venv/Scripts/python.exe -B -X utf8 -m experiments.video_screening_v2.verify_full --sop-report experiments/video_screening_v2/outputs/my-topic/report.json --output experiments/video_screening_v2/outputs/my-topic-full
```

每次使用新的输出目录。报告定期保存，片段临时文件自动释放；所有实验产物均在实验目录。原视频不会因为实验清理而被删除。

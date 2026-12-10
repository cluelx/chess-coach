# 视频筛选 V2：独立实验

这不是正式 Agent 的一部分。`src/`、SDK 工具注册、提示词和视频转棋谱算法均未修改。

完整的“搜索冻结候选池 → 筛选 → 自动换片段/换候选 → 推荐 → 可选全片验证”已补充，见 [SOP.md](SOP.md)。本 README 下方保留第一轮独立对照工具的说明。

## 这一版只做什么

1. 从 JSON 读入一批固定候选；运行中没有搜索、没有新增召回。
2. 并行给每个候选取 2 帧（20%、70% 时间点）。
3. 有清楚的候选就停；没有则只给当前前 3 个补到 4、8、12 帧。
4. 已取过的帧不重复获取；未继续测试的候选保留“证据不足”。
5. 对优先候选的两个 25 秒连续片段调用**原有正式 SOP**，输出诊断和回放页。

2/4/8/12、并发 3、前 3 个是可调整的实验设置。单帧置信度沿用 V1 的 .75/.85，未重新校准。全图定位仍复用原模块；`--reuse-roi` 仅用于单独消融实验，默认关闭。

少帧通过只叫 `shortlisted`。短片段目前只测量，不做自动质量通过判定，也不自动触发完整下载、ASR 或完整识谱。没有足够走子事件的片段输出空比率，不能当成失败。排名采用视觉通过情况、好帧率、占用格置信度、输入顺序，**是临时试验顺序，不是经过验证的教学质量排序**。候选 JSON 应预先完成语义相关性筛选；本测试池混合主题只是为了测试技术兼容性。

## 测试用例

`cases.json` 包含 5 个已有本地视频、6 个远程候选（其中 2 个是本次新搜索所得）。`prepare_cases` 另外生成一个明确无棋盘的负对照。

覆盖正常工程样例、历史回接/变例、单帧看似正常但完整棋谱碎裂、疑似方向问题和新来源。已有历史结果保留在 case role 中，**不当作人工质量真值**。真实实物/3D 棋盘、严重遮挡和人工逐段标注尚未覆盖，不能报告总体误接收率/误拒绝率。

## 运行

在 `D:\py\chess-projects\chess-coach` 执行，使用现有环境，不安装依赖：

```powershell
sdk-demo/.venv/Scripts/python.exe -B -X utf8 -m unittest experiments.video_screening_v2.test_screening experiments.video_screening_v2.test_backend experiments.video_screening_v2.test_trial -v

sdk-demo/.venv/Scripts/python.exe -B -X utf8 -m experiments.video_screening_v2.prepare_cases --output experiments/video_screening_v2/outputs/my-fixtures

sdk-demo/.venv/Scripts/python.exe -B -X utf8 -m experiments.video_screening_v2 --cases experiments/video_screening_v2/outputs/my-fixtures/cases.json --suite local --mode compare --output experiments/video_screening_v2/outputs/my-local

sdk-demo/.venv/Scripts/python.exe -B -X utf8 -m experiments.video_screening_v2 --suite remote --mode compare --output experiments/video_screening_v2/outputs/my-remote

sdk-demo/.venv/Scripts/python.exe -B -X utf8 -m experiments.video_screening_v2 --suite local --ids sicilian_fragmented --mode progressive --trial-count 1 --output experiments/video_screening_v2/outputs/my-trial
```

输出目录必须不存在，避免覆盖历史实验。`--reverse` 交换对照顺序；`--ids` 固定子集；`--trial-seconds`、`--trial-fractions` 调整片段。远程实验需要联网。

## 如何看结果

- `pool.json`：本轮冻结候选。
- `fixed12/report.json`：复刻 V1 的 12 帧时间分布、判断条件；每个候选有 `v1_decision`，根字段 `v1_accepted` 汇总接受项。
- `progressive/report.json`：逐轮候选、累计取帧、排名、证据路径、分项耗时和片段诊断。
- `progressive/trials/*/parser/result/review.html`：原 SOP 回放；截图保留。
- `comparison.json`：取帧数变化和对照有效性。单候选报错仍保留其他结果。

对照两侧使用同一个实验执行后端，均共享单线程配置的 ONNX session。故它隔离了**抽帧策略**的区别，并非正式 V1 多子进程路径的完整性能复现。帧数减少不等于按同比例提速。

每次运行不复用跨运行的应用帧缓存，但 OS/CDN 缓存不受控制；首轮本地和远程实验曾同时运行，只作探索。报告中逐阶段耗时是跨线程的工作总量，不能相加当整池墙钟时间。`remote_ffmpeg_combined` 包含网络、视频解码、PNG 编码及子进程开销；下载字节暂未计量。

短片段使用准确 seek、FFV1 无损编码、不缩放、不拼接窗口。保留 `original_start_s`，原视频时间等于片段时间加该值。片段首观察不计内部变化，但片段外历史不可见、回退、独立例局仍会影响诊断；`supported_move_ratio` 不是走法准确率或纯粹的前进连接率。推断连接与直接观察证据在原 SOP 产物中保留。

临时无损片段可能很大，成功或失败后均删除，只保留报告、观察图及原视频窗口信息。再次恢复 parser 前需重新生成同一片段。磁盘不足 512 MiB 时不启动片段实验。输出只在本目录的 `outputs/`，该目录已由本模块自己的 `.gitignore` 忽略。

## 何时考虑接入正式 Agent

先确认候选池/补帧流程可用，再补充真实负例与人工标注，明确短片段怎样判为“可继续、需补片段、不适合”。尤其需要解决：

- 首选片段几乎没走子时应换动态窗口，不能凭两张截图继续全片。
- 高置信度截图仍可能对应碎裂棋谱，不能用置信度小数差决定最终选择。
- 固定两个窗口可能遗漏问题，要检查试识谱对全片风险的预测能力。

这些结果确认前，保持实验模块独立，不注册正式工具。

# 13 实验与评估

[研究索引](../_catalog/research_index.md) · [缺口清单](../_catalog/gaps.md) · [规划 v0.1](../_catalog/README_plan_v0.1.md) · [逐文件索引](../_catalog/index.jsonl)

**哪些数据可以支持数值正确性、实机可执行性或模型能力结论？**

实验材料与评分程序已实现，模型对照待开展。[求解器性能对照](../../experiments/README.md#求解器性能对照) 包含同一动作的计时、腕位验收和肘部差异。

## 已有证据与适用范围

[成果与图表索引](../notes/results/交接.md) 记录 56 条研究结果和 110 条图表来源。EXP-001、002 本轮复算通过，003–008 各有含 PASS 的历史日志。EXP-009 合成每组 144 题、实测每组 2,000 题。实测题按 100 个家族分为训练 1,200、开发 400、测试 400。本次核对三组 ID、划分和答案键相符，跨集合家族数 0。summary.json 标记 llm_invoked=false。

## 术语、公式与假设

建议按同一任务配对，准确率=正确题数/指定题数，缺答按既定评分规则处理。按题类报告差值、效应量和不确定性，按姿态族而非重复提示估计独立性。长度误差用同一 U 或 m，旋转明确 rad 或 °，延迟记录时间单位。

## 语义映射建议

“理解更准确”需要预先区分原始几何推理、显式标签使用、工具选择和最终状态达标。旧 C 组基础题含标签，组合题应单列。

## 尚待核实

缺真实模型回答、评分回执、跨角色测试、预算一致的 A–D 组及人工评价。frame_agreement 现有 194 对 6 的类别不均衡需要报告多数类基线。

## 下一次验证建议

保留旧 A/B/C 题库，另立版本记录新组定义、随机种子、模型与提示、同等预算和失败样本。按家族分层复测，公布分题型结果与置信区间。

## 原文、实现与证据入口

<details>
<summary>常驻工作室与联合采集 · 11 项</summary>

- [KKAI · 开发协作指南](../../agentreadme.md)　SRC-60651965FE8B
- [场景层级、双机位和聚光灯复算](../../experiments/timeline_readback/check_scene.py)　SRC-79C4DF9E882B
- [ME 同名材质实例对照复算](../../experiments/timeline_readback/check_material.py)　SRC-C13FD2EF8B78
- [四阶段身高与右臂 FK复算](../../experiments/timeline_readback/check_body.py)　SRC-B3CE98560AAB
- [跨身高重绑和既有肘轨冲突复算](../../experiments/timeline_readback/check_rebind.py)　SRC-0700D552538D
- [四阶段身高与右臂 FK复算结果](../../experiments/timeline_readback/联合采集/body/summary.json)　SRC-40F08923B724
- [ME 同名材质实例对照复算结果](../../experiments/timeline_readback/联合采集/material/summary.json)　SRC-191A5B32A03F
- [跨身高重绑和既有肘轨冲突 · 诊断复算结果](../../experiments/timeline_readback/联合采集/rebind/summary.json)　SRC-95F0D3A53C92
- [场景层级、双机位和聚光灯复算结果](../../experiments/timeline_readback/联合采集/scene/summary.json)　SRC-EDD95149577B
- [四阶段身高与右臂 FK · 连续回归复算结果](../../experiments/timeline_readback/联合采集/连续任务回归/body/summary.json)　SRC-17A4BB5B13E6
- [跨身高重绑和既有肘轨冲突 · 连续回归复算结果](../../experiments/timeline_readback/联合采集/连续任务回归/rebind/summary.json)　SRC-7CDAB671875A

</details>

<details>
<summary>三维与双人物场景卡 · 2 项</summary>

- [三维双轨、曲线和场景卡复算](../../experiments/timeline_readback/check_reload.py)　SRC-0076C54A00F8
- [双人物 XML、场景卡及草稿往返结果](../../experiments/timeline_readback/roundtrip.json)　SRC-B1873D1EDB83

</details>

<details>
<summary>工作室实机对照 · 2 项</summary>

- [原生轨道、投影和 IK 独立复核](../../experiments/timeline_readback/check_live.py)　SRC-EEE1DD4CDBE4
- [四轮实机播放、相机和人体对照汇总](../../experiments/timeline_readback/summary.json)　SRC-99C9B0427545

</details>

|原位文件|主题|定位|
|---|---|---|
|[README.md](../../experiments/README.md)|研究范围、资料登记、引用或提取流程|人体和空间表征 · 时间轴和后续复算|
|[dev002_003_data.md](../../docs/dev002_003_data.md)|快照、查询及合成语义数据|本机运行|
|[dev006_master.md](../../docs/dev006_master.md)|综合帧读取、离线候选与题库准备|输入 · 文件|
|[master_benchmark.py](../../src/python/kkai/master_benchmark.py)|实测姿态族划分与基准|L12 split_samples · L17 find|
|[summary.json](../../data/processed/exp009_real/summary.json)|EXP-009 · 三组表征与评分|fields: questions_per_arm, pose_splits, question_splits, independent_local_family_components, category_answer_counts, scope, llm_invoke|
|[answer_key.jsonl](../../data/synthetic/exp009/answer_key.jsonl)|EXP-009 · 三组表征与评分|144 records · fields: id, pose_id, category, answer|
|[run_exp009_real.py](../../scripts/run_exp009_real.py)|EXP-009 · 三组表征与评分|static_code|
|[motion_v021_regression.txt](../../docs/evidence/motion_v021_regression.txt)|Motion V0.2.1 离线回归日志|71 lines|

## 跨领域关联

- [00 空间数学](../00_spatial_math/README.md)　数学不变量
- [02 参数化K帧与时间](../02_keyframes_temporal/README.md)　播放误差
- [09 约束与优化](../09_constraints_optimization/README.md)　失效样本
- [10 LLM与智能体](../10_llm_agents/README.md)　模型评测
- [12 叙事与艺术](../12_narrative_art/README.md)　艺术评价

## 本类归档

主类 282 项，交叉收录 1102 项。按逐文件索引中的 13_evaluation 查询两类记录。

<details>
<summary>求解器性能对照 · 3 项</summary>

- [experiments/solver_benchmark/compare.py](../../experiments/solver_benchmark/compare.py)　SRC-C78243CA95B3
- [experiments/solver_benchmark/fk.cpp](../../experiments/solver_benchmark/fk.cpp)　SRC-150464B3CCE1
- [experiments/solver_benchmark/result.json](../../experiments/solver_benchmark/result.json)　SRC-916D89849632

</details>

<details>
<summary>本轮补录与复核 · 4 项</summary>

- [docs/并行任务与对话提示词.md](../../docs/并行任务与对话提示词.md)　SRC-7F705026ED03
- [research/notes/results/成果表.csv](../../research/notes/results/成果表.csv)　SRC-2AFAB8F3020B
- [research/notes/results/图表来源.csv](../../research/notes/results/图表来源.csv)　SRC-9705D190A292
- [research/notes/results/交接.md](../../research/notes/results/交接.md)　SRC-0F174CD2AC14

</details>

<details>
<summary>Motion V0.2.1 离线回归日志 · 1 项</summary>

- [docs/evidence/motion_v021_regression.txt](../../docs/evidence/motion_v021_regression.txt)　SRC-B78520FB24AE

</details>

<details>
<summary>合成题库与评分 · 1 项</summary>

- [src/python/kkai/benchmark.py](../../src/python/kkai/benchmark.py)　SRC-C7B41BB50E71

</details>

<details>
<summary>实测姿态族划分与基准 · 1 项</summary>

- [src/python/kkai/master_benchmark.py](../../src/python/kkai/master_benchmark.py)　SRC-2E55EF9584F8

</details>

<details>
<summary>运动离线回归及失败证据 · 1 项</summary>

- [GameDate/motion_bridge_master/evidence/offline-regression.txt](../../GameDate/motion_bridge_master/evidence/offline-regression.txt)　SRC-FDC03F41DFDA

</details>

<details>
<summary>双入口验证或回归证据 · 3 项</summary>

- [OnionProtocol-Keyframe-beta-/双接口研究/regression.log](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/regression.log)　SRC-8B1DAC2667F7
- [OnionProtocol-Keyframe-beta-/双接口研究/verified.json](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/verified.json)　SRC-F7BE22D11D9A
- [OnionProtocol-Keyframe-beta-/双接口研究/verify.py](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/verify.py)　SRC-F328EF41B55E

</details>

<details>
<summary>历史任务书与验收条件 · 4 项</summary>

- [GameDate/README_MASTER_FOLLOWUP.md](../../GameDate/README_MASTER_FOLLOWUP.md)　SRC-BB7969DFFD13
- [GameDate/step2/README_CALIBRATION.md](../../GameDate/step2/README_CALIBRATION.md)　SRC-DD5AF3016103
- [GameDate/step3/calibration_next/README_CALIBRATION_NEXT.md](../../GameDate/step3/calibration_next/README_CALIBRATION_NEXT.md)　SRC-0320AFA84AB5
- [GameDate/step4/README_GAME_DATA_MASTER.md](../../GameDate/step4/README_GAME_DATA_MASTER.md)　SRC-BEA826F6368E

</details>

<details>
<summary>姿态、编辑对与数据划分 · 4 项</summary>

- [GameDate/step4/master_capture/dataset/pose_pairs.jsonl](../../GameDate/step4/master_capture/dataset/pose_pairs.jsonl)　SRC-992848E76BDA
- [GameDate/step4/master_capture/dataset/samples.jsonl](../../GameDate/step4/master_capture/dataset/samples.jsonl)　SRC-73691FC01B7E
- [GameDate/step4/master_capture/dataset/split_groups.json](../../GameDate/step4/master_capture/dataset/split_groups.json)　SRC-BDA51E7B5F98
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/dataset_runtime.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/dataset_runtime.json)　SRC-B17F8850B97D

</details>

<details>
<summary>运动数据集空表，零条记录 · 6 项</summary>

- [GameDate/motion_bridge_master/capture/dataset/pose_pairs.jsonl](../../GameDate/motion_bridge_master/capture/dataset/pose_pairs.jsonl)　SRC-BB699A5F1E97
- [GameDate/motion_bridge_master/capture/dataset/samples.jsonl](../../GameDate/motion_bridge_master/capture/dataset/samples.jsonl)　SRC-CE7D7877228D
- [GameDate/motion_bridge_master/evidence/attempt-01/capture/dataset/pose_pairs.jsonl](../../GameDate/motion_bridge_master/evidence/attempt-01/capture/dataset/pose_pairs.jsonl)　SRC-DD380196C7E7
- [GameDate/motion_bridge_master/evidence/attempt-01/capture/dataset/samples.jsonl](../../GameDate/motion_bridge_master/evidence/attempt-01/capture/dataset/samples.jsonl)　SRC-12183EA37073
- [GameDate/motion_bridge_master/evidence/attempt-02/capture/dataset/pose_pairs.jsonl](../../GameDate/motion_bridge_master/evidence/attempt-02/capture/dataset/pose_pairs.jsonl)　SRC-689C8816161D
- [GameDate/motion_bridge_master/evidence/attempt-02/capture/dataset/samples.jsonl](../../GameDate/motion_bridge_master/evidence/attempt-02/capture/dataset/samples.jsonl)　SRC-851981658B09

</details>

<details>
<summary>回归测试定义及输入依赖 · 8 项</summary>

- [tests/test_dev001.py](../../tests/test_dev001.py)　SRC-10E515B730A3
- [tests/test_dev002_003.py](../../tests/test_dev002_003.py)　SRC-AC2FAC79CDB8
- [tests/test_dev005_calibration.py](../../tests/test_dev005_calibration.py)　SRC-1364FF403E2C
- [tests/test_dev005_raw.py](../../tests/test_dev005_raw.py)　SRC-11178E900A60
- [tests/test_dev005c_control.py](../../tests/test_dev005c_control.py)　SRC-7B6C161EC17B
- [tests/test_dev006_master.py](../../tests/test_dev006_master.py)　SRC-610B9F89DA41
- [tests/test_motion_v02.py](../../tests/test_motion_v02.py)　SRC-37B4954B9F9E
- [tests/test_motion_v021.py](../../tests/test_motion_v021.py)　SRC-506E9176E0E0

</details>

<details>
<summary>研究范围、资料登记、引用或提取流程 · 10 项</summary>

- [README.md](../../README.md)　SRC-B33563055168
- [docs/README.md](../../docs/README.md)　SRC-0B5CA119D2BE
- [docs/research_proposal.md](../../docs/research_proposal.md)　SRC-05E36B21C79B
- [experiments/README.md](../../experiments/README.md)　SRC-CFF4EE748140
- [research/README.md](../README.md)　SRC-7457DC94D457
- [research/corpus/README.md](../corpus/README.md)　SRC-3719FAAA05A8
- [research/knowledge/README.md](../knowledge/README.md)　SRC-2A6B104E9673
- [research/references/README.md](../references/README.md)　SRC-CA68FB751527
- [scripts/README.md](../../scripts/README.md)　SRC-25B96AA16F8B
- [scripts/extract_corpus.py](../../scripts/extract_corpus.py)　SRC-4DEF84FB8106

</details>

<details>
<summary>EXP-009 · 三组表征与评分 · 12 项</summary>

- [data/processed/exp009_real/answer_key.jsonl](../../data/processed/exp009_real/answer_key.jsonl)　SRC-A602FB354A6F
- [data/processed/exp009_real/prompts_A.jsonl](../../data/processed/exp009_real/prompts_A.jsonl)　SRC-F193B0217E84
- [data/processed/exp009_real/prompts_B.jsonl](../../data/processed/exp009_real/prompts_B.jsonl)　SRC-E8806770F649
- [data/processed/exp009_real/prompts_C.jsonl](../../data/processed/exp009_real/prompts_C.jsonl)　SRC-44FBD9375791
- [data/processed/exp009_real/split_assignment.json](../../data/processed/exp009_real/split_assignment.json)　SRC-0F93298C800D
- [data/processed/exp009_real/summary.json](../../data/processed/exp009_real/summary.json)　SRC-EF9224749C68
- [data/synthetic/exp009/answer_key.jsonl](../../data/synthetic/exp009/answer_key.jsonl)　SRC-A4BE8B93244A
- [data/synthetic/exp009/prompts_A.jsonl](../../data/synthetic/exp009/prompts_A.jsonl)　SRC-2CB159694CE2
- [data/synthetic/exp009/prompts_B.jsonl](../../data/synthetic/exp009/prompts_B.jsonl)　SRC-5D65A3A46A0D
- [data/synthetic/exp009/prompts_C.jsonl](../../data/synthetic/exp009/prompts_C.jsonl)　SRC-9019F8E26463
- [scripts/prepare_exp009.py](../../scripts/prepare_exp009.py)　SRC-5EF354222297
- [scripts/run_exp009_real.py](../../scripts/run_exp009_real.py)　SRC-B17EEA3EF763

</details>

<details>
<summary>综合帧读取、离线候选与题库准备 · 14 项</summary>

- [data/processed/game_master/compact_poses.json](../../data/processed/game_master/compact_poses.json)　SRC-ACCBEE91F46E
- [data/processed/game_master/observed_poses.html](../../data/processed/game_master/observed_poses.html)　SRC-587891353640
- [data/processed/game_master/observed_poses_3d.png](../../data/processed/game_master/observed_poses_3d.png)　SRC-5989507C74F5
- [data/processed/game_master/offline_candidate.json](../../data/processed/game_master/offline_candidate.json)　SRC-BE43E58E0722
- [data/processed/game_master/report.json](../../data/processed/game_master/report.json)　SRC-A1FABC3804F0
- [data/processed/game_master_reference/benchmark_summary.json](../../data/processed/game_master_reference/benchmark_summary.json)　SRC-427AFD1E7C11
- [data/processed/game_master_reference/observed_poses.html](../../data/processed/game_master_reference/observed_poses.html)　SRC-CAFFDEAB8D81
- [data/processed/game_master_reference/observed_poses_3d.png](../../data/processed/game_master_reference/observed_poses_3d.png)　SRC-77DE6ECC8FA7
- [data/processed/game_master_reference/offline_candidate.json](../../data/processed/game_master_reference/offline_candidate.json)　SRC-A460C0E2966F
- [data/processed/game_master_reference/reference_tests.txt](../../data/processed/game_master_reference/reference_tests.txt)　SRC-F0968FDEE124
- [data/processed/game_master_reference/report.json](../../data/processed/game_master_reference/report.json)　SRC-D075437613B4
- [docs/dev006_master.md](../../docs/dev006_master.md)　SRC-352F348FCEB8
- [scripts/inspect_game_master.py](../../scripts/inspect_game_master.py)　SRC-6D0407CE306E
- [scripts/register_dev006_master.ps1](../../scripts/register_dev006_master.ps1)　SRC-0C5C4B1BBFFC

</details>

<details>
<summary>采集清单、检查点、验收或恢复记录 · 195 项</summary>

- [GameDate/step1/manifest.json](../../GameDate/step1/manifest.json)　SRC-80CB498D3711
- [GameDate/step2/calibration/manifest.json](../../GameDate/step2/calibration/manifest.json)　SRC-DC234F765BA1
- [GameDate/step3/calibration_next/evidence/cleanup.json](../../GameDate/step3/calibration_next/evidence/cleanup.json)　SRC-14010D0DB2B4
- [GameDate/step3/calibration_next/manifest.json](../../GameDate/step3/calibration_next/manifest.json)　SRC-C0323A43C6CB
- [GameDate/step4/master_capture/manifest.json](../../GameDate/step4/master_capture/manifest.json)　SRC-2D13D0C4BF85
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P0.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P0.json)　SRC-56C91BB02A28
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P0_fk.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P0_fk.json)　SRC-49785D946EBA
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P0_progress.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P0_progress.json)　SRC-B451D7E5EBF7
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P1.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P1.json)　SRC-F28D59DC1700
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P2.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P2.json)　SRC-D99D8CF6FE15
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P2_120.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P2_120.json)　SRC-CC42E5BEB65A
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P2_150.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P2_150.json)　SRC-73159F6FEF38
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P2_180.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P2_180.json)　SRC-70FE3E296260
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P2_200.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P2_200.json)　SRC-BDC4478EF817
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P2_30.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P2_30.json)　SRC-678C9F207482
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P2_60.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P2_60.json)　SRC-38FB44C47E83
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P2_90.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P2_90.json)　SRC-4F7FBBCDE4B4
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P3.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_P3.json)　SRC-6A44C70B6E11
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_final.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_final.json)　SRC-6068AF6FE2A2
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_initial.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/checkpoint_initial.json)　SRC-506C5231D6EC
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/cleanup.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/cleanup.json)　SRC-A22EDFD0B48F
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/finished](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/finished)　SRC-34DDBC8BA7BA
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/manifest.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/manifest.json)　SRC-213B204066A8
- [GameDate/step4/master_capture/task_status.json](../../GameDate/step4/master_capture/task_status.json)　SRC-36933745E88D
- [GameDate/step4/master_capture/validation/cleanup.json](../../GameDate/step4/master_capture/validation/cleanup.json)　SRC-1ED44103A9C8
- [GameDate/step4/master_capture/validation/closed_loop_metrics.json](../../GameDate/step4/master_capture/validation/closed_loop_metrics.json)　SRC-9D86BEFA894F
- [GameDate/step4/master_capture/validation/offline_candidate_gate.json](../../GameDate/step4/master_capture/validation/offline_candidate_gate.json)　SRC-C3104A04731E
- [GameDate/step4/master_capture/validation/supplement_validation.json](../../GameDate/step4/master_capture/validation/supplement_validation.json)　SRC-F4226FAB4C3C
- [GameDate/step4/master_capture/validation/validation.json](../../GameDate/step4/master_capture/validation/validation.json)　SRC-18BC4156B309
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/baseline/manifest.json`（本地）　SRC-3074B5665965
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/baseline_repeat/manifest.json`（本地）　SRC-C096361F4230
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/final_restored/manifest.json`（本地）　SRC-60521C9836EE
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_disabled_restored/manifest.json`（本地）　SRC-A780CB48030F
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_off_right_elbow_z_pos/manifest.json`（本地）　SRC-53E9A2461661
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_off_right_elbow_z_pos_restored.json`（本地）　SRC-CDAE817732F5
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_arm_enabled/manifest.json`（本地）　SRC-A194753E2078
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_x_neg/manifest.json`（本地）　SRC-47FAA20861CC
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_x_neg_restored.json`（本地）　SRC-AFBA0C417BEC
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_x_pos/manifest.json`（本地）　SRC-4202476F7F4E
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_x_pos_restored.json`（本地）　SRC-38619336A32C
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_xy/manifest.json`（本地）　SRC-0F7041DA97AB
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_xy_restored.json`（本地）　SRC-1002051F8FB6
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_y_neg/manifest.json`（本地）　SRC-F7D00F824F4D
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_y_neg_restored.json`（本地）　SRC-5CFF1443B66F
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_y_pos/manifest.json`（本地）　SRC-2453E8707E39
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_y_pos_restored.json`（本地）　SRC-86E63A1171EB
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_z_neg/manifest.json`（本地）　SRC-7861F2458801
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_z_neg_restored.json`（本地）　SRC-DD6D0AE68F3A
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_z_pos/manifest.json`（本地）　SRC-8E332D682499
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_z_pos_restored.json`（本地）　SRC-CA65FD5B19FB
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_x_neg/manifest.json`（本地）　SRC-666662350A31
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_x_neg_restored.json`（本地）　SRC-7D3D3AE96001
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_x_pos/manifest.json`（本地）　SRC-37CAA728FA76
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_x_pos_restored.json`（本地）　SRC-5BEF7F1420B8
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_y_neg/manifest.json`（本地）　SRC-2E5BEE828B2A
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_y_neg_restored.json`（本地）　SRC-0D7A7F8C23B9
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_y_pos/manifest.json`（本地）　SRC-ADFB6391F50F
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_y_pos_restored.json`（本地）　SRC-1B728E4FB4E2
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_z_neg/manifest.json`（本地）　SRC-50D39B68E200
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_z_neg_restored.json`（本地）　SRC-3DE8051A94A4
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_z_pos/manifest.json`（本地）　SRC-2DC32D0CDD65
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_z_pos_restored.json`（本地）　SRC-6D9CAFABC76A
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_x_neg/manifest.json`（本地）　SRC-2168F7688F11
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_x_neg_restored.json`（本地）　SRC-FE46D3445B05
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_x_pos/manifest.json`（本地）　SRC-0418DF329466
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_x_pos_restored.json`（本地）　SRC-A7577894CE2E
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_y_neg/manifest.json`（本地）　SRC-7D6C2B38553D
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_y_neg_restored.json`（本地）　SRC-A506C685B075
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_y_pos/manifest.json`（本地）　SRC-D0F2C265B4A0
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_y_pos_restored.json`（本地）　SRC-AF3376FBB17D
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_z_neg/manifest.json`（本地）　SRC-8A1B6B70A9C0
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_z_neg_restored.json`（本地）　SRC-8AE803461EBE
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_z_pos/manifest.json`（本地）　SRC-89D4756D10D7
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_z_pos_restored.json`（本地）　SRC-4D260E292270
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ik_right_arm_enabled/manifest.json`（本地）　SRC-E04658176D9A
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ik_right_wrist_x/manifest.json`（本地）　SRC-B38E2D95B753
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ik_right_wrist_x_restored.json`（本地）　SRC-93ADCC2E0D13
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ik_right_wrist_y/manifest.json`（本地）　SRC-418ED2B5B452
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ik_right_wrist_y_restored.json`（本地）　SRC-0AEFB38AD890
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ik_right_wrist_z/manifest.json`（本地）　SRC-9ADC3E78CF78
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ik_right_wrist_z_restored.json`（本地）　SRC-3ADEB6ADAD10
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ready`（本地）　SRC-C7C164AF1A23
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_rotate_x/manifest.json`（本地）　SRC-9CBB41A248A4
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_rotate_x_restored.json`（本地）　SRC-4F6BFEE1004A
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_rotate_y/manifest.json`（本地）　SRC-EB728AE2F4FE
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_rotate_y_restored.json`（本地）　SRC-73BDAB1393FE
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_rotate_z/manifest.json`（本地）　SRC-56FF5DB315DE
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_rotate_z_restored.json`（本地）　SRC-BB03644F161F
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_translate_x/manifest.json`（本地）　SRC-3A007F6DFF48
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_translate_x_restored.json`（本地）　SRC-B230C7AF4789
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_translate_y/manifest.json`（本地）　SRC-A895A356D8E8
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_translate_y_restored.json`（本地）　SRC-1ADE4EE75AD4
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_translate_z/manifest.json`（本地）　SRC-7B5E832E117D
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_translate_z_restored.json`（本地）　SRC-36CB30C9D133
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/baseline/manifest.json`（本地）　SRC-51A33E8ADB8D
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/baseline_repeat/manifest.json`（本地）　SRC-B6EDC559239E
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/final_restored/manifest.json`（本地）　SRC-76039669363F
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_disabled_restored/manifest.json`（本地）　SRC-C4BA13AA3B6F
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_off_right_elbow_z_pos/manifest.json`（本地）　SRC-D7CBF50DCC3C
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_off_right_elbow_z_pos_restored.json`（本地）　SRC-058B0D05C7A1
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_arm_enabled/manifest.json`（本地）　SRC-0326482DA367
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_x_neg/manifest.json`（本地）　SRC-2742C2546A4A
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_x_neg_restored.json`（本地）　SRC-344EBE985F03
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_x_pos/manifest.json`（本地）　SRC-F9932AAC0A94
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_x_pos_restored.json`（本地）　SRC-31833134790D
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_xy/manifest.json`（本地）　SRC-608299612B32
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_xy_restored.json`（本地）　SRC-7F2C5864D6AD
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_y_neg/manifest.json`（本地）　SRC-8C0D5B05D8F0
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_y_neg_restored.json`（本地）　SRC-A58AC5551D06
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_y_pos/manifest.json`（本地）　SRC-D55F0AD97E95
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_y_pos_restored.json`（本地）　SRC-FA661E067B29
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_z_neg/manifest.json`（本地）　SRC-AA0C3837D5D9
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_z_neg_restored.json`（本地）　SRC-BC477F6C046E
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_z_pos/manifest.json`（本地）　SRC-803CA1CFA0BE
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_z_pos_restored.json`（本地）　SRC-1DAC9206032E
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_x_neg/manifest.json`（本地）　SRC-FC37E5F23383
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_x_neg_restored.json`（本地）　SRC-2366E6185E01
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_x_pos/manifest.json`（本地）　SRC-ABF43163E0C4
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_x_pos_restored.json`（本地）　SRC-720FFBDAA610
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_y_neg/manifest.json`（本地）　SRC-BF325A756994
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_y_neg_restored.json`（本地）　SRC-AF4D0A5C05B4
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_y_pos/manifest.json`（本地）　SRC-E640CB1CBAB5
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_y_pos_restored.json`（本地）　SRC-61B77D0F6426
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_z_neg/manifest.json`（本地）　SRC-E20AC10EF50C
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_z_neg_restored.json`（本地）　SRC-EA049173041F
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_z_pos/manifest.json`（本地）　SRC-E424337C9F36
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_z_pos_restored.json`（本地）　SRC-FC6E4863ABD3
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_x_neg/manifest.json`（本地）　SRC-517E5E3240E6
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_x_neg_restored.json`（本地）　SRC-D7869F6350B3
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_x_pos/manifest.json`（本地）　SRC-55BB32571E3F
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_x_pos_restored.json`（本地）　SRC-478F65801E93
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_y_neg/manifest.json`（本地）　SRC-2E97E529C21E
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_y_neg_restored.json`（本地）　SRC-AF5F8F00F338
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_y_pos/manifest.json`（本地）　SRC-9142A1B936FA
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_y_pos_restored.json`（本地）　SRC-4DC33E858E28
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_z_neg/manifest.json`（本地）　SRC-A6EBE26A99D9
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_z_neg_restored.json`（本地）　SRC-0B19A383CAAF
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_z_pos/manifest.json`（本地）　SRC-E54E6273FB35
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_z_pos_restored.json`（本地）　SRC-4B8D33A91D0E
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ik_right_arm_enabled/manifest.json`（本地）　SRC-DB109E479F3C
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ik_right_wrist_x/manifest.json`（本地）　SRC-CFC957AF7312
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ik_right_wrist_x_restored.json`（本地）　SRC-EDF5521943A8
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ik_right_wrist_y/manifest.json`（本地）　SRC-9246DF54B166
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ik_right_wrist_y_restored.json`（本地）　SRC-5FFDB6715ACB
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ik_right_wrist_z/manifest.json`（本地）　SRC-FC8BF3645881
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ik_right_wrist_z_restored.json`（本地）　SRC-F4EC4BE53EAE
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ready`（本地）　SRC-8CF0BBACF31D
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_rotate_x/manifest.json`（本地）　SRC-1011A05F1A9B
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_rotate_x_restored.json`（本地）　SRC-0C5447223FFB
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_rotate_y/manifest.json`（本地）　SRC-2568E926E86A
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_rotate_y_restored.json`（本地）　SRC-AC3D34524CD8
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_rotate_z/manifest.json`（本地）　SRC-827CE169C19A
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_rotate_z_restored.json`（本地）　SRC-DCC45AD11783
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_translate_x/manifest.json`（本地）　SRC-7915F0D012EA
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_translate_x_restored.json`（本地）　SRC-79E2828E8B19
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_translate_y/manifest.json`（本地）　SRC-36F503EA7223
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_translate_y_restored.json`（本地）　SRC-068A7E2EF73A
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_translate_z/manifest.json`（本地）　SRC-4C3FB2178977
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_translate_z_restored.json`（本地）　SRC-6E40D20F4B4B
- `GameDate/step2/calibration/.staging/fbd54367570b4717a85baa2c7cad69ff/baseline/manifest.json`（本地）　SRC-A6A5EB77B5CE
- `GameDate/step2/calibration/.staging/fbd54367570b4717a85baa2c7cad69ff/baseline_repeat/manifest.json`（本地）　SRC-04D0C331ACE1
- `GameDate/step2/calibration/.staging/fbd54367570b4717a85baa2c7cad69ff/ready`（本地）　SRC-AE1BF2ECCDF2
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/after_fk_restored/manifest.json`（本地）　SRC-CDB4677EF04A
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/after_ik_restored/manifest.json`（本地）　SRC-02603AC0ECCA
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/baseline/manifest.json`（本地）　SRC-E92966A8C6C6
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/cleanup.json`（本地）　SRC-6ACD6310EB05
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/final_restored/manifest.json`（本地）　SRC-FBE53CA9C6AA
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_after_chain/manifest.json`（本地）　SRC-9374F302B215
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_chain_shoulder/manifest.json`（本地）　SRC-27AF269649A4
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_chain_shoulder_elbow/manifest.json`（本地）　SRC-CA29363BACD7
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_control_head/manifest.json`（本地）　SRC-4D5664F6EBC2
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_control_left_elbow/manifest.json`（本地）　SRC-E54684EB4C02
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_control_left_knee/manifest.json`（本地）　SRC-1012FBEC9E25
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_control_left_shoulder/manifest.json`（本地）　SRC-2AC42BD1ACAE
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_control_left_wrist/manifest.json`（本地）　SRC-758883038B06
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_control_right_knee/manifest.json`（本地）　SRC-CBA627E970AE
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_control_torso/manifest.json`（本地）　SRC-BFD4CD803EF4
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_enabled/manifest.json`（本地）　SRC-162B333AD64B
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_extended_enabled/manifest.json`（本地）　SRC-F0AC2F6BE918
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_nonzero_elbow_absolute/manifest.json`（本地）　SRC-82B02993F07E
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_nonzero_reference/manifest.json`（本地）　SRC-95B8869AF1E3
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_three_right_elbow/manifest.json`（本地）　SRC-6E817C7CB7EA
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_three_right_shoulder/manifest.json`（本地）　SRC-CC10078A1764
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_three_right_wrist/manifest.json`（本地）　SRC-DC6044E2DE2B
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_control_left_ankle/manifest.json`（本地）　SRC-FE8AE114F093
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_control_left_wrist/manifest.json`（本地）　SRC-E952E215C967
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_control_right_ankle/manifest.json`（本地）　SRC-2394C9132776
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_extended_reference/manifest.json`（本地）　SRC-5EE9E93C160A
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_right_hand_combined/manifest.json`（本地）　SRC-683FDA8450C5
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_right_hand_world_x/manifest.json`（本地）　SRC-1932935583CC
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_right_hand_world_y/manifest.json`（本地）　SRC-49B2E590A7AF
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_right_hand_world_z/manifest.json`（本地）　SRC-308C359AF39E
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_transformed_reference/manifest.json`（本地）　SRC-A457E1EC7F05
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ready`（本地）　SRC-39D48ECCA1C7
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/root_transformed_ik_off/manifest.json`（本地）　SRC-B9971E1F6B19

</details>

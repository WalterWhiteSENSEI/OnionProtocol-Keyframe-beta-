# 10 LLM与智能体

[研究索引](../_catalog/research_index.md) · [缺口清单](../_catalog/gaps.md) · [规划 v0.1](../_catalog/README_plan_v0.1.md) · [逐文件索引](../_catalog/index.jsonl)

**外部 MCP 和内置模型 API 如何共享场景状态、工具与回读？**

同卡双入口草稿一致，内置端使用 HTTP 模拟，真实模型效果待测。

## 已有证据与适用范围

原稿 §2.8、KN-008 与 EXP-008 记录几何到姿态语义。Python 有 17 个本地运动工具，Go 验证版双入口共用 7 个场景工具。外部 stdio 历史回执覆盖 8 卡、44 次成功、19 次预期拒绝、8 份草稿及 14 个键。内置 API 使用本地 HTTP 模拟服务三轮。两套工具的联合求解待接通。另有[双人物卡](../../experiments/timeline_readback/交接.md)的两键草稿，通过工作室实播和桌面全量复读。

## 术语、公式与假设

KN-008 的 dᶠ=Rᵂᶠᵀ(p目标−p参照)，位置按 m 或 U 记录，离散标签依赖参考系与死区。规划 §2、§7 给出自然语言、语义、几何、原始参数和迭代反馈分工。

## 语义映射建议

把“向前一点”解析为主体、参考系、位移区间和限制，再查询对象、拟定目标、求解、验收并反馈。保存原问句、工具结果、未解析项及预算。

## 尚待核实

真实模型调用、跨入口一致性、连续反馈修正、语义提升与成本尚缺对照。双接口的 XML 草稿与游戏执行属于不同验收点。

## 下一次验证建议

先用相同场景和确定性请求比对两端的对象 ID、工具返回、提案哈希及拒绝原因，再在独立批准的模型试验中测成功率、费用、延迟和纠错次数。

## 原文、实现与证据入口

|原位文件|主题|定位|
|---|---|---|
|[Delmas_2022_PoseScript.pdf](../references/README.md)|REF-003 原文 · PoseScript: Linking 3D Human Poses and Natural Language|PDF 1 题名、版本与 DOI · PDF 4–6 姿态描述与编码|
|[Delmas_2023_PoseFix.pdf](../references/README.md)|REF-004 原文 · PoseFix: Correcting 3D Human Poses with Natural Language|PDF 1 题名与版本 · PDF 3–6 姿态对|
|[08_pose_semantics.md](../knowledge/08_pose_semantics.md)|姿态语义与查询|原稿 §2.8|
|[semantics.py](../../src/python/kkai/semantics.py)|几何事实的阈值映射|L4 relative_position · L8 anatomical_direction|
|[motion_tools.py](../../src/python/kkai/motion_tools.py)|本地工具协议与运动会话|L11 clean · L19 MotionSession|
|[kkai_tools.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_tools.go)|场景工具与双入口调用约定|L10 kkObjects · L16 kkTracks|
|[kkai_api.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_api.go)|模型 API、MCP 与桌面调用|L20 kkModelCall · L23 string|
|[kkai_api_test.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_api_test.go)|模型 API、MCP 与桌面调用|L18 TestKKAIEmbedded|
|[双接口与整场景开发.md](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E4%B8%8E%E6%95%B4%E5%9C%BA%E6%99%AF%E5%BC%80%E5%8F%91.md)|场景工具与双入口调用约定|怎么用 · 已实现的共同工具|
|[verified.json](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/verified.json)|双入口验证或回归证据|fields: registrySession, catalog, typeConflicts, exeSHA256, tests|

## 跨领域关联

- [01 骨骼运动学](../01_skeleton_kinematics/README.md)　骨骼语义
- [09 约束与优化](../09_constraints_optimization/README.md)　求解与诊断
- [11 标准与引擎](../11_standards_engines/README.md)　工具及数据交换
- [13 实验与评估](../13_evaluation/README.md)　LLM 对照

## 本类归档

主类 29 项，交叉收录 46 项。按逐文件索引中的 10_llm_agents 查询两类记录。

<details>
<summary>REF-003 原文 · PoseScript: Linking 3D Human Poses and Natural Language · 1 项</summary>

- [research/references/papers/Delmas_2022_PoseScript.pdf](../references/README.md)　SRC-28683C6A2D91

</details>

<details>
<summary>REF-003 逐页提取语料 · PoseScript: Linking 3D Human Poses and Natural Language · 1 项</summary>

- [research/corpus/raw/Delmas_2022_PoseScript.jsonl](../corpus/README.md)　SRC-D9FCEBB7526B

</details>

<details>
<summary>REF-004 原文 · PoseFix: Correcting 3D Human Poses with Natural Language · 1 项</summary>

- [research/references/papers/Delmas_2023_PoseFix.pdf](../references/README.md)　SRC-2A47262158BA

</details>

<details>
<summary>REF-004 逐页提取语料 · PoseFix: Correcting 3D Human Poses with Natural Language · 1 项</summary>

- [research/corpus/raw/Delmas_2023_PoseFix.jsonl](../corpus/README.md)　SRC-93CC82CB4A66

</details>

<details>
<summary>几何事实的阈值映射 · 1 项</summary>

- [src/python/kkai/semantics.py](../../src/python/kkai/semantics.py)　SRC-48099CB1F6F0

</details>

<details>
<summary>姿态几何查询 · 1 项</summary>

- [src/python/kkai/query.py](../../src/python/kkai/query.py)　SRC-6770B38ED549

</details>

<details>
<summary>姿态语义与查询 · 1 项</summary>

- [research/knowledge/08_pose_semantics.md](../knowledge/08_pose_semantics.md)　SRC-4CA12BA8A70C

</details>

<details>
<summary>本地工具协议与运动会话 · 1 项</summary>

- [src/python/kkai/motion_tools.py](../../src/python/kkai/motion_tools.py)　SRC-619E01A755E4

</details>

<details>
<summary>场景工具与双入口调用约定 · 2 项</summary>

- [OnionProtocol-Keyframe-beta-/双接口研究/kkai_tools.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_tools.go)　SRC-377C0B83271E
- [OnionProtocol-Keyframe-beta-/双接口研究/双接口与整场景开发.md](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E4%B8%8E%E6%95%B4%E5%9C%BA%E6%99%AF%E5%BC%80%E5%8F%91.md)　SRC-DDC0DE880705

</details>

<details>
<summary>本地求解工具调用记录 · 2 项</summary>

- [GameDate/motion_bridge_master/evidence/attempt-02/generated/tool_trace.json](../../GameDate/motion_bridge_master/evidence/attempt-02/generated/tool_trace.json)　SRC-035F69EDF57F
- [GameDate/motion_bridge_master/generated/tool_trace.json](../../GameDate/motion_bridge_master/generated/tool_trace.json)　SRC-257A6233015B

</details>

<details>
<summary>模型 API、MCP 与桌面调用 · 5 项</summary>

- [OnionProtocol-Keyframe-beta-/双接口研究/ask.js](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/ask.js)　SRC-9C4289504CBE
- [OnionProtocol-Keyframe-beta-/双接口研究/kkai_api.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_api.go)　SRC-A69799090839
- [OnionProtocol-Keyframe-beta-/双接口研究/kkai_api_test.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_api_test.go)　SRC-C25A6EC565E1
- [OnionProtocol-Keyframe-beta-/双接口研究/main.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/main.go)　SRC-28F4172B1B2D
- [OnionProtocol-Keyframe-beta-/双接口研究/scene.js](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/scene.js)　SRC-675151B674D2

</details>

<details>
<summary>EXP-008 · 姿态语义与查询 · 6 项</summary>

- [experiments/exp008_pose_semantics.py](../../experiments/exp008_pose_semantics.py)　SRC-9524247329DF
- [experiments/exp008_report.md](../../experiments/exp008_report.md)　SRC-AF139915990E
- [experiments/exp008_result.txt](../../experiments/exp008_result.txt)　SRC-BB9094A33595
- [experiments/figures/exp008/pose_semantics.html](../../experiments/figures/exp008/pose_semantics.html)　SRC-F6C58BFE7476
- [experiments/figures/exp008/pose_semantics_3d.png](../../experiments/figures/exp008/pose_semantics_3d.png)　SRC-CBDBB051F261
- [experiments/figures/exp008/spatial_facts.json](../../experiments/figures/exp008/spatial_facts.json)　SRC-B96E406C0331

</details>

<details>
<summary>快照、查询及合成语义数据 · 6 项</summary>

- [data/synthetic/dev002/facts.json](../../data/synthetic/dev002/facts.json)　SRC-2A96B909DDC9
- [data/synthetic/dev002/skeleton.html](../../data/synthetic/dev002/skeleton.html)　SRC-0302DC658B7A
- [data/synthetic/dev002/snapshot.json](../../data/synthetic/dev002/snapshot.json)　SRC-00DC96B5657A
- [docs/dev002_003_data.md](../../docs/dev002_003_data.md)　SRC-C7EA6067C74D
- [scripts/demo_snapshot.py](../../scripts/demo_snapshot.py)　SRC-F806550571DA
- [scripts/register_dev002_003.ps1](../../scripts/register_dev002_003.ps1)　SRC-6676D9A1EF1E

</details>

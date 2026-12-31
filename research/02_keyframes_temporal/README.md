# 02 参数化K帧与时间

[研究索引](../_catalog/research_index.md) · [缺口清单](../_catalog/gaps.md) · [规划 v0.1](../_catalog/README_plan_v0.1.md) · [逐文件索引](../_catalog/index.jsonl)

**离散 K 帧如何在真实时间轴上变成可重复的运动？**

连续实播累计 1,011 帧，跨身高重绑、冲突预检与场景卡重载已验。

## 已有证据与适用范围

原生 1.5.6 的独立插值委托共 12 个工况。离线候选含 3 条变化轨、13 个时刻，101 点上腕部最大目标误差 0.001367679 U，失败采样 0。旧桥两次退出，旧候选回放记录 0 帧。[新实机记录](../../experiments/timeline_readback/交接.md) 含 219 帧单轨和 183 帧双轨，四轮恢复均核对。原桥要求至少 3 个控制器、暂停 Timeline 后直写 FK。右肩单轨已有 5 个离线预测点。另有 S34 头颈两条局部旋转在 22,670 点的预览对照，最大差约 0.000111°。新增 [三维重载和双入口复读](../../experiments/timeline_readback/roundtrip.json) 487 帧。原生导入遇到已有肩轨时仍导入肘轨，实验桥已验证成对拒绝。两入口草稿改动 2/66 键，工作室另存后全量读回。[跨身高重绑回归](../../experiments/timeline_readback/联合采集/连续任务回归/rebind/summary.json) 两段各 61 帧，0.5 秒两档位移相差约 0.011715 U。

## 术语、公式与假设

草稿 §2.8.10–22 和 REF-001 第 9 章讨论时间参数化。时间 t 以 s 计，段内 u=(t−t₀)/(t₁−t₀)，要求 t₁>t₀。单位四元数先按点积对齐符号，再求最短弧 SLERP。旋转差以 rad 或明确的 ° 计。长弧、曲线切线和离散事件需要额外语义。

## 语义映射建议

“缓慢转头再停住”要给出键时刻、角度、停留区间、曲线和循环规则。编辑时保留原 XML、owner、对象绑定及超出预览范围的键。

## 尚待核实

双人物卡的同帧冲突和保存重载已验。跨体型、混合轨道恢复、全插件环境和旧桥退出原因待查。S34 首尾头颈方向跳变。

## 下一次验证建议

复用[成对预检和另存卡](../../experiments/timeline_readback/交接.md)，测混合轨道冲突、路径缺失和中断恢复。

## 原文、实现与证据入口

<details>
<summary>常驻工作室与联合采集 · 4 项</summary>

- [跨身高重绑和既有肘轨冲突探针](../../experiments/timeline_readback/RebindProbe.cs)　SRC-A90CA9650474
- [跨身高重绑和既有肘轨冲突 · 诊断原始事件](../../experiments/timeline_readback/联合采集/rebind/observations.jsonl)　SRC-736ED25B97DC
- [跨身高重绑和既有肘轨冲突 · 连续回归原始事件](../../experiments/timeline_readback/联合采集/连续任务回归/rebind/observations.jsonl)　SRC-77B8D76195C4
- [连续任务失效选择节点原始事件](../../experiments/timeline_readback/联合采集/选择残留/observations.jsonl)　SRC-0B2DAA468CD5

</details>

<details>
<summary>三维与双人物场景卡 · 9 项</summary>

- [成对轨道预检、双人重绑和场景卡实验](../../experiments/timeline_readback/ReloadProbe.cs)　SRC-F9B2A3C92582
- [首轮 XML原始实机事件](../../experiments/timeline_readback/reload/observations.jsonl)　SRC-B22D3C88CE94
- [首轮 XML · 按所选人物导入的 XML](../../experiments/timeline_readback/reload/arm-single.xml)　SRC-4FDA732E2084
- [首轮 XML · 场景索引 XML](../../experiments/timeline_readback/reload/arm-scene.xml)　SRC-BE01FF74B5B2
- [双人场景卡原始实机事件](../../experiments/timeline_readback/card/observations.jsonl)　SRC-39578BFE9CC3
- [双人场景卡 · 按所选人物导入的 XML](../../experiments/timeline_readback/card/arm-single.xml)　SRC-B2FEBE4FC33A
- [双人场景卡 · 场景索引 XML](../../experiments/timeline_readback/card/arm-scene.xml)　SRC-64D40750A2BF
- [双入口一致的肩肘保持草稿](../../experiments/timeline_readback/draft/draft.xml)　SRC-5FDC6EF85B7F
- [草稿实播和另存原始事件](../../experiments/timeline_readback/draft/observations.jsonl)　SRC-A62B84B73DAC

</details>

<details>
<summary>工作室实机对照 · 7 项</summary>

- [Go 肩肘整段任务调用](../../experiments/timeline_readback/relay.go)　SRC-C517087FD427
- [隔离工作室实机复现入口](../../experiments/timeline_readback/run_studio.py)　SRC-EF19E6577A9C
- [Timeline 原生播放及相机、IK 采集器](../../experiments/timeline_readback/TimelineProbe.cs)　SRC-BE1B36083B05
- [单轨、暂停与回环初测](../../experiments/timeline_readback/single.jsonl)　SRC-4B9E1202B5E3
- [肩肘双轨首次播放](../../experiments/timeline_readback/paired.jsonl)　SRC-8BD1BFD6EE2B
- [双轨恢复和 90 帧 IK 复查](../../experiments/timeline_readback/live/observations.jsonl)　SRC-612B18FC6D00
- [高精度计时和左肘弯曲方向对照](../../experiments/timeline_readback/arm_control/observations.jsonl)　SRC-06A609EDA355

</details>

|原位文件|主题|定位|
|---|---|---|
|[09_temporal_motion.md](../knowledge/09_temporal_motion.md)|时间域参数化、插值与运动评价草稿|2.8.10 人体姿态的时间域参数化表征 · 2.8.11 关键帧与独立参数轨道|
|[Lynch_Park_Modern_Robotics.pdf](../references/README.md)|REF-001 原文 · Modern Robotics: Mechanics, Planning, and Control|PDF 1 封面 · PDF 31 Ch.2|
|[motion_timeline.py](../../src/python/kkai/motion_timeline.py)|时间轨道与区间目标|L7 Timeline · L10 __init__|
|[timeline_native.py](../../src/python/kkai/timeline_native.py)|Guide 插值模型和离线候选|L6 guide_rotation · L10 nearby_euler|
|[dev_motion_v021.md](../../docs/dev_motion_v021.md)|原生插值模型与离线复算|输入与验收 · 修改|
|[report.md](../../GameDate/motion_bridge_master/report.md)|动画桥接、插值委托、候选和回放状态|P0 运行时基准和候选 · P0 Timeline 原生委托|
|[timeline_delegate_witness.json](../../GameDate/motion_bridge_master/execution/timeline_delegate_witness.json)|动画桥接、插值委托、候选和回放状态|fields: session, status, scope, results, input_restore|
|[report.json](../../data/processed/timeline_native/report.json)|原生插值模型与离线复算|fields: hashes, capture_hashes, session, controls, changed_tracks, key_count, samples, max_linear_wrist_error_u, max_native_wrist_error|
|[K帧调查与复用报告.md](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/K%E5%B8%A7%E8%B0%83%E6%9F%A5%E4%B8%8E%E5%A4%8D%E7%94%A8%E6%8A%A5%E5%91%8A.md)|Timeline 轨道、模型及场景样本统计|先看这些文件 · 1　样本和导出|
|[playback-audit.json](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/playback-audit.json)|K 帧采样、插值、预览和回归|fields: scene, sourceXmlSha256, mode, timeRange, testTimes, gridHz, packetBytes, channels, tracks|

## 跨领域关联

- [01 骨骼运动学](../01_skeleton_kinematics/README.md)　角色控制器
- [03 摄影机与构图](../03_camera_cinematography/README.md)　镜头连续运动与切镜事件
- [08 物理与交互](../08_physics_interaction/README.md)　滑移
- [11 标准与引擎](../11_standards_engines/README.md)　轨道格式与绑定

## 本类归档

主类 141 项，交叉收录 106 项。按逐文件索引中的 02_keyframes_temporal 查询两类记录。

<details>
<summary>本轮补录与复核 · 4 项</summary>

- [research/notes/KKAI_2.9_从姿态到动作.docx](../../research/notes/KKAI_2.9_从姿态到动作.docx)　SRC-D24871A948DF
- [experiments/timeline_readback/preflight.py](../../experiments/timeline_readback/preflight.py)　SRC-378E920C81AC
- [experiments/timeline_readback/交接.md](../../experiments/timeline_readback/交接.md)　SRC-EF792C53264B
- [experiments/timeline_readback/preflight.json](../../experiments/timeline_readback/preflight.json)　SRC-2C948FAD4925

</details>

<details>
<summary>Guide 插值模型和离线候选 · 1 项</summary>

- [src/python/kkai/timeline_native.py](../../src/python/kkai/timeline_native.py)　SRC-DA1858D637FD

</details>

<details>
<summary>时间域参数化、插值与运动评价草稿 · 1 项</summary>

- [research/knowledge/09_temporal_motion.md](../knowledge/09_temporal_motion.md)　SRC-E7B0142CA8EE

</details>

<details>
<summary>时间轨道与区间目标 · 1 项</summary>

- [src/python/kkai/motion_timeline.py](../../src/python/kkai/motion_timeline.py)　SRC-C0538856E0B0

</details>

<details>
<summary>历史任务书与验收条件 · 2 项</summary>

- [GameDate/README_MCP_TIMELINE_RECOVERY.md](../../GameDate/README_MCP_TIMELINE_RECOVERY.md)　SRC-099264A91D85
- [GameDate/README_MOTION_BRIDGE_MASTER.md](../../GameDate/README_MOTION_BRIDGE_MASTER.md)　SRC-44607D2A6269

</details>

<details>
<summary>右臂离线动作与采样对照 · 2 项</summary>

- [OnionProtocol-Keyframe-beta-/验证/KKAI-right-arm.onion.json](../../OnionProtocol-Keyframe-beta-/%E9%AA%8C%E8%AF%81/KKAI-right-arm.onion.json)　SRC-827D377CB8F5
- [OnionProtocol-Keyframe-beta-/验证/check-right-arm.mjs](../../OnionProtocol-Keyframe-beta-/%E9%AA%8C%E8%AF%81/check-right-arm.mjs)　SRC-DB4503898FAD

</details>

<details>
<summary>时间轴、动作数据或轨道读写 · 测试源码 · 2 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_mmd_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_mmd_test.go)　SRC-C5D351CFB983
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/test_motion_reader.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/test_motion_reader.py)　SRC-BCA4EE618CEA

</details>

<details>
<summary>运动求解、时间轴与结果 · 5 项</summary>

- [data/processed/motion_v02/multi_target.json](../../data/processed/motion_v02/multi_target.json)　SRC-8D009B94E010
- [docs/dev_motion_v02.md](../../docs/dev_motion_v02.md)　SRC-24ED01C18387
- [experiments/motion_v02_result.txt](../../experiments/motion_v02_result.txt)　SRC-F7D5D66DFECC
- [scripts/demo_motion.py](../../scripts/demo_motion.py)　SRC-91FB922D8D75
- [scripts/register_motion_v02.ps1](../../scripts/register_motion_v02.ps1)　SRC-4B37FDAF060D

</details>

<details>
<summary>Timeline 轨道、模型及场景样本统计 · 6 项</summary>

- [OnionProtocol-Keyframe-beta-/K帧研究/K帧调查与复用报告.md](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/K%E5%B8%A7%E8%B0%83%E6%9F%A5%E4%B8%8E%E5%A4%8D%E7%94%A8%E6%8A%A5%E5%91%8A.md)　SRC-1F635D8A89E0
- [OnionProtocol-Keyframe-beta-/K帧研究/models.csv](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/models.csv)　SRC-797577F79D12
- [OnionProtocol-Keyframe-beta-/K帧研究/scene-index.json](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/scene-index.json)　SRC-9041DD9C9A4F
- [OnionProtocol-Keyframe-beta-/K帧研究/scenes.csv](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/scenes.csv)　SRC-87552B20164E
- [OnionProtocol-Keyframe-beta-/K帧研究/summary.json](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/summary.json)　SRC-15135AFAFC99
- [OnionProtocol-Keyframe-beta-/K帧研究/tracks.csv](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/tracks.csv)　SRC-1473795C724F

</details>

<details>
<summary>原生插值模型与离线复算 · 8 项</summary>

- [data/processed/timeline_native/native.html](../../data/processed/timeline_native/native.html)　SRC-7BA2BC110126
- [data/processed/timeline_native/native_3d.png](../../data/processed/timeline_native/native_3d.png)　SRC-6F9B5344A503
- [data/processed/timeline_native/native_candidate.json](../../data/processed/timeline_native/native_candidate.json)　SRC-7514F416A85F
- [data/processed/timeline_native/native_error.png](../../data/processed/timeline_native/native_error.png)　SRC-9D35E5FD9755
- [data/processed/timeline_native/report.json](../../data/processed/timeline_native/report.json)　SRC-2D39B8A978F2
- [docs/dev_motion_v021.md](../../docs/dev_motion_v021.md)　SRC-53FF60A6E4CC
- [scripts/audit_timeline_native.py](../../scripts/audit_timeline_native.py)　SRC-5A937CB9C9FD
- [scripts/register_motion_v021.ps1](../../scripts/register_motion_v021.ps1)　SRC-BE20438841C2

</details>

<details>
<summary>时间轴、动作数据或轨道读写 · 12 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/frontend/model-mmd-files.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-mmd-files.js)　SRC-FD2B5EB4B5F7
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-mmd-player.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-mmd-player.js)　SRC-AA2529228332
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-mmd-rig.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-mmd-rig.js)　SRC-2BCBCC0133FB
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-motion.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-motion.js)　SRC-4D89846CC745
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-vmd.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-vmd.js)　SRC-015F50837A2C
- [OnionProtocol-Keyframe-beta-(src)/frontend/motion.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/motion.js)　SRC-7D680EFC74F1
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_mmd.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_mmd.go)　SRC-6CDC24688453
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_motion_library.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_motion_library.go)　SRC-96E5E53DE20C
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/scene_timeline.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_timeline.go)　SRC-19D44C67134F
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/CharacterMotion.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/CharacterMotion.cs)　SRC-00C1E0E7D742
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/character_core/motion.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/character_core/motion.py)　SRC-DEEE897EE7EE
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/motion_reader.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/motion_reader.py)　SRC-1C10EDAD772F

</details>

<details>
<summary>K 帧采样、插值、预览和回归 · 29 项</summary>

- `OnionProtocol-Keyframe-beta-/K帧研究/OnionProtocol.KeyframeCheck.exe`（本地）　SRC-ECB55DF0BDA3
- [OnionProtocol-Keyframe-beta-/K帧研究/S34-head-neck.onion.json](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/S34-head-neck.onion.json)　SRC-85DF088BE57E
- [OnionProtocol-Keyframe-beta-/K帧研究/baseline.json](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/baseline.json)　SRC-D0BF312AA57A
- [OnionProtocol-Keyframe-beta-/K帧研究/baseline.log](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/baseline.log)　SRC-7377F24DB181
- [OnionProtocol-Keyframe-beta-/K帧研究/bridge.py](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/bridge.py)　SRC-AF8276B272AA
- [OnionProtocol-Keyframe-beta-/K帧研究/build.json](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/build.json)　SRC-EA9839247345
- [OnionProtocol-Keyframe-beta-/K帧研究/check-bridge.mjs](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/check-bridge.mjs)　SRC-B8795BD5B0BC
- [OnionProtocol-Keyframe-beta-/K帧研究/clock-audit.json](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/clock-audit.json)　SRC-1596B9C4AB6F
- [OnionProtocol-Keyframe-beta-/K帧研究/clock.py](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/clock.py)　SRC-1E9D023423A1
- [OnionProtocol-Keyframe-beta-/K帧研究/curve-comparison.json](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/curve-comparison.json)　SRC-3F554DDE1123
- [OnionProtocol-Keyframe-beta-/K帧研究/fix.py](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/fix.py)　SRC-F210C02F0A2A
- [OnionProtocol-Keyframe-beta-/K帧研究/groups.ps1](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/groups.ps1)　SRC-C05E821AD83A
- [OnionProtocol-Keyframe-beta-/K帧研究/keyframe-count.patch](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/keyframe-count.patch)　SRC-9CE581C98EA3
- [OnionProtocol-Keyframe-beta-/K帧研究/kkai_key_count_test.go](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/kkai_key_count_test.go)　SRC-9027EECAD8F3
- [OnionProtocol-Keyframe-beta-/K帧研究/kkai_survey_test.go](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/kkai_survey_test.go)　SRC-3BE4D5F51671
- [OnionProtocol-Keyframe-beta-/K帧研究/mathf-il.txt](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/mathf-il.txt)　SRC-244D3ACEFEBC
- [OnionProtocol-Keyframe-beta-/K帧研究/native-groups.json](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/native-groups.json)　SRC-AD8F63DB9CFE
- [OnionProtocol-Keyframe-beta-/K帧研究/near-times.csv](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/near-times.csv)　SRC-18BAD9EAF33A
- [OnionProtocol-Keyframe-beta-/K帧研究/playback-audit.json](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/playback-audit.json)　SRC-F0E925A15659
- [OnionProtocol-Keyframe-beta-/K帧研究/preview-check.mjs](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/preview-check.mjs)　SRC-480B87A4D909
- [OnionProtocol-Keyframe-beta-/K帧研究/preview-notice.patch](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/preview-notice.patch)　SRC-32E5DAB74B5B
- [OnionProtocol-Keyframe-beta-/K帧研究/preview-times.json](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/preview-times.json)　SRC-05A07A6DA6E6
- [OnionProtocol-Keyframe-beta-/K帧研究/preview.log](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/preview.log)　SRC-10E5C63B24FF
- [OnionProtocol-Keyframe-beta-/K帧研究/regression.log](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/regression.log)　SRC-00DD0EABCB7C
- [OnionProtocol-Keyframe-beta-/K帧研究/scene-preview.js](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/scene-preview.js)　SRC-EBCE28EC471B
- [OnionProtocol-Keyframe-beta-/K帧研究/scene_timeline_keyframes.go](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/scene_timeline_keyframes.go)　SRC-5A4DD6344CBE
- [OnionProtocol-Keyframe-beta-/K帧研究/survey.json](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/survey.json)　SRC-1719857A6979
- [OnionProtocol-Keyframe-beta-/K帧研究/survey.log](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/survey.log)　SRC-F3202D9CF11D
- [OnionProtocol-Keyframe-beta-/K帧研究/survey.py](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/survey.py)　SRC-C95494210FB7

</details>

<details>
<summary>动画桥接、插值委托、候选和回放状态 · 48 项</summary>

- `GameDate/motion_bridge_master.zip`（本地）　SRC-42F35F42987B
- [GameDate/motion_bridge_master/README.md](../../GameDate/motion_bridge_master/README.md)　SRC-7ADE26F73447
- [GameDate/motion_bridge_master/capture/manifest.json](../../GameDate/motion_bridge_master/capture/manifest.json)　SRC-1DFF74765A33
- [GameDate/motion_bridge_master/capture/sessions/7ed246f061b94e33908ab00bff686b1e/manifest.json](../../GameDate/motion_bridge_master/capture/sessions/7ed246f061b94e33908ab00bff686b1e/manifest.json)　SRC-6163EF83DF2D
- [GameDate/motion_bridge_master/collector/Build-Motion.ps1](../../GameDate/motion_bridge_master/collector/Build-Motion.ps1)　SRC-F5872224F0A9
- [GameDate/motion_bridge_master/collector/Inspect-Animation.ps1](../../GameDate/motion_bridge_master/collector/Inspect-Animation.ps1)　SRC-C4F79547A119
- [GameDate/motion_bridge_master/collector/Inspect-TrackExtensions.ps1](../../GameDate/motion_bridge_master/collector/Inspect-TrackExtensions.ps1)　SRC-A8867439C105
- [GameDate/motion_bridge_master/collector/MotionBridge.cs](../../GameDate/motion_bridge_master/collector/MotionBridge.cs)　SRC-AA9E3CA632D8
- [GameDate/motion_bridge_master/collector/Restore-EditorConfig.py](../../GameDate/motion_bridge_master/collector/Restore-EditorConfig.py)　SRC-74DF7ADBE917
- [GameDate/motion_bridge_master/collector/prepare_motion.py](../../GameDate/motion_bridge_master/collector/prepare_motion.py)　SRC-78E18D1BD4F0
- [GameDate/motion_bridge_master/collector/publish_motion.py](../../GameDate/motion_bridge_master/collector/publish_motion.py)　SRC-D68BB75CA908
- [GameDate/motion_bridge_master/collector/repl-command.txt](../../GameDate/motion_bridge_master/collector/repl-command.txt)　SRC-4D0411271647
- [GameDate/motion_bridge_master/evidence/attempt-01/capture/sessions/0120b910f6ee4d2fa37b76c38ea06409/manifest.json](../../GameDate/motion_bridge_master/evidence/attempt-01/capture/sessions/0120b910f6ee4d2fa37b76c38ea06409/manifest.json)　SRC-31C2DA592D1B
- [GameDate/motion_bridge_master/evidence/attempt-01/cleanup.json](../../GameDate/motion_bridge_master/evidence/attempt-01/cleanup.json)　SRC-2829BCDD20F0
- [GameDate/motion_bridge_master/evidence/attempt-01/timeline_delegate_witness.json](../../GameDate/motion_bridge_master/evidence/attempt-01/timeline_delegate_witness.json)　SRC-B52BAEF2D573
- [GameDate/motion_bridge_master/evidence/attempt-02/capture/manifest.json](../../GameDate/motion_bridge_master/evidence/attempt-02/capture/manifest.json)　SRC-CB2EAA60B71D
- [GameDate/motion_bridge_master/evidence/attempt-02/capture/sessions/9d79877b7e854a22aa628adf06c60347/manifest.json](../../GameDate/motion_bridge_master/evidence/attempt-02/capture/sessions/9d79877b7e854a22aa628adf06c60347/manifest.json)　SRC-E4327941C827
- [GameDate/motion_bridge_master/evidence/attempt-02/execution/timeline_delegate_witness.json](../../GameDate/motion_bridge_master/evidence/attempt-02/execution/timeline_delegate_witness.json)　SRC-A770F43CA696
- [GameDate/motion_bridge_master/evidence/attempt-02/generated/game_motion.json](../../GameDate/motion_bridge_master/evidence/attempt-02/generated/game_motion.json)　SRC-ADB8C2EBFFFE
- [GameDate/motion_bridge_master/evidence/attempt-02/generated/handoff-9d79877b7e854a22aa628adf06c60347.tsv](../../GameDate/motion_bridge_master/evidence/attempt-02/generated/handoff-9d79877b7e854a22aa628adf06c60347.tsv)　SRC-EC8C7785AECE
- [GameDate/motion_bridge_master/evidence/attempt-02/generated/offline_validation.json](../../GameDate/motion_bridge_master/evidence/attempt-02/generated/offline_validation.json)　SRC-0B506D2524FC
- [GameDate/motion_bridge_master/evidence/attempt-02/runtime.json](../../GameDate/motion_bridge_master/evidence/attempt-02/runtime.json)　SRC-A95027D6DD29
- [GameDate/motion_bridge_master/evidence/attempt-02/timeline_live_models.json](../../GameDate/motion_bridge_master/evidence/attempt-02/timeline_live_models.json)　SRC-81C660EAA6F9
- [GameDate/motion_bridge_master/evidence/historical-offline-smoke.txt](../../GameDate/motion_bridge_master/evidence/historical-offline-smoke.txt)　SRC-B5B1FD08F6F1
- [GameDate/motion_bridge_master/evidence/live-solver.log](../../GameDate/motion_bridge_master/evidence/live-solver.log)　SRC-22F369A3F51C
- [GameDate/motion_bridge_master/evidence/runtime-editor-after.sha256](../../GameDate/motion_bridge_master/evidence/runtime-editor-after.sha256)　SRC-2444A6101C85
- [GameDate/motion_bridge_master/evidence/runtime-editor-before.sha256](../../GameDate/motion_bridge_master/evidence/runtime-editor-before.sha256)　SRC-79CC01AE11BD
- [GameDate/motion_bridge_master/evidence/runtime-exit-last-matching-lines.txt](../../GameDate/motion_bridge_master/evidence/runtime-exit-last-matching-lines.txt)　SRC-A39D71EA0291
- [GameDate/motion_bridge_master/evidence/shalltyutils-track-il.txt](../../GameDate/motion_bridge_master/evidence/shalltyutils-track-il.txt)　SRC-4EFDD74FFFA6
- [GameDate/motion_bridge_master/execution/candidate_seen.json](../../GameDate/motion_bridge_master/execution/candidate_seen.json)　SRC-4B9EA930301E
- [GameDate/motion_bridge_master/execution/timeline_delegate_witness.json](../../GameDate/motion_bridge_master/execution/timeline_delegate_witness.json)　SRC-825711421502
- [GameDate/motion_bridge_master/execution/validation.json](../../GameDate/motion_bridge_master/execution/validation.json)　SRC-5F46868454ED
- [GameDate/motion_bridge_master/generated/game_motion.json](../../GameDate/motion_bridge_master/generated/game_motion.json)　SRC-9141FB7E98E2
- [GameDate/motion_bridge_master/generated/handoff-7ed246f061b94e33908ab00bff686b1e.tsv](../../GameDate/motion_bridge_master/generated/handoff-7ed246f061b94e33908ab00bff686b1e.tsv)　SRC-9508521CCF95
- [GameDate/motion_bridge_master/generated/offline_validation.json](../../GameDate/motion_bridge_master/generated/offline_validation.json)　SRC-AEBF08AF0CAF
- [GameDate/motion_bridge_master/manifest.json](../../GameDate/motion_bridge_master/manifest.json)　SRC-04E9EAB05899
- [GameDate/motion_bridge_master/report.md](../../GameDate/motion_bridge_master/report.md)　SRC-10AB71AAA24F
- [GameDate/motion_bridge_master/task_status.json](../../GameDate/motion_bridge_master/task_status.json)　SRC-77D6BC3310E1
- `GameDate/motion_bridge_master/.staging/KkaiMotionBridge.dll`（本地）　SRC-819AF90918EE
- `GameDate/motion_bridge_master/.staging/KkaiMotionBridge2.dll`（本地）　SRC-AAD77055F0EE
- `GameDate/motion_bridge_master/.staging/KkaiMotionBridgeBody.dll`（本地）　SRC-57A9B9DDB4C2
- `GameDate/motion_bridge_master/.staging/KkaiReadOnlyCapture.BuildInput.cs`（本地）　SRC-4160AEC986F2
- `GameDate/motion_bridge_master/.staging/editor-before-restore.cfg`（本地）　SRC-35E74B54CE73
- [GameDate/motion_bridge_master/.staging/playback-fragment.cs](../../GameDate/motion_bridge_master/.staging/playback-fragment.cs)　SRC-B615760D1B32
- `GameDate/motion_bridge_master/.staging/publish-end.py`（本地）　SRC-1351E5A3C17C
- `GameDate/motion_bridge_master/.staging/retry-watcher.log`（本地）　SRC-4A45F2C90867
- `GameDate/motion_bridge_master/.staging/timeline-probe.cs`（本地）　SRC-14E3D9B098FD
- `GameDate/motion_bridge_master/.staging/wait-for-baseline.log`（本地）　SRC-96C0B9774500

</details>

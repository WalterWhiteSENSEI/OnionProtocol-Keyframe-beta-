# KKAI 研究进度 · 2026-12-31

[证据索引](research_index.md) · [缺口](gaps.md) · [下一阶段](next_steps.md) · [首次数据核对](evidence_checks.json) · [当前分工](../../docs/并行任务与对话提示词.md) · [可追溯成果](../notes/results/交接.md)

已有工作可以支持从人体参数、几何查询和约束求解，到离线 K 帧与整场景 XML 草稿的研究。默认预设已完成原生单轨、肩肘双轨逐帧回读和双入口实验卡的编辑、另存与复读。真实模型是否提高任务准确率有待独立对照。

## 按规划里程碑核对

|阶段|当前判断|已实现或已保存|已验证的对象与剩余条件|
|---|---|---|---|
|0 归档|索引已更新|[逐文件索引](index.jsonl)、14 个领域入口及来源表|完整性检查见 [验收记录](verification.json)，来源与引用仍有缺项|
|1 人体|有条件通过|[dev001_core.md](../../docs/dev001_core.md) · [dev005_calibration.md](../../docs/dev005_calibration.md) · [dev005c_control.md](../../docs/dev005c_control.md)|参考系、骨架、约束和单角色受控工况有证据，掌面、真实尺度及独立人物仍待核。同预设两档身高已验|
|2 K 帧|重绑、保存和重载通过|[dev_motion_v02.md](../../docs/dev_motion_v02.md) · [dev_motion_v021.md](../../docs/dev_motion_v021.md) · [K帧调查与复用报告.md](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/K%E5%B8%A7%E8%B0%83%E6%9F%A5%E4%B8%8E%E5%A4%8D%E7%94%A8%E6%8A%A5%E5%91%8A.md)|[1,011 帧实播](../../experiments/timeline_readback/交接.md)，用户场景与完整插件待测|
|3 摄影机|变焦、移机、画幅及槽位召回已验|[相机矩阵及骨点](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/projection.json) · [FOV 草稿](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/verified.json)|[672 点](../../experiments/camera_projection/交接.md)最大误差 0.000494421 px，另有变焦、移机和恢复 60 点，最大误差 0.00014746 px。三画幅和镜后点最大误差 0.00014401 px。两槽交替召回 20 点最大误差 0.000123037 px|
|4 灯光与色彩|框架已有局部实现|[PreviewLighting.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/PreviewLighting.cs) · [model-postfx.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-postfx.js)|聚光灯强度、范围、角度、颜色、阴影、开关均与 Unity 读数一致，缺画面亮度与颜色校准|
|5 表情、材质与交互|分项实现|[ExpressionRig.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/ExpressionRig.cs) · [me-evidence.txt](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/me-evidence.txt) · [collision.py](../../src/python/kkai/collision.py)|5 种脸部轨道、3 种 ME 样本属性与静态几何有依据。同名道具 Cutoff 已单独写入、回读和恢复，保存重载待测|
|6 统一协议|局部结构可复用|[snapshot.py](../../src/python/kkai/snapshot.py) · [scene_timeline.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_timeline.go) · [kkai_scene.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_scene.go)|Animation IR、版本迁移、跨引擎往返仍是规划|
|7 LLM 导演|双入口原型|[双接口与整场景开发.md](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E4%B8%8E%E6%95%B4%E5%9C%BA%E6%99%AF%E5%BC%80%E5%8F%91.md) · [kkai_api_test.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_api_test.go)|外部 stdio 与内置模拟调用留有记录，真实模型、联动求解与反馈待测|
|8 基准与发布|题库准备|[dev006_master.md](../../docs/dev006_master.md) · [summary.json](../../data/processed/exp009_real/summary.json)|已核提示与答案键对应，缺真实回答、统计结果与复现包|

## 证据边界

**数学与实验。** 原稿覆盖 §2.1–2.8.10。[EXP-001](../../experiments/exp001_result.txt)、[EXP-002](../../experiments/exp002_result.txt) 本轮复算通过，日志记录环境和脚本哈希。[完整回归](../../docs/README.md) 66 项通过。EXP-003 至 008 的 6 份 UTF-16 日志均含对应 PASS 标记。EXP-005 到 008 还保留报告及图表。具体原件按 [论文—实验对照表](research_index.md) 检索。

**静态控制。** [综合清单](../../GameDate/step4/master_capture/manifest.json) 与 [派生报告](../../data/processed/game_master/report.json) 对应 371 帧、200 姿态、100 编辑对。含根变换 200 种，仅按局部构型去重 160 种。FK 37/39，[两次 spine03 操作](../../experiments/body_residuals/交接.md) 均未解析出控制器。37 个恢复快照中 35 个有实际控制器，另两次空列表也返回成功。IK 输入、目标、实际末端及恢复分别 10/11、10/11、3/11、11/11。20 条为综合采集离线门控路径，54 条为后续运动基准的身体及手指 FK。另在默认预设复测右腿三轴均达标。固定左腕时肘部投影方向跟随辅助点，正负位移的骨点位置均超差。各批次分别登记。

**常驻采集。** 一个进程先后完成[机位、挂接及聚光灯](../../experiments/timeline_readback/联合采集/scene/summary.json)、[ME 对照](../../experiments/timeline_readback/联合采集/material/summary.json)、身体 FK 和[重绑回归](../../experiments/timeline_readback/联合采集/连续任务回归/rebind/summary.json)。失效选择节点已清理，正式回归连续播放 122 帧。早先缺少程序集身份回读的 121 帧单独保留。

**时间与反馈。** [235 条注册记录](../../GameDate/motion_bridge_master/inventory/timeline_live_models.json)、[12 个独立委托](../../GameDate/motion_bridge_master/execution/timeline_delegate_witness.json)、[101 个离线采样点](../../data/processed/timeline_native/report.json) 和 [第 12408 帧交接回执](../../GameDate/motion_bridge_master/execution/candidate_seen.json) 对应不同验证对象。[隔离实播](../../experiments/timeline_readback/交接.md) 已核对跳转、暂停、回环和恢复。旧候选的播放反馈为 0 帧，两次退出原因未知，标记 executable=false。运动基准中有 54 路、162 维，右肩肘腕 3 路参与这次候选。

**整场景。** 逐卡、逐轨 CSV 按 scene 与 track 复核，118 卡中 90 卡含轨，17,728 轨共 722,901 键。S50/S12 与 S114/S07 分别共用 Timeline XML。历史试验中有 414 条轨超过 256 键预览上限，4,136 键晚于 duration。选轨与原始 XML 的边界见 [K帧调查与复用报告.md](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/K%E5%B8%A7%E8%B0%83%E6%9F%A5%E4%B8%8E%E5%A4%8D%E7%94%A8%E6%8A%A5%E5%91%8A.md)。S33 类型冲突含灯光 7、人物 9，保留拒绝回执。[双入口历史记录](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/verified.json) 中 8 张卡、44 次成功、19 次预期拒绝，8 个草稿共 14 个键。双人物实验卡另有 5 次成功、1 次预期拒绝，肩肘两键草稿的 SHA-256 与内置入口一致，实机另存后核对全部 66 个键。EXE 摘要与记录一致，Go 回归日志 21 PASS、2 SKIP。内置端使用 HTTP 模拟服务，窗口和实际模型待联调。

**LLM 对照。** 旧 EXP-009 的合成与实测每组各 144 题、2,000 题，A/B/C 是同题不同表征。实测训练、开发、测试分别 1,200、400、400 题。100 个姿态族未跨集合。测试对象仅一个角色，单个类别 frame_agreement 有 194/6 不平衡。C 组基础题提供直接标签。[历史摘要](../../data/processed/exp009_real/summary.json) 标明 llm_invoked=false。本次查到提示、答案键与评分程序，未找到真实模型回答及评分结果。

## 两套实验组定义

|代号|原 EXP-009|新规划 §10|
|---|---|---|
|A|原始位置、旋转等数值|纯自然语言|
|B|A 加连续几何计算量|原始数值参数|
|C|B 再加离散语义|参数化空间语义|
|D|无此组|语义加确定性工具|
|E|无此组|可选视觉反馈|

保留旧文件路径与原标签。未来分析按实验版本、组定义、提示哈希共同定位，避免同名组混算。

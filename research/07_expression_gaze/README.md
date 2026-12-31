# 07 表情与视线

[研究索引](../_catalog/research_index.md) · [缺口清单](../_catalog/gaps.md) · [规划 v0.1](../_catalog/README_plan_v0.1.md) · [逐文件索引](../_catalog/index.jsonl)

**眼、眉、口的离散选型与连续开合如何连接到视线和表演？**

已有框架实现与轨道样本，角色级映射待验。

## 已有证据与适用范围

从 tracks.csv 按 owner=Timeline 和 5 个模型汇总，28 张卡中共 73 轨、3,706 键。口开合 32 轨、眼开合 18、口型 11、眼型 9、眉 3。预览框架含眼球跟踪、脸部权重及 BlendShape 写入路径。

## 术语、公式与假设

整理定义 d=(目标−眼位)/‖目标−眼位‖，目标不能与眼位重合。单位前向 f 与 d 的夹角 θ=acos(clamp(f·d,−1,1))，单位 rad。双眼各用自己的原点。ExpressionRig.cs 的特定路径采用 weights[i]×100，映射范围仍按绑定验证。

## 语义映射建议

“看向道具”先解析目标点与头眼分工。“微笑”保留表演意图，需逐角色采样后建立可选组合。

## 尚待核实

缺 FACS 原始依据、角色表情字典、目标准确度、眨眼与口型时序、覆盖优先级及跨角色复现。

## 下一次验证建议

固定头部和镜头，先单通道扫眼、眉、口，再移动目标点。记录双眼角误差、迟滞、极限与无效绑定，另设组合控制复测。

## 原文、实现与证据入口

|原位文件|主题|定位|
|---|---|---|
|[models.csv](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/models.csv)|Timeline 轨道、模型及场景样本统计|77 rows · owner, model, registered_count, tracks, keys, enabled, character|
|[tracks.csv](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/tracks.csv)|Timeline 轨道、模型及场景样本统计|17728 rows · scene, track, owner, model, enabled, model_matches, object_index, tree_index, dict_key, kind|
|[model-expression.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-expression.js)|眼部、面部或形变预览|L4 boundedGaze · L13 rates|
|[model-eye-tracking.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-eye-tracking.js)|眼部、面部或形变预览|L9 frame · L26 createEyeTracking|
|[model_gaze.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_gaze.go)|眼部、面部或形变预览|L10 hasIrisLayer · L31 previewEyeMaterial|
|[ExpressionRig.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/ExpressionRig.cs)|眼部、面部或形变预览|L27 ExpressionRig · L29 Target|

## 跨领域关联

- [01 骨骼运动学](../01_skeleton_kinematics/README.md)　头眼骨架
- [02 参数化K帧与时间](../02_keyframes_temporal/README.md)　开合曲线和枚举事件
- [03 摄影机与构图](../03_camera_cinematography/README.md)　视线投影
- [12 叙事与艺术](../12_narrative_art/README.md)　表演评价

## 本类归档

主类 10 项，交叉收录 21 项。按逐文件索引中的 07_expression_gaze 查询两类记录。

<details>
<summary>眼部、面部或形变预览 · 测试源码 · 1 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_gaze_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_gaze_test.go)　SRC-EF1C4DE7B712

</details>

<details>
<summary>眼部、面部或形变预览 · 9 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/frontend/model-expression.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-expression.js)　SRC-E9FD3F7491B2
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-eye-tracking.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-eye-tracking.js)　SRC-2BED1F70459D
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_gaze.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_gaze.go)　SRC-6953EB5431CD
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/EyeCoverage.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/EyeCoverage.shader)　SRC-510118783777
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/EyelidMask.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/EyelidMask.shader)　SRC-C452EDC4F43B
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/AzEyes.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/AzEyes.cs)　SRC-11F9B426C490
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/ExpressionRig.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/ExpressionRig.cs)　SRC-48B8AEE102ED
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/IrisPass.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/IrisPass.cs)　SRC-4C3A7B6B72FA
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/character_core/face.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/character_core/face.py)　SRC-90B69BBA4FEF

</details>

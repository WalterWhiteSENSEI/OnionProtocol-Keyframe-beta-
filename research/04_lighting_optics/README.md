# 04 灯光与光影

[研究索引](../_catalog/research_index.md) · [缺口清单](../_catalog/gaps.md) · [规划 v0.1](../_catalog/README_plan_v0.1.md) · [逐文件索引](../_catalog/index.jsonl)

**游戏灯光参数能否稳定映射为人物局部布光和画面目标？**

聚光灯六项参数和附挂缩放已验，渲染亮度待标定。

## 已有证据与适用范围

12 张样本卡共 22 条 light* 轨、325 键，注册 6 种，实卡观察到 4 种。S18 开关、S41 颜色、S63 强度草稿有回执。S33 含 7 条灯光对象类型冲突，唯一范围例受此影响。框架含预览光、阴影及轮廓参数。[工作室与 Unity](../../experiments/timeline_readback/联合采集/scene/summary.json) 的聚光灯强度、范围、角度、颜色、阴影及开关读数一致。

## 术语、公式与假设

规划 §5.3 设局部方位 a 从 +Y 向 +X，仰角 e，距离 r>0。位置 r(cos e sin a, cos e cos a, sin e)。理想点光在无遮挡时 Eᵥ=Iᵥ max(0,n·l)/r²。仅当 Iᵥ 以 cd、r 以 m、方向为单位向量时，此处照度单位为 lx。游戏强度保留原值。

## 语义映射建议

“左后轮廓光”要同时指定人物轴、镜头轴、目标区域、灯型及相对主光的比较基准。

## 尚待核实

灯型和范围、真实单位、阴影与聚光角、角色光和地图光叠加、受控亮度反馈均缺标定。

## 下一次验证建议

固定相机、曝光和材质，单独改变对象灯的距离、方向及强度，记录线性区域亮度、阴影覆盖和轮廓分离度。按灯型分别拟合并留出复测。

## 原文、实现与证据入口

|原位文件|主题|定位|
|---|---|---|
|[model-lighting.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-lighting.js)|预览光源、阴影与着色|L6 gameStyle · L14 styleList|
|[PreviewLighting.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/PreviewLighting.cs)|预览光源、阴影与着色|L5 PreviewPlayer · L15 ReleaseSun|
|[scene_environment.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_environment.go)|场景环境、镜头及光源|L8 sceneObjectStream · L34 emptySceneEnvironment|
|[verified.json](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/verified.json)|双入口验证或回归证据|fields: registrySession, catalog, typeConflicts, exeSHA256, tests|
|[models.csv](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/models.csv)|Timeline 轨道、模型及场景样本统计|77 rows · owner, model, registered_count, tracks, keys, enabled, character|
|[双接口与整场景开发.md](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E4%B8%8E%E6%95%B4%E5%9C%BA%E6%99%AF%E5%BC%80%E5%8F%91.md)|场景工具与双入口调用约定|怎么用 · 已实现的共同工具|

## 跨领域关联

- [00 空间数学](../00_spatial_math/README.md)　灯位变换
- [03 摄影机与构图](../03_camera_cinematography/README.md)　画面区域
- [05 色彩与风格](../05_color_science/README.md)　亮度与曝光
- [06 材质与环境](../06_material_rendering/README.md)　表面响应

## 本类归档

主类 4 项，交叉收录 76 项。按逐文件索引中的 04_lighting_optics 查询两类记录。

<details>
<summary>预览光源、阴影与着色 · 4 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/frontend/model-lighting.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-lighting.js)　SRC-73972953FA0E
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/PreviewLighting.cginc](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/PreviewLighting.cginc)　SRC-63A644524F8C
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/RelightCaster.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/RelightCaster.shader)　SRC-30FA8B693E68
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/PreviewLighting.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/PreviewLighting.cs)　SRC-519D69903FE8

</details>

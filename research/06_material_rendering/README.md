# 06 材质与环境

[研究索引](../_catalog/research_index.md) · [缺口清单](../_catalog/gaps.md) · [规划 v0.1](../_catalog/README_plan_v0.1.md) · [逐文件索引](../_catalog/index.jsonl)

**ME 属性怎样可靠地指向特定物体的某一材质？**

同名道具的独立 ME Cutoff 写入、读回和恢复通过。

## 已有证据与适用范围

13 张卡共 120 条 ME 轨、411 键。注册 12 种，实卡可见 108 条浮点、11 条颜色、1 条开关。历史草稿覆盖 S01 floatProperty、S17 colorProperty、S20 targetEnabled。[材质对照](../../experiments/timeline_readback/联合采集/material/summary.json) 对一个实例写入 0.625，再恢复 0.5，旁观实例读数稳定。

## 术语、公式与假设

归档整理以 k=(对象,路径,渲染器,材质槽,属性,类型) 表示定位键。连续属性差 Δx=x回读−x目标 仅适用于相同类型和量纲，布尔与枚举按相等判定。规划 §5.3、§5.5 描述表面反射及材质参数。具体范围和单位以实际 shader 为准。

## 语义映射建议

“减弱反光”需先查具体着色器、可用属性和光照环境，再定义局部高光检验目标。保留原始属性名和路径。

## 尚待核实

尚缺同名材质、多槽实例、材质共享、纹理、环境光、属性持久化和重载的控制对照。

## 下一次验证建议

选一个已知浮点槽及一份同名干扰实例，记录变更前、回读、恢复和重载值，核对非目标槽以及依赖贴图。

## 原文、实现与证据入口

<details>
<summary>常驻工作室与联合采集 · 2 项</summary>

- [ME 同名材质实例对照探针](../../experiments/timeline_readback/MaterialProbe.cs)　SRC-CA0DB9ED1F59
- [ME 同名材质实例对照原始事件](../../experiments/timeline_readback/联合采集/material/observations.jsonl)　SRC-992CEF4FF236

</details>

|原位文件|主题|定位|
|---|---|---|
|[me-evidence.txt](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/me-evidence.txt)|ME 材质属性与轨道接口|203 lines|
|[kkai_draft.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_draft.go)|对象绑定检查与 XML 草稿|L14 kkEdit · L20 kkProposal|
|[verified.json](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/verified.json)|双入口验证或回归证据|fields: registrySession, catalog, typeConflicts, exeSHA256, tests|
|[model_material.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_material.go)|材质、贴图、外观或着色通道|L15 modelEdit · L28 modelTexture|
|[model_material_write.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_material_write.go)|材质、贴图、外观或着色通道|L17 MaterialPNG · L25 ModelChooseMaterialPNG|
|[model-material-editor.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-material-editor.js)|材质、贴图、外观或着色通道|L19 shaderChoices · L21 add|
|[MaterialDrafts.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/MaterialDrafts.cs)|材质、贴图、外观或着色通道|L6 Actor · L49 ClearDrafts|

## 跨领域关联

- [04 灯光与光影](../04_lighting_optics/README.md)　光照与反射
- [05 色彩与风格](../05_color_science/README.md)　基础色及贴图编码
- [11 标准与引擎](../11_standards_engines/README.md)　ME 与场景绑定
- [13 实验与评估](../13_evaluation/README.md)　非目标槽回归

## 本类归档

主类 54 项，交叉收录 81 项。按逐文件索引中的 06_material_rendering 查询两类记录。

<details>
<summary>ME 材质属性与轨道接口 · 2 项</summary>

- [OnionProtocol-Keyframe-beta-/双接口研究/me-evidence.txt](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/me-evidence.txt)　SRC-A8F694D215EC
- [OnionProtocol-Keyframe-beta-/双接口研究/me.ps1](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/me.ps1)　SRC-2A28C79D5CAA

</details>

<details>
<summary>材质、贴图、外观或着色通道 · 测试源码 · 7 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_background_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_background_test.go)　SRC-1F7E71160BC4
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_material_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_material_test.go)　SRC-A2654C169350
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_material_uv_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_material_uv_test.go)　SRC-B10F8418A023
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_material_write_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_material_write_test.go)　SRC-566AA4F6B1D9
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_ppcam_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_ppcam_test.go)　SRC-BEE23CBD6063
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_skin_preview_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_skin_preview_test.go)　SRC-693A8F0CFC0E
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_wardrobe_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_wardrobe_test.go)　SRC-8AB918317C09

</details>

<details>
<summary>材质、贴图、外观或着色通道 · 43 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/frontend/editor-texture.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/editor-texture.js)　SRC-AED1B8AACDD9
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-background.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-background.js)　SRC-845A5A990454
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-material-dialogs.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-material-dialogs.js)　SRC-BB684EE4406D
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-material-editor.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-material-editor.js)　SRC-747CDE95D748
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-material-session.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-material-session.js)　SRC-C15FB4A9E04F
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-materials.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-materials.js)　SRC-E95E43045AFD
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-mod-shaders.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-mod-shaders.js)　SRC-8B9C5E1EBA59
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-shader-profiles.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-shader-profiles.js)　SRC-0D595766BA3E
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-shading.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-shading.js)　SRC-F7427927AB03
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-skin.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-skin.js)　SRC-A9EAC368AF75
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-slot-material.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-slot-material.js)　SRC-7F5462E92396
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-surface.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-surface.js)　SRC-3CC1D3254A02
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-unity-material.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-unity-material.js)　SRC-7CE10414C0A3
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-unity-textures.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-unity-textures.js)　SRC-898AF4CCF58F
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-uv.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-uv.js)　SRC-899F8248471F
- [OnionProtocol-Keyframe-beta-(src)/frontend/tests/model_uv.py](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/tests/model_uv.py)　SRC-B3AC15150DA8
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_assembly_material.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_assembly_material.go)　SRC-ACBF631A8CDC
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_background.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_background.go)　SRC-A55D5C9C95FA
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_material.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_material.go)　SRC-C45F62058C63
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_material_write.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_material_write.go)　SRC-F4151FD3E58E
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_ppcam.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_ppcam.go)　SRC-4944891542D4
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_skin_preview.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_skin_preview.go)　SRC-A6635A3C77FF
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_texture_scale.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_texture_scale.go)　SRC-7FF0A444FD89
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_wardrobe.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_wardrobe.go)　SRC-7B4C6744F783
- [OnionProtocol-Keyframe-beta-(src)/resources/readme/onionprotocol-v3-material-editor.png](../../OnionProtocol-Keyframe-beta-%28src%29/resources/readme/onionprotocol-v3-material-editor.png)　SRC-FA79F237FF37
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/AlignedToon.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/AlignedToon.shader)　SRC-65AF5340CDDD
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/AzNormal.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/AzNormal.shader)　SRC-6BE64C612C7D
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/ClothDye.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/ClothDye.shader)　SRC-ECF4882CE438
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/DisplaySurface.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/DisplaySurface.shader)　SRC-C541E9FD1E93
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/FaceEdge.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/FaceEdge.shader)　SRC-FD8F6427034B
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/PortraitMix.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/PortraitMix.shader)　SRC-75946004A13E
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/PreviewToon.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/PreviewToon.shader)　SRC-AE340BD99FB5
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/SkinFinish.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/SkinFinish.shader)　SRC-EA9648268FE8
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/SurfaceDepth.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/SurfaceDepth.shader)　SRC-486085A686EF
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/AzMaterial.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/AzMaterial.cs)　SRC-F3C948D0154A
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/AzShaders.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/AzShaders.cs)　SRC-9060B31CC055
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/MaterialDrafts.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/MaterialDrafts.cs)　SRC-7CEF68457D6A
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/NativeWardrobe.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/NativeWardrobe.cs)　SRC-44573D87C1AF
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/RecoveredSurface.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/RecoveredSurface.cs)　SRC-C4B5F53D2395
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/SharedSurface.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/SharedSurface.cs)　SRC-59667E3F3C83
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/SkinFinish.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/SkinFinish.cs)　SRC-69BC8B388C4E
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/WardrobeShaders.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/WardrobeShaders.cs)　SRC-E3BD57536ACF
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/character_core/materials.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/character_core/materials.py)　SRC-8282BA500E0A

</details>

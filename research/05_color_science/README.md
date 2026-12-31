# 05 色彩与风格

[研究索引](../_catalog/research_index.md) · [缺口清单](../_catalog/gaps.md) · [规划 v0.1](../_catalog/README_plan_v0.1.md) · [逐文件索引](../_catalog/index.jsonl)

**预览器与工作室怎样对齐颜色、曝光及显示变换？**

框架已有色域与后处理代码，跨端色彩未经标定。

## 已有证据与适用范围

model-environment.js 包含 sRGB 与 Display P3 画布选择。model-postfx.js 涉及曝光、白平衡及色调处理。model_grade.go 读取部分 RGB24 查找表布局。现有材料支持静态代码定位。

## 术语、公式与假设

规划 §5.5 的理想线性曝光倍率为 2^EV，EV 为曝光档差，RGB 数值须注明色域、编码与范围。显示映射或剪切之后不能直接据此反推线性亮度。预览 shader 中的同名变量按各自代码解释。

## 语义映射建议

把“更暖、更柔和”拆为白平衡、色调关系及对比度偏好，保留作者参考图、显示环境和容许范围。

## 尚待核实

缺输入纹理编码、线性工作空间、显示输出、LUT 输入输出与游戏截图的一致性基准。未找到本地 ACES 或 CIE 专门资料。

## 下一次验证建议

用中性灰、色块和亮度阶梯逐级记录原始值与显示值，先检查中性轴、剪切和往返，再固定白点与色差定义做双端比较。

## 原文、实现与证据入口

|原位文件|主题|定位|
|---|---|---|
|[model-environment.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-environment.js)|预览色域、合成或后处理|L4 previewGamut · L22 environment|
|[model-postfx.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-postfx.js)|预览色域、合成或后处理|L7 main · L28 main|
|[model-unity-frame.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-unity-frame.js)|预览色域、合成或后处理|L4 unityEffects · L12 unpackUnityFrame|
|[model-shading.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-shading.js)|材质、贴图、外观或着色通道|L13 eyePass · L23 linearPng|
|[model_grade.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_grade.go)|预览色域、合成或后处理|L14 modelGrade|
|[model_grade_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_grade_test.go)|预览色域、合成或后处理 · 测试源码|L10 TestModelLocalGrade|

## 跨领域关联

- [04 灯光与光影](../04_lighting_optics/README.md)　照明输入
- [06 材质与环境](../06_material_rendering/README.md)　纹理和着色
- [12 叙事与艺术](../12_narrative_art/README.md)　风格偏好
- [13 实验与评估](../13_evaluation/README.md)　色差和盲评

## 本类归档

主类 10 项，交叉收录 19 项。按逐文件索引中的 05_color_science 查询两类记录。

<details>
<summary>预览色域、合成或后处理 · 测试源码 · 1 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_grade_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_grade_test.go)　SRC-867D951A4FA7

</details>

<details>
<summary>预览色域、合成或后处理 · 9 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/frontend/model-environment.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-environment.js)　SRC-4AEB4324DEE5
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-postfx.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-postfx.js)　SRC-4C313AF7EAAA
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-unity-frame.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-unity-frame.js)　SRC-E5B4EF760ACC
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_grade.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_grade.go)　SRC-ECDAEB38BCD4
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/PreviewBloom.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/PreviewBloom.shader)　SRC-C68D57FC6B37
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/TopPalette.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/TopPalette.shader)　SRC-42D4C34A3A33
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/UnityComposite.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/UnityComposite.shader)　SRC-3577307F04D7
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/BloomOutput.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/BloomOutput.cs)　SRC-95E318FA5805
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/UnityComposite.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/UnityComposite.cs)　SRC-9DDE17561A82

</details>

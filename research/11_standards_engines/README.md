# 11 标准与引擎

[研究索引](../_catalog/research_index.md) · [缺口清单](../_catalog/gaps.md) · [规划 v0.1](../_catalog/README_plan_v0.1.md) · [逐文件索引](../_catalog/index.jsonl)

**怎样在场景对象、原生轨道和拟议 Animation IR 之间保持引用有效？**

工作室已支持同进程多任务，已验道具挂灯和缩放补偿。

## 已有证据与适用范围

历史调查 118 张卡中 90 张含轨道，非空 XML 去重 88 份。原生 item* 有 701 轨、11,366 键。现有工具可做同父级道具布局提案与部分位置键草稿。S33 有 16 条对象类型冲突，涵盖灯光 7 条、人物 9 条。[双人物实验](../../experiments/timeline_readback/交接.md) 中，LoadSingle 绑定所选对象，场景 XML 则按字典键排序索引还原。同一份 66 键草稿经实机另存后逐键核对。[常驻工作室](../../experiments/timeline_readback/交接.md#常驻工作室) 实测挂灯随父级变换，程序集身份和选择状态在连续任务中有独立回执。

## 术语、公式与假设

规划 §2–3、§6 的场景 S(t) 由拓扑、骨架、灯、镜头、材质、表情及约束组成。按意图、求解状态及原生数据保留三份记录。时间 s，角度明确 deg 或 rad，长度保留源单位，引用需带版本、会话及父子上下文。

## 语义映射建议

“复制道具摆到身后”需解析人物参考系、父级与原物件，再生成布局目标。真实实例键只能从创建后的对象树回读。

## 尚待核实

已验证同骨架重绑和双人物卡保存重载。对象附挂、继承缩放、Schema 迁移和跨引擎一致性待测。

## 下一次验证建议

复用[双入口差分核对](../../experiments/timeline_readback/交接.md)，插入对象错配、旧会话、禁用组及缺失属性反例。

## 原文、实现与证据入口

<details>
<summary>常驻工作室与联合采集 · 2 项</summary>

- [常驻 CharaStudio 主线程队列](../../experiments/timeline_readback/StudioSession.cs)　SRC-A97AD1C3B3EA
- [合批编译、调度及并行验收](../../experiments/timeline_readback/studio_session.py)　SRC-B86221942DDE

</details>

<details>
<summary>三维与双人物场景卡 · 2 项</summary>

- [工作室原生双人物场景卡](../../experiments/timeline_readback/card/arm-card.png)　SRC-307ED7E626EA
- [两键编辑后另存的工作室场景卡](../../experiments/timeline_readback/draft/edited.png)　SRC-8AC043B21E1C

</details>

|原位文件|主题|定位|
|---|---|---|
|[snapshot.py](../../src/python/kkai/snapshot.py)|结构化快照|L11 rigid · L18 vector|
|[scene_objects.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_objects.go)|场景树对象及角色参数|L13 scenePluginFields · L29 readSceneObjectLabels|
|[scene_timeline.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_timeline.go)|时间轴、动作数据或轨道读写|L16 SceneTimeline · L37 sceneTimelineTrack|
|[scene_environment.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_environment.go)|场景环境、镜头及光源|L8 sceneObjectStream · L34 emptySceneEnvironment|
|[kkai_scene.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_scene.go)|对象绑定检查与 XML 草稿|L14 kkObject · L16 kkControl|
|[kkai_draft.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_draft.go)|对象绑定检查与 XML 草稿|L14 kkEdit · L20 kkProposal|
|[双接口与整场景开发.md](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E4%B8%8E%E6%95%B4%E5%9C%BA%E6%99%AF%E5%BC%80%E5%8F%91.md)|场景工具与双入口调用约定|怎么用 · 已实现的共同工具|
|[LICENSE](../../OnionProtocol-Keyframe-beta-%28src%29/LICENSE)|框架来源、署名及构建依赖|text|

## 跨领域关联

- [00 空间数学](../00_spatial_math/README.md)　坐标和单位
- [02 参数化K帧与时间](../02_keyframes_temporal/README.md)　原生轨道
- [06 材质与环境](../06_material_rendering/README.md)　渲染器绑定
- [10 LLM与智能体](../10_llm_agents/README.md)　双入口能力声明

## 本类归档

主类 247 项，交叉收录 939 项。按逐文件索引中的 11_standards_engines 查询两类记录。

<details>
<summary>动作采样与渲染预览 · 1 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/frontend/model-renderer.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-renderer.js)　SRC-5943CAC8C9D4

</details>

<details>
<summary>场景树对象及角色参数 · 1 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/scene_objects.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_objects.go)　SRC-0AAEF3687E33

</details>

<details>
<summary>场景环境、镜头及光源 · 1 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/scene_environment.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_environment.go)　SRC-01E1B574910F

</details>

<details>
<summary>结构化快照 · 1 项</summary>

- [src/python/kkai/snapshot.py](../../src/python/kkai/snapshot.py)　SRC-104ACD56DE30

</details>

<details>
<summary>读取游戏骨架及碰撞代理 · 1 项</summary>

- [src/python/kkai/game_raw.py](../../src/python/kkai/game_raw.py)　SRC-F94581B668D6

</details>

<details>
<summary>对象绑定检查与 XML 草稿 · 2 项</summary>

- [OnionProtocol-Keyframe-beta-/双接口研究/kkai_draft.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_draft.go)　SRC-627089561D78
- [OnionProtocol-Keyframe-beta-/双接口研究/kkai_scene.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_scene.go)　SRC-5322E441ACB9

</details>

<details>
<summary>运行环境或模块定义 · 2 项</summary>

- [environment.yml](../../environment.yml)　SRC-9EFD195F4E9B
- [src/python/kkai/__init__.py](../../src/python/kkai/__init__.py)　SRC-9AEAC05C0845

</details>

<details>
<summary>初始采集解析与核验 · 3 项</summary>

- [docs/dev005_raw_capture.md](../../docs/dev005_raw_capture.md)　SRC-C4C3C6238A52
- [scripts/inspect_game_capture.py](../../scripts/inspect_game_capture.py)　SRC-8876F612257B
- [scripts/register_dev005_raw.ps1](../../scripts/register_dev005_raw.ps1)　SRC-E8576BE2B6C2

</details>

<details>
<summary>场景对象能力与相对根变换 · 3 项</summary>

- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/scene_capabilities.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/scene_capabilities.json)　SRC-13DA9B2CE4AD
- [GameDate/step4/master_capture/supplement/cleanup.json](../../GameDate/step4/master_capture/supplement/cleanup.json)　SRC-DA4B53B6D572
- [GameDate/step4/master_capture/supplement/observations.json](../../GameDate/step4/master_capture/supplement/observations.json)　SRC-011366A0C736

</details>

<details>
<summary>框架来源、署名及构建依赖 · 5 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/LICENSE](../../OnionProtocol-Keyframe-beta-%28src%29/LICENSE)　SRC-8ECEF7B5E5A8
- [OnionProtocol-Keyframe-beta-(src)/README.md](../../OnionProtocol-Keyframe-beta-%28src%29/README.md)　SRC-50BB9AA6956C
- [OnionProtocol-Keyframe-beta-(src)/go.mod](../../OnionProtocol-Keyframe-beta-%28src%29/go.mod)　SRC-F547D1A61B01
- [OnionProtocol-Keyframe-beta-(src)/go.sum](../../OnionProtocol-Keyframe-beta-%28src%29/go.sum)　SRC-E47B07ABE896
- [OnionProtocol-Keyframe-beta-(src)/resources/licenses/KKSceneTimelineInfo-NOTICE.txt](../../OnionProtocol-Keyframe-beta-%28src%29/resources/licenses/KKSceneTimelineInfo-NOTICE.txt)　SRC-5E6F02A26B55

</details>

<details>
<summary>双接口构建、版本与依赖 · 6 项</summary>

- `OnionProtocol-Keyframe-beta-/双接口研究/OnionProtocol.KKAI.exe`（本地）　SRC-45399215E10B
- [OnionProtocol-Keyframe-beta-/双接口研究/SDK-NOTICES.txt](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/SDK-NOTICES.txt)　SRC-485D94567B07
- [OnionProtocol-Keyframe-beta-/双接口研究/build.ps1](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/build.ps1)　SRC-E569FC003CD0
- [OnionProtocol-Keyframe-beta-/双接口研究/kkai.mod](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai.mod)　SRC-7795C7A7E648
- [OnionProtocol-Keyframe-beta-/双接口研究/kkai.sum](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai.sum)　SRC-DC5CB123576F
- `OnionProtocol-Keyframe-beta-/双接口研究/overlay.json`（本地）　SRC-7DC9A3F8FD93

</details>

<details>
<summary>框架或第三方许可与署名 · 7 项</summary>

- [OnionProtocol-Keyframe-beta-/notices/KKSceneTimelineInfo-NOTICE.txt](../../OnionProtocol-Keyframe-beta-/notices/KKSceneTimelineInfo-NOTICE.txt)　SRC-9D45F23F090F
- [OnionProtocol-Keyframe-beta-/notices/OnionProtocol.txt](../../OnionProtocol-Keyframe-beta-/notices/OnionProtocol.txt)　SRC-E329FD819AD7
- [OnionProtocol-Keyframe-beta-/notices/depth/LICENSE-Depth-Anything.txt](../../OnionProtocol-Keyframe-beta-/notices/depth/LICENSE-Depth-Anything.txt)　SRC-3A245CBE863C
- [OnionProtocol-Keyframe-beta-/notices/depth/LICENSE-ONNXRuntime.txt](../../OnionProtocol-Keyframe-beta-/notices/depth/LICENSE-ONNXRuntime.txt)　SRC-AA995A8CA251
- [OnionProtocol-Keyframe-beta-/notices/depth/ThirdPartyNotices.txt](../../OnionProtocol-Keyframe-beta-/notices/depth/ThirdPartyNotices.txt)　SRC-969674C41831
- [OnionProtocol-Keyframe-beta-/notices/model/LICENSE.txt](../../OnionProtocol-Keyframe-beta-/notices/model/LICENSE.txt)　SRC-8692E35101D8
- [OnionProtocol-Keyframe-beta-/notices/modthumb/LICENSES.txt](../../OnionProtocol-Keyframe-beta-/notices/modthumb/LICENSES.txt)　SRC-4557D013220C

</details>

<details>
<summary>程序集接口、运行时清单或轨道注册 · 7 项</summary>

- [GameDate/motion_bridge_master/api/README.md](../../GameDate/motion_bridge_master/api/README.md)　SRC-619B62C07356
- [GameDate/motion_bridge_master/api/timeline-signatures.txt](../../GameDate/motion_bridge_master/api/timeline-signatures.txt)　SRC-7C1AAED5D871
- [GameDate/motion_bridge_master/evidence/timeline-il.txt](../../GameDate/motion_bridge_master/evidence/timeline-il.txt)　SRC-EF0BEE6669C5
- [GameDate/motion_bridge_master/inventory/installed.json](../../GameDate/motion_bridge_master/inventory/installed.json)　SRC-1FFCCCE3F4AA
- [GameDate/motion_bridge_master/inventory/load_comparison.json](../../GameDate/motion_bridge_master/inventory/load_comparison.json)　SRC-0717047D78D7
- [GameDate/motion_bridge_master/inventory/runtime.json](../../GameDate/motion_bridge_master/inventory/runtime.json)　SRC-AFB3F5C076A4
- [GameDate/motion_bridge_master/inventory/timeline_live_models.json](../../GameDate/motion_bridge_master/inventory/timeline_live_models.json)　SRC-2A6CD599789F

</details>

<details>
<summary>框架兼容性、构建与验证记录 · 16 项</summary>

- [OnionProtocol-Keyframe-beta-/.build-44621fb/arm.log](../../OnionProtocol-Keyframe-beta-/.build-44621fb/arm.log)　SRC-435072E792CB
- [OnionProtocol-Keyframe-beta-/.build-44621fb/build-overlay.json](../../OnionProtocol-Keyframe-beta-/.build-44621fb/build-overlay.json)　SRC-58677906AF7A
- [OnionProtocol-Keyframe-beta-/.build-44621fb/compare-overlay.json](../../OnionProtocol-Keyframe-beta-/.build-44621fb/compare-overlay.json)　SRC-C2B1790C6AF7
- [OnionProtocol-Keyframe-beta-/.build-44621fb/comparison.log](../../OnionProtocol-Keyframe-beta-/.build-44621fb/comparison.log)　SRC-5A3C8C8104F5
- [OnionProtocol-Keyframe-beta-/.build-44621fb/coretests.log](../../OnionProtocol-Keyframe-beta-/.build-44621fb/coretests.log)　SRC-BA8A4B6AD335
- [OnionProtocol-Keyframe-beta-/.build-44621fb/kkai_scene_probe_test.go](../../OnionProtocol-Keyframe-beta-/.build-44621fb/kkai_scene_probe_test.go)　SRC-0A1D828DEF12
- [OnionProtocol-Keyframe-beta-/.build-44621fb/nodetests.log](../../OnionProtocol-Keyframe-beta-/.build-44621fb/nodetests.log)　SRC-AAC5D376AC36
- [OnionProtocol-Keyframe-beta-/.build-44621fb/probe-overlay.json](../../OnionProtocol-Keyframe-beta-/.build-44621fb/probe-overlay.json)　SRC-9CB307780659
- [OnionProtocol-Keyframe-beta-/.build-44621fb/scene_objects_key_first.go](../../OnionProtocol-Keyframe-beta-/.build-44621fb/scene_objects_key_first.go)　SRC-B38460C6D026
- [OnionProtocol-Keyframe-beta-/.build-44621fb/scenetests.log](../../OnionProtocol-Keyframe-beta-/.build-44621fb/scenetests.log)　SRC-DA66E4880B98
- [OnionProtocol-Keyframe-beta-/.build-44621fb/schema.log](../../OnionProtocol-Keyframe-beta-/.build-44621fb/schema.log)　SRC-2CE636B5BE20
- [OnionProtocol-Keyframe-beta-/KKAI-框架复用评估.md](../../OnionProtocol-Keyframe-beta-/KKAI-%E6%A1%86%E6%9E%B6%E5%A4%8D%E7%94%A8%E8%AF%84%E4%BC%B0.md)　SRC-017F271256D2
- [OnionProtocol-Keyframe-beta-/KKAI-项目接续.md](../../OnionProtocol-Keyframe-beta-/KKAI-%E9%A1%B9%E7%9B%AE%E6%8E%A5%E7%BB%AD.md)　SRC-B7CD692E1739
- `OnionProtocol-Keyframe-beta-/OnionProtocol.V3.exe`（本地）　SRC-4D359168044A
- `OnionProtocol-Keyframe-beta-/验证/OnionProtocol.SceneCheck.exe`（本地）　SRC-1D44BFECEE40
- [OnionProtocol-Keyframe-beta-/验证/scene-key-first.patch](../../OnionProtocol-Keyframe-beta-/%E9%AA%8C%E8%AF%81/scene-key-first.patch)　SRC-7D7A7E649C67

</details>

<details>
<summary>采集实现、发布及程序集接口 · 22 项</summary>

- [GameDate/step1/collector/Build-Capture.ps1](../../GameDate/step1/collector/Build-Capture.ps1)　SRC-23504DABEA5E
- [GameDate/step1/collector/Inspect-LocalAssemblies.ps1](../../GameDate/step1/collector/Inspect-LocalAssemblies.ps1)　SRC-CCED31DA3A79
- [GameDate/step1/collector/KkaiReadOnlyCapture.cs](../../GameDate/step1/collector/KkaiReadOnlyCapture.cs)　SRC-96C066633BD2
- [GameDate/step1/collector/README.md](../../GameDate/step1/collector/README.md)　SRC-CB096D9A7C09
- [GameDate/step1/collector/validate_capture.py](../../GameDate/step1/collector/validate_capture.py)　SRC-38B139923163
- [GameDate/step1/evidence/local-api.txt](../../GameDate/step1/evidence/local-api.txt)　SRC-9E927D628D7D
- [GameDate/step2/calibration/collector/Build-Calibration.ps1](../../GameDate/step2/calibration/collector/Build-Calibration.ps1)　SRC-CE3C6B0F7E26
- [GameDate/step2/calibration/collector/KkaiCalibrationCapture.cs](../../GameDate/step2/calibration/collector/KkaiCalibrationCapture.cs)　SRC-8EF8476CE332
- [GameDate/step2/calibration/collector/KkaiControlledCalibration.cs](../../GameDate/step2/calibration/collector/KkaiControlledCalibration.cs)　SRC-5EA30EA8391F
- [GameDate/step2/calibration/collector/README.md](../../GameDate/step2/calibration/collector/README.md)　SRC-DED762A622B8
- [GameDate/step2/calibration/collector/publish_baselines.py](../../GameDate/step2/calibration/collector/publish_baselines.py)　SRC-683E9BCF51A5
- [GameDate/step2/calibration/collector/publish_controlled.py](../../GameDate/step2/calibration/collector/publish_controlled.py)　SRC-42C089A43D7A
- [GameDate/step3/calibration_next/collector/Build-Next.ps1](../../GameDate/step3/calibration_next/collector/Build-Next.ps1)　SRC-286AA2A00AE2
- [GameDate/step3/calibration_next/collector/Inspect-Controls.ps1](../../GameDate/step3/calibration_next/collector/Inspect-Controls.ps1)　SRC-68135E103B7A
- [GameDate/step3/calibration_next/collector/KkaiCalibrationNext.cs](../../GameDate/step3/calibration_next/collector/KkaiCalibrationNext.cs)　SRC-FB6030E35D82
- [GameDate/step3/calibration_next/collector/KkaiNextEvidence.cs](../../GameDate/step3/calibration_next/collector/KkaiNextEvidence.cs)　SRC-42CE7C70C597
- [GameDate/step3/calibration_next/collector/README.md](../../GameDate/step3/calibration_next/collector/README.md)　SRC-3259007D720B
- [GameDate/step3/calibration_next/collector/publish_next.py](../../GameDate/step3/calibration_next/collector/publish_next.py)　SRC-14B09547BD60
- [GameDate/step4/master_capture/collector/Build-Master.ps1](../../GameDate/step4/master_capture/collector/Build-Master.ps1)　SRC-B3E9BE36938E
- [GameDate/step4/master_capture/collector/MasterCapture.cs](../../GameDate/step4/master_capture/collector/MasterCapture.cs)　SRC-6F263F880C72
- [GameDate/step4/master_capture/collector/MasterSurface.cs](../../GameDate/step4/master_capture/collector/MasterSurface.cs)　SRC-E64A9ED27167
- [GameDate/step4/master_capture/collector/publish_master.py](../../GameDate/step4/master_capture/collector/publish_master.py)　SRC-8030C329D330

</details>

<details>
<summary>引擎适配、对象解析或预览基础设施 · 测试源码 · 34 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_accessory_prefabs_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_accessory_prefabs_test.go)　SRC-8E802F8326B4
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_assembly_parts_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_assembly_parts_test.go)　SRC-D5EEE74F7541
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_assembly_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_assembly_test.go)　SRC-7368A397592B
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_bundle_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_bundle_test.go)　SRC-0C84708CE703
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_catalog_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_catalog_test.go)　SRC-CDC36252058A
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_compat_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_compat_test.go)　SRC-B47CCA46A8C4
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_diagnostics_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_diagnostics_test.go)　SRC-7547C8712A78
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_edition_windows_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_edition_windows_test.go)　SRC-7954AB7AD4BB
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_embed_windows_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_embed_windows_test.go)　SRC-C101AA8AAC1D
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_graphics_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_graphics_test.go)　SRC-AF21FA66BE34
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_maker_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_maker_test.go)　SRC-7D927C92E252
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_objimport_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_objimport_test.go)　SRC-F39B7AC18312
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_part_library_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_part_library_test.go)　SRC-4E1AB9D49B17
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_player_windows_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_player_windows_test.go)　SRC-EBCBE254D199
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_plugins_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_plugins_test.go)　SRC-ED436A853326
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_preload_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_preload_test.go)　SRC-C795B71C7DE2
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_preview_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_preview_test.go)　SRC-1EAEF078392C
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_pushup_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_pushup_test.go)　SRC-25F1196273BE
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_renderer_split_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_renderer_split_test.go)　SRC-3E60CAFA64AB
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_scene_cache_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_scene_cache_test.go)　SRC-027E680607E0
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_selector_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_selector_test.go)　SRC-FC94CF8F6E58
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_session_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_session_test.go)　SRC-0678A9AC88D2
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_sideloader_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_sideloader_test.go)　SRC-5C165406C950
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_stream_windows_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_stream_windows_test.go)　SRC-4EC0C33D48B5
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_trial_edit_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_trial_edit_test.go)　SRC-1E42AC4EA839
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_unity_catalog_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_unity_catalog_test.go)　SRC-4C72B62BA025
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_unity_plugins_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_unity_plugins_test.go)　SRC-668C1022AC55
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_workspace_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_workspace_test.go)　SRC-93D329C6472F
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/scene_analysis_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_analysis_test.go)　SRC-6203180FE1DA
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/unity_probe_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/unity_probe_test.go)　SRC-8431C32CB69C
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/unity_stream_test.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/unity_stream_test.go)　SRC-9102D66D93DA
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/offline/test_character_core.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/offline/test_character_core.py)　SRC-818EA573FA8D
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/offline/test_preview_chain.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/offline/test_preview_chain.py)　SRC-13ED5CC2A7CF
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/test_embed.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/test_embed.py)　SRC-E3448815F33B

</details>

<details>
<summary>引擎适配、对象解析或预览基础设施 · 131 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/frontend/app.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/app.js)　SRC-E2C11C59C74C
- [OnionProtocol-Keyframe-beta-(src)/frontend/bridge.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/bridge.js)　SRC-53EF5367B03F
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-assembly-media.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-assembly-media.js)　SRC-5BE67B98BF2A
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-assembly-parts.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-assembly-parts.js)　SRC-15B88FDAD380
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-assembly.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-assembly.js)　SRC-47A5B3CF97DA
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-az-profiles.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-az-profiles.js)　SRC-B82B6857727D
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-character.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-character.js)　SRC-E1AC8B896742
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-clothing.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-clothing.js)　SRC-C850983290F2
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-compat.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-compat.js)　SRC-86B2B44B8A37
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-controls.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-controls.js)　SRC-F66B5D81567E
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-diagnostics.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-diagnostics.js)　SRC-ED8AE19C9FF5
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-draw-state.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-draw-state.js)　SRC-0EF9CF79C9E8
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-game-recovery.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-game-recovery.js)　SRC-B6183B84FA0C
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-inspector.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-inspector.js)　SRC-836C516ACDE5
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-object-editor.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-object-editor.js)　SRC-40D01DE2DBAD
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-objimport.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-objimport.js)　SRC-6535C301CF7E
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-part-library.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-part-library.js)　SRC-42344A29719A
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-plugins.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-plugins.js)　SRC-EDA413FCF0AB
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-stock-layers.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-stock-layers.js)　SRC-0A2E6EE85188
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-unity-plugins.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-unity-plugins.js)　SRC-99524C6A7AF0
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-unity.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-unity.js)　SRC-6F23AA7595EE
- [OnionProtocol-Keyframe-beta-(src)/frontend/model.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model.js)　SRC-33DF5AA3ACBC
- [OnionProtocol-Keyframe-beta-(src)/frontend/scene.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/scene.js)　SRC-3EF3095A322A
- [OnionProtocol-Keyframe-beta-(src)/frontend/tests/model_panels.py](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/tests/model_panels.py)　SRC-C8908E7D365E
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/editor_kkex.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/editor_kkex.go)　SRC-964BEF4DDCAB
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/editor_msgpack.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/editor_msgpack.go)　SRC-531F623B8FCC
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/main.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/main.go)　SRC-240C2A5F2927
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/mod_card_dependencies.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/mod_card_dependencies.go)　SRC-99B915695EB0
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/mod_unity_thumbnail.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/mod_unity_thumbnail.go)　SRC-DF5B9DFD789C
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_assembly.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_assembly.go)　SRC-4DC778BEED75
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_assembly_parts.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_assembly_parts.go)　SRC-ACDF2C13B735
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_az.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_az.go)　SRC-5B95B34DDCF4
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_bundle.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_bundle.go)　SRC-06454B357BE1
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_compat.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_compat.go)　SRC-426365104476
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_coordinate_export.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_coordinate_export.go)　SRC-BADC950EEF81
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_coverage.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_coverage.go)　SRC-ADE188DCB18F
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_diagnostics.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_diagnostics.go)　SRC-A2E78A143204
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_edition.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_edition.go)　SRC-052E60C8C164
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_edition_windows.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_edition_windows.go)　SRC-DA963698469D
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_embed_windows.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_embed_windows.go)　SRC-D7F6FB14077B
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_graphics.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_graphics.go)　SRC-E959CFE01637
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_maker.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_maker.go)　SRC-435D704DC550
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_migration.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_migration.go)　SRC-ECD95E37742E
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_mods.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_mods.go)　SRC-C5A8E75BC1B1
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_objimport.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_objimport.go)　SRC-BEFA8EB545E2
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_player_windows.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_player_windows.go)　SRC-4DBE4B7102CF
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_plugins.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_plugins.go)　SRC-6DC078AF419C
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_preload.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_preload.go)　SRC-02F31420AE90
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_preview.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_preview.go)　SRC-93215672277D
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_pushup.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_pushup.go)　SRC-6A9CEEFFAFBE
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_renderer_split.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_renderer_split.go)　SRC-2677E0601C24
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_runtime.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_runtime.go)　SRC-400A64B965B3
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_scene_cache.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_scene_cache.go)　SRC-297C1EE27718
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_selector.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_selector.go)　SRC-0D0B1A8008A2
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_session.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_session.go)　SRC-1A0BC8FE569D
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_sideloader.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_sideloader.go)　SRC-BCFAFD3727D6
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_stream_windows.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_stream_windows.go)　SRC-4291B7D258FC
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_trial_edit.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_trial_edit.go)　SRC-9D2BCF345A7C
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_trial_fit.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_trial_fit.go)　SRC-D552D5A382E8
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_unity_catalog.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_unity_catalog.go)　SRC-DD2572BFC021
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_unity_export.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_unity_export.go)　SRC-A65D4F452ECB
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_unity_plugins.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_unity_plugins.go)　SRC-D8995A8D53ED
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_workspace.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_workspace.go)　SRC-1A690B111D96
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/scene_analysis.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_analysis.go)　SRC-2F6864886585
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/scene_clues.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_clues.go)　SRC-DCD7C2796564
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/scene_native.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_native.go)　SRC-21186D1C5CB4
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/scene_portrait.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_portrait.go)　SRC-7C8967D6AB12
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/scene_ui.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_ui.go)　SRC-19E5C739884F
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/scene_view.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_view.go)　SRC-33876CC02F78
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/share_scene.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/share_scene.go)　SRC-9045CB550133
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/unity_extensions.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/unity_extensions.go)　SRC-96EAED98597B
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/unity_inventory.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/unity_inventory.go)　SRC-82958EF0B41A
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/unity_probe.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/unity_probe.go)　SRC-EE191055753F
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/unity_stream.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/unity_stream.go)　SRC-FE6FDDE0749C
- [OnionProtocol-Keyframe-beta-(src)/main.go](../../OnionProtocol-Keyframe-beta-%28src%29/main.go)　SRC-826CB56CBA47
- [OnionProtocol-Keyframe-beta-(src)/resources/plugin_environment_overrides.json](../../OnionProtocol-Keyframe-beta-%28src%29/resources/plugin_environment_overrides.json)　SRC-63634B8BD026
- [OnionProtocol-Keyframe-beta-(src)/resources/readme/onionprotocol-v3-card-browser.png](../../OnionProtocol-Keyframe-beta-%28src%29/resources/readme/onionprotocol-v3-card-browser.png)　SRC-8A34EC8D9197
- [OnionProtocol-Keyframe-beta-(src)/resources/readme/onionprotocol-v3-card-details.png](../../OnionProtocol-Keyframe-beta-%28src%29/resources/readme/onionprotocol-v3-card-details.png)　SRC-54EB57348AEC
- [OnionProtocol-Keyframe-beta-(src)/resources/readme/onionprotocol-v3-card-editor.png](../../OnionProtocol-Keyframe-beta-%28src%29/resources/readme/onionprotocol-v3-card-editor.png)　SRC-C594C15D2EE7
- [OnionProtocol-Keyframe-beta-(src)/resources/readme/onionprotocol-v3-mod-library.png](../../OnionProtocol-Keyframe-beta-%28src%29/resources/readme/onionprotocol-v3-mod-library.png)　SRC-CB4489E2F421
- [OnionProtocol-Keyframe-beta-(src)/resources/readme/onionprotocol-v3-outfit-preview.png](../../OnionProtocol-Keyframe-beta-%28src%29/resources/readme/onionprotocol-v3-outfit-preview.png)　SRC-85B2732B2A45
- [OnionProtocol-Keyframe-beta-(src)/resources/readme/onionprotocol-v3-scene-characters.png](../../OnionProtocol-Keyframe-beta-%28src%29/resources/readme/onionprotocol-v3-scene-characters.png)　SRC-80C576F1327C
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/CHAINLOADER.md](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/CHAINLOADER.md)　SRC-AD68A92129B1
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Editor/PreviewBuild.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Editor/PreviewBuild.cs)　SRC-C7E24C6F6828
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/BepInEx-LICENSE.txt](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/BepInEx-LICENSE.txt)　SRC-6A24B012E80A
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/LegacyImageCalls.json](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/LegacyImageCalls.json)　SRC-14C3B37690FB
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/NativeCoverage.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/NativeCoverage.shader)　SRC-B7BCBEA3073F
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/PluginPins.json](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/PluginPins.json)　SRC-C2F05FE16448
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/RendererPick.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/RendererPick.shader)　SRC-2D6CA8EF31A6
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Resources/SelectionOutline.cginc](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/SelectionOutline.cginc)　SRC-B4AD5B99159E
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/Actor.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/Actor.cs)　SRC-92F580ADAC01
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/AzDrafts.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/AzDrafts.cs)　SRC-39FF0826D9E5
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/AzPackages.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/AzPackages.cs)　SRC-2A688C09368E
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/CardDigest.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/CardDigest.cs)　SRC-E1E5F21B2CAE
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/CharacterEvents.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/CharacterEvents.cs)　SRC-DF32A85F74F1
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/CharacterRuntime.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/CharacterRuntime.cs)　SRC-38031D10A2D3
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/JacketLab.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/JacketLab.cs)　SRC-A17F8503A2E7
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/LegacyImageCalls.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/LegacyImageCalls.cs)　SRC-8CA3F63E1F38
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/LocalPlugins.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/LocalPlugins.cs)　SRC-20EC054BF25B
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/NativeBody.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/NativeBody.cs)　SRC-747AAAA2DA53
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/NativeHair.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/NativeHair.cs)　SRC-03CB8F500F41
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/NativePortrait.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/NativePortrait.cs)　SRC-FDD25B90EE4B
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/PluginLab.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/PluginLab.cs)　SRC-BEB282419D83
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/PluginTrust.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/PluginTrust.cs)　SRC-06D67F8343F3
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/PreviewChainloader.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/PreviewChainloader.cs)　SRC-E59E123836CB
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/PreviewPlayer.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/PreviewPlayer.cs)　SRC-DA27995DEBE9
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/RenderStatus.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/RenderStatus.cs)　SRC-DF8FCE68D64B
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/RendererPick.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/RendererPick.cs)　SRC-D58A34524548
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/SavedPluginRecords.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/SavedPluginRecords.cs)　SRC-C3642A7D1CCE
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/TopRecovery.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/TopRecovery.cs)　SRC-ACB3260E5324
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Packages/manifest.json](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Packages/manifest.json)　SRC-B15E0ED3640B
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Packages/packages-lock.json](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Packages/packages-lock.json)　SRC-A928EFA50917
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/ProjectSettings/ProjectVersion.txt](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/ProjectSettings/ProjectVersion.txt)　SRC-D6A2002349AA
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/ProjectSettings/SceneTemplateSettings.json](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/ProjectSettings/SceneTemplateSettings.json)　SRC-74DE7EE926B3
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/build-core-release.ps1](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/build-core-release.ps1)　SRC-4CFDD730C773
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/build.ps1](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/build.ps1)　SRC-72AC14062CD5
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/character_core/__init__.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/character_core/__init__.py)　SRC-E9A685F1C266
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/character_core/assets.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/character_core/assets.py)　SRC-D72146845B7A
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/character_core/attrs_cache.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/character_core/attrs_cache.py)　SRC-943CE6CBCFC2
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/character_core/passes.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/character_core/passes.py)　SRC-6A10B6D688DE
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/character_core/reader.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/character_core/reader.py)　SRC-3A78FBE3FDD4
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/character_core/requirements.txt](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/character_core/requirements.txt)　SRC-B1F1249AC72A
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/offline/LiveRigProbe.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/offline/LiveRigProbe.cs)　SRC-A9A36DE2F912
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/offline/PREVIEW.zh-CN.txt](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/offline/PREVIEW.zh-CN.txt)　SRC-2BB3ED91C0B3
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/offline/core_audit.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/offline/core_audit.py)　SRC-E8522E762FAB
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/offline/index_image_calls.ps1](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/offline/index_image_calls.ps1)　SRC-9BE114AA44B7
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/offline/preview_plugin_matrix.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/offline/preview_plugin_matrix.py)　SRC-B460451FD3E4
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/offline/review_package.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/offline/review_package.py)　SRC-921B64640A81
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/offline/runtime_probe.mjs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/offline/runtime_probe.mjs)　SRC-F90321C0BF9A
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/prepare.mjs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/prepare.mjs)　SRC-FF92D2F66457
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/stage_runtime.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/stage_runtime.py)　SRC-90DD4768BA55

</details>

# 08 物理与交互

[研究索引](../_catalog/research_index.md) · [缺口清单](../_catalog/gaps.md) · [规划 v0.1](../_catalog/README_plan_v0.1.md) · [逐文件索引](../_catalog/index.jsonl)

**代理碰撞、接触和足部支撑如何分别验收？**

静态几何及离线运动有结果，真实接触仍待验证。

## 已有证据与适用范围

原稿 §2.7、EXP-007 研究胶囊间隙与支撑。综合采集登记 60 个碰撞组件，另有 10 个几何测试工况和 60 个手部射线命中。Motion V0.2 日志含合成碰撞及足锁修正结果。OBS-KK-001 保留用户截图和 J694 说明。

## 术语、公式与假设

两胶囊轴线最短距离为 d，间隙 g=d−r₁−r₂。长度用本模型的 m 或 U。g<0 表示代理重叠，静态支撑用质量加权重心投影和接触凸包比较，适用水平支撑面及准静态假设。

## 语义映射建议

“手碰到桌面”和“手压住桌面”分别要求距离证据及受力条件。“脚固定”可用接触窗口内同一足底点的水平漂移量。

## 尚待核实

真实皮肤与代理误差、J694 关联、足底平面、质量、摩擦、动态平衡和服装头发物理待核。动态骨登记仅证明组件关系。

## 下一次验证建议

对真实接触补充独立表面标注，分开报告代理间隙、皮肤距离、误报率与滑移，覆盖缩放和不同体型。保留同一时间窗内的骨点与代理读回。

## 原文、实现与证据入口

|原位文件|主题|定位|
|---|---|---|
|[07_spatial_geometry_constraints.md](../knowledge/07_spatial_geometry_constraints.md)|间隙、接触与静态支撑|原稿 §2.7 · 资料|
|[koikatu_collider_interface.md](../../interfaces/koikatu_collider_interface.md)|OBS-KK-001 碰撞代理观测与字段设计|OBS-KK-001：2026-11-29 用户实机观察 · 待读取的数据（接口设计，不是已发现的游戏 API）|
|[koikatu_collider_observation.png](../../interfaces/koikatu_collider_observation.png)|OBS-KK-001 碰撞代理观测与字段设计|951×768 RGB|
|[collision.py](../../src/python/kkai/collision.py)|胶囊间隙与退化处理|L5 closest_point · L11 segment_distance|
|[exp007_report.md](../../experiments/exp007_report.md)|EXP-007 · 间隙、接触与静态支撑|markdown|
|[probe_results.json](../../GameDate/step4/master_capture/geometry/probe_results.json)|碰撞组件、几何探针或消费者关联|fields: units, rows|
|[collider_evidence.json](../../GameDate/motion_bridge_master/geometry/collider_evidence.json)|碰撞组件、几何探针或消费者关联|fields: session, baseline, registry, counts, runtime_motion_probe, runtime_motion_probe_reason, metres_per_unity_unit, j694_association|
|[motion_v02_result.txt](../../experiments/motion_v02_result.txt)|运动求解、时间轴与结果|3 lines|

## 跨领域关联

- [01 骨骼运动学](../01_skeleton_kinematics/README.md)　约束姿态
- [02 参数化K帧与时间](../02_keyframes_temporal/README.md)　持续接触
- [09 约束与优化](../09_constraints_optimization/README.md)　间隙约束与软目标
- [13 实验与评估](../13_evaluation/README.md)　独立标注

## 本类归档

主类 147 项，交叉收录 577 项。按逐文件索引中的 08_physics_interaction 查询两类记录。

<details>
<summary>胶囊间隙与退化处理 · 1 项</summary>

- [src/python/kkai/collision.py](../../src/python/kkai/collision.py)　SRC-EB08ECA4CBD0

</details>

<details>
<summary>间隙、接触与静态支撑 · 1 项</summary>

- [research/knowledge/07_spatial_geometry_constraints.md](../knowledge/07_spatial_geometry_constraints.md)　SRC-F15A5056CF31

</details>

<details>
<summary>OBS-KK-001 碰撞代理观测与字段设计 · 3 项</summary>

- [interfaces/README.md](../../interfaces/README.md)　SRC-4C4058085485
- [interfaces/koikatu_collider_interface.md](../../interfaces/koikatu_collider_interface.md)　SRC-E978D4BAAEA8
- [interfaces/koikatu_collider_observation.png](../../interfaces/koikatu_collider_observation.png)　SRC-2D92D77C1271

</details>

<details>
<summary>物理组件及动态骨预览 · 6 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/frontend/model-physics.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-physics.js)　SRC-BD01EC1FA5E2
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-softbody.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-softbody.js)　SRC-44C329754484
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_accessory_physics.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_accessory_physics.go)　SRC-4A21CCFDD019
- [OnionProtocol-Keyframe-beta-(src)/internal/desktop/model_dbde.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/model_dbde.go)　SRC-FD77303A780A
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/UnityPreview/Assets/Runtime/PhysicsPlugins.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/PhysicsPlugins.cs)　SRC-79735C2D1A2B
- [OnionProtocol-Keyframe-beta-(src)/tools/unity_preview/character_core/dynamics.py](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/character_core/dynamics.py)　SRC-CDC3E29EDFED

</details>

<details>
<summary>运动过程的代理碰撞或足部锁定 · 6 项</summary>

- [data/processed/motion_v02/collision.html](../../data/processed/motion_v02/collision.html)　SRC-7853B898A5BC
- [data/processed/motion_v02/collision_3d.png](../../data/processed/motion_v02/collision_3d.png)　SRC-A6A345D8FDC5
- [data/processed/motion_v02/collision_motion.json](../../data/processed/motion_v02/collision_motion.json)　SRC-8050C925BD3C
- [data/processed/motion_v02/foot_lock.html](../../data/processed/motion_v02/foot_lock.html)　SRC-76925AB5CAD5
- [data/processed/motion_v02/foot_lock_3d.png](../../data/processed/motion_v02/foot_lock_3d.png)　SRC-F0CFF12A3626
- [data/processed/motion_v02/foot_lock_motion.json](../../data/processed/motion_v02/foot_lock_motion.json)　SRC-CD9B6426B43B

</details>

<details>
<summary>EXP-007 · 间隙、接触与静态支撑 · 12 项</summary>

- [experiments/exp007_report.md](../../experiments/exp007_report.md)　SRC-1C3F2406F306
- [experiments/exp007_result.txt](../../experiments/exp007_result.txt)　SRC-053A18663598
- [experiments/exp007_spatial_constraints.py](../../experiments/exp007_spatial_constraints.py)　SRC-7E0E102C1E36
- [experiments/figures/exp007/A_collision.html](../../experiments/figures/exp007/A_collision.html)　SRC-2CFAFA61A5F6
- [experiments/figures/exp007/A_collision_3d.png](../../experiments/figures/exp007/A_collision_3d.png)　SRC-4072CAFE2B96
- [experiments/figures/exp007/B_filtered.html](../../experiments/figures/exp007/B_filtered.html)　SRC-B67E2D7CEFCD
- [experiments/figures/exp007/B_filtered_3d.png](../../experiments/figures/exp007/B_filtered_3d.png)　SRC-8D7CF3C0CBAD
- [experiments/figures/exp007/C_contact.html](../../experiments/figures/exp007/C_contact.html)　SRC-AB4CDD65B193
- [experiments/figures/exp007/C_contact_3d.png](../../experiments/figures/exp007/C_contact_3d.png)　SRC-E3DCF6921753
- [experiments/figures/exp007/D_support.html](../../experiments/figures/exp007/D_support.html)　SRC-C449391286A2
- [experiments/figures/exp007/D_support_3d.png](../../experiments/figures/exp007/D_support_3d.png)　SRC-2CC7885FE6FB
- [experiments/figures/exp007/results.json](../../experiments/figures/exp007/results.json)　SRC-9E55DA997500

</details>

<details>
<summary>碰撞组件、几何探针或消费者关联 · 118 项</summary>

- [GameDate/motion_bridge_master/capture/sessions/7ed246f061b94e33908ab00bff686b1e/colliders.json](../../GameDate/motion_bridge_master/capture/sessions/7ed246f061b94e33908ab00bff686b1e/colliders.json)　SRC-0DEF34C1051F
- [GameDate/motion_bridge_master/evidence/attempt-01/capture/sessions/0120b910f6ee4d2fa37b76c38ea06409/colliders.json](../../GameDate/motion_bridge_master/evidence/attempt-01/capture/sessions/0120b910f6ee4d2fa37b76c38ea06409/colliders.json)　SRC-467E55BBD8B0
- [GameDate/motion_bridge_master/evidence/attempt-02/capture/sessions/9d79877b7e854a22aa628adf06c60347/colliders.json](../../GameDate/motion_bridge_master/evidence/attempt-02/capture/sessions/9d79877b7e854a22aa628adf06c60347/colliders.json)　SRC-9F8D908146E6
- [GameDate/motion_bridge_master/geometry/collider_evidence.json](../../GameDate/motion_bridge_master/geometry/collider_evidence.json)　SRC-8C1229AB6A56
- [GameDate/step1/colliders.json](../../GameDate/step1/colliders.json)　SRC-453A75B9A5E3
- [GameDate/step2/calibration/colliders.json](../../GameDate/step2/calibration/colliders.json)　SRC-C50E7BFABC4F
- [GameDate/step3/calibration_next/colliders.json](../../GameDate/step3/calibration_next/colliders.json)　SRC-2DDDC102A69D
- [GameDate/step3/calibration_next/evidence/geometry_probe.json](../../GameDate/step3/calibration_next/evidence/geometry_probe.json)　SRC-D89BFA819EBD
- [GameDate/step4/master_capture/geometry/collider_rules.json](../../GameDate/step4/master_capture/geometry/collider_rules.json)　SRC-6949FBFAD13B
- [GameDate/step4/master_capture/geometry/consumer_mapping.json](../../GameDate/step4/master_capture/geometry/consumer_mapping.json)　SRC-800AF1370909
- [GameDate/step4/master_capture/geometry/probe_results.json](../../GameDate/step4/master_capture/geometry/probe_results.json)　SRC-87FCA7556A5D
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/colliders.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/colliders.json)　SRC-CACFA1283511
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/geometry_cleanup.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/geometry_cleanup.json)　SRC-BEC74023101B
- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/geometry_probe.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/geometry_probe.json)　SRC-C39031719346
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/baseline/colliders.json`（本地）　SRC-21C017E6A015
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/baseline_repeat/colliders.json`（本地）　SRC-631B77EFD3D4
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/final_restored/colliders.json`（本地）　SRC-11AB18FC057B
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_disabled_restored/colliders.json`（本地）　SRC-77ACCE063422
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_off_right_elbow_z_pos/colliders.json`（本地）　SRC-4C6A592AA07D
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_arm_enabled/colliders.json`（本地）　SRC-F695ACBB37B7
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_x_neg/colliders.json`（本地）　SRC-F01358D9E5C0
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_x_pos/colliders.json`（本地）　SRC-C25CB6C63BD2
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_xy/colliders.json`（本地）　SRC-32945897CC60
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_y_neg/colliders.json`（本地）　SRC-E183EA2BD200
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_y_pos/colliders.json`（本地）　SRC-9202E75FF86B
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_z_neg/colliders.json`（本地）　SRC-77746E1D618E
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_z_pos/colliders.json`（本地）　SRC-2D9EF8BFB3D9
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_x_neg/colliders.json`（本地）　SRC-36188497E757
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_x_pos/colliders.json`（本地）　SRC-10D454CA581D
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_y_neg/colliders.json`（本地）　SRC-41B60B75D373
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_y_pos/colliders.json`（本地）　SRC-03CFC88C73FD
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_z_neg/colliders.json`（本地）　SRC-74820AC3AB08
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_z_pos/colliders.json`（本地）　SRC-11CB3BEBDDE3
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_x_neg/colliders.json`（本地）　SRC-AAEEA65F7368
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_x_pos/colliders.json`（本地）　SRC-AEE98D0E53DD
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_y_neg/colliders.json`（本地）　SRC-FABD936E45F6
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_y_pos/colliders.json`（本地）　SRC-9DED83FDDF5C
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_z_neg/colliders.json`（本地）　SRC-AFE0AFB07839
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_z_pos/colliders.json`（本地）　SRC-6C860608792E
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ik_right_arm_enabled/colliders.json`（本地）　SRC-AE9A9F711E62
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ik_right_wrist_x/colliders.json`（本地）　SRC-6E0E5D1E1D02
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ik_right_wrist_y/colliders.json`（本地）　SRC-89D1D47274B4
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ik_right_wrist_z/colliders.json`（本地）　SRC-4D0174802174
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_rotate_x/colliders.json`（本地）　SRC-3A33CFABECFE
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_rotate_y/colliders.json`（本地）　SRC-52C214790C80
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_rotate_z/colliders.json`（本地）　SRC-3B6E5D599B3D
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_translate_x/colliders.json`（本地）　SRC-6F00C559B258
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_translate_y/colliders.json`（本地）　SRC-F51800CEDD11
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_translate_z/colliders.json`（本地）　SRC-33A95B1AF8A3
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/baseline/colliders.json`（本地）　SRC-DBE6D8C11A9F
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/baseline_repeat/colliders.json`（本地）　SRC-1B2E09BB78B9
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/final_restored/colliders.json`（本地）　SRC-314C73B55A8A
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_disabled_restored/colliders.json`（本地）　SRC-6C915FCA2961
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_off_right_elbow_z_pos/colliders.json`（本地）　SRC-FC3ACF0C263A
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_arm_enabled/colliders.json`（本地）　SRC-68FB8B03B187
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_x_neg/colliders.json`（本地）　SRC-2EB627FB44D9
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_x_pos/colliders.json`（本地）　SRC-7F87F8B279E4
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_xy/colliders.json`（本地）　SRC-0B64FDA1E7B9
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_y_neg/colliders.json`（本地）　SRC-130893176F0B
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_y_pos/colliders.json`（本地）　SRC-2CEB6884A3C3
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_z_neg/colliders.json`（本地）　SRC-02777886DFC9
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_z_pos/colliders.json`（本地）　SRC-E4E93F9DC460
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_x_neg/colliders.json`（本地）　SRC-2AEDEFAFAB02
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_x_pos/colliders.json`（本地）　SRC-0F6939C54D82
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_y_neg/colliders.json`（本地）　SRC-7CD3E2BD56CD
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_y_pos/colliders.json`（本地）　SRC-179401490CD8
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_z_neg/colliders.json`（本地）　SRC-5EDAC9D8CD20
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_z_pos/colliders.json`（本地）　SRC-1B836C5950E6
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_x_neg/colliders.json`（本地）　SRC-7D877CA32F27
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_x_pos/colliders.json`（本地）　SRC-62692D96C212
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_y_neg/colliders.json`（本地）　SRC-94F1BEE8E33D
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_y_pos/colliders.json`（本地）　SRC-66CD8858DBC8
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_z_neg/colliders.json`（本地）　SRC-E2B8D024CE1D
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_z_pos/colliders.json`（本地）　SRC-44220ED60B56
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ik_right_arm_enabled/colliders.json`（本地）　SRC-796492046BF6
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ik_right_wrist_x/colliders.json`（本地）　SRC-E52628208BFD
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ik_right_wrist_y/colliders.json`（本地）　SRC-16BBB6E7FD0C
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ik_right_wrist_z/colliders.json`（本地）　SRC-CF2A9ABEEDE7
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_rotate_x/colliders.json`（本地）　SRC-F224EA0E3E79
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_rotate_y/colliders.json`（本地）　SRC-639493228F87
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_rotate_z/colliders.json`（本地）　SRC-4C22B4159524
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_translate_x/colliders.json`（本地）　SRC-CABA19672627
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_translate_y/colliders.json`（本地）　SRC-93AD77D51932
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_translate_z/colliders.json`（本地）　SRC-A4762C67F829
- `GameDate/step2/calibration/.staging/fbd54367570b4717a85baa2c7cad69ff/baseline/colliders.json`（本地）　SRC-AB3644BEC236
- `GameDate/step2/calibration/.staging/fbd54367570b4717a85baa2c7cad69ff/baseline_repeat/colliders.json`（本地）　SRC-D167E7CEF753
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/after_fk_restored/colliders.json`（本地）　SRC-B710AB274DCD
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/after_ik_restored/colliders.json`（本地）　SRC-8617DEDE722C
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/baseline/colliders.json`（本地）　SRC-0110AF2085FE
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/final_restored/colliders.json`（本地）　SRC-4F973B542433
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_after_chain/colliders.json`（本地）　SRC-99F8EA706D2A
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_chain_shoulder/colliders.json`（本地）　SRC-B9216F356435
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_chain_shoulder_elbow/colliders.json`（本地）　SRC-9BADE1D99B84
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_control_head/colliders.json`（本地）　SRC-1BB7AEEE61C6
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_control_left_elbow/colliders.json`（本地）　SRC-470B3B2CA652
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_control_left_knee/colliders.json`（本地）　SRC-B8A911FA3274
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_control_left_shoulder/colliders.json`（本地）　SRC-A7A740C26AA0
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_control_left_wrist/colliders.json`（本地）　SRC-DBBE407B06A8
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_control_right_knee/colliders.json`（本地）　SRC-E61A19A51E43
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_control_torso/colliders.json`（本地）　SRC-C0F5B33E8685
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_enabled/colliders.json`（本地）　SRC-9868A4ACD3FE
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_extended_enabled/colliders.json`（本地）　SRC-C8B942A70751
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_nonzero_elbow_absolute/colliders.json`（本地）　SRC-B1765C7B72EC
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_nonzero_reference/colliders.json`（本地）　SRC-E96EFD030338
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_three_right_elbow/colliders.json`（本地）　SRC-9FF9E51CCEC4
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_three_right_shoulder/colliders.json`（本地）　SRC-29511FC45246
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_three_right_wrist/colliders.json`（本地）　SRC-187BA2E7EB08
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/geometry_probe.json`（本地）　SRC-3BFAB88D8C51
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_control_left_ankle/colliders.json`（本地）　SRC-A7C750D852CE
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_control_left_wrist/colliders.json`（本地）　SRC-6C5B55AE175B
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_control_right_ankle/colliders.json`（本地）　SRC-2AC0D2FECC83
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_extended_reference/colliders.json`（本地）　SRC-7927385C95CC
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_right_hand_combined/colliders.json`（本地）　SRC-3ACA8A6E433A
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_right_hand_world_x/colliders.json`（本地）　SRC-563DA1D4A886
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_right_hand_world_y/colliders.json`（本地）　SRC-E2D673287482
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_right_hand_world_z/colliders.json`（本地）　SRC-EA408205B57E
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_transformed_reference/colliders.json`（本地）　SRC-2A5612B9CAD4
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/root_transformed_ik_off/colliders.json`（本地）　SRC-BCD5D57C2F38

</details>

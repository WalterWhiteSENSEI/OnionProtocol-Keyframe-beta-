# 03 摄影机与构图

[研究索引](../_catalog/research_index.md) · [缺口清单](../_catalog/gaps.md) · [规划 v0.1](../_catalog/README_plan_v0.1.md) · [逐文件索引](../_catalog/index.jsonl)

**同一世界点能否投到实际画面并支持构图评价？**

变焦、移机、三种画幅、镜后点和双槽召回已验。

## 已有证据与适用范围

与工作室读数相比，投影误差中位数为 0.000156203 px，最大 0.000494421 px。实测 projection.json 有 56 个不同帧，每帧 12 个骨骼点，共 672 条。逐项去重后投影矩阵、外参各 1 种，FOV 23°，画幅 2560×1440。[默认场景补测](../../experiments/camera_projection/交接.md) 另含变焦、移机和两次恢复，单轮 60 点的最大误差为 0.00014746 px。历史场景调查有 58 张卡、155 条全局相机轨、9,563 键。S01 的 FOV 草稿曾由 23° 改为 32°。另用三种画幅各对照 12 个骨点和 1 个镜后反射点，含恢复每轮 52 条，最大偏差 0.00014401 px。[两机位召回](../../experiments/timeline_readback/联合采集/scene/summary.json) 共 20 点，最大误差 0.000123037 px。

## 术语、公式与假设

规划 §5.4 给出针孔模型 s[u,v,1]ᵀ=K[R|t][X,Y,Z,1]ᵀ。X、Y、Z 以世界单位计，u、v 为像素。透视除法要求有效深度。实机 world_to_camera 与 projection 左乘列向量。除以 w 后映射到 pixel_rect，屏幕原点在左下。相机深度为相机坐标的 −z。

## 语义映射建议

“眼睛位于画面上三分之一”可写成软目标 (v眼/H−1/3)²，H 为画面高，v 从顶部计。用工作室读数时，先把连续纵坐标换成 H−y。变焦和推轨分别约束内参及相机位置。

## 尚待核实

旧机位有 108 个下边界外的点。变焦、平移、三画幅和镜后点已验，遮挡与切镜待测。

## 下一次验证建议

在[画幅对照](../../experiments/camera_projection/交接.md)基础上，核对切镜边界、活动相机与遮挡。

## 原文、实现与证据入口

<details>
<summary>常驻工作室与联合采集 · 2 项</summary>

- [场景层级、双机位和聚光灯探针](../../experiments/timeline_readback/SceneProbe.cs)　SRC-CC46837ADB0C
- [场景层级、双机位和聚光灯原始事件](../../experiments/timeline_readback/联合采集/scene/observations.jsonl)　SRC-D1F28E2112FB

</details>

|原位文件|主题|定位|
|---|---|---|
|[projection.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/projection.json)|同帧相机矩阵与骨骼屏幕坐标|56 records · fields: snapshot_id, frame_index, camera_pose, world_to_camera, projection, pixel_rect, orthographic, fov_deg, near_u, far|
|[task_status.json](../../GameDate/step4/master_capture/task_status.json)|采集清单、检查点、验收或恢复记录|9 records · fields: task_id, priority, status, evidence_paths, reason, counts|
|[scene_environment.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_environment.go)|场景环境、镜头及光源|L8 sceneObjectStream · L34 emptySceneEnvironment|
|[model-framing.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-framing.js)|预览镜头或取景参数|L3 createFraming · L7 drag|
|[verified.json](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/verified.json)|双入口验证或回归证据|fields: registrySession, catalog, typeConflicts, exeSHA256, tests|
|[双接口与整场景开发.md](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E4%B8%8E%E6%95%B4%E5%9C%BA%E6%99%AF%E5%BC%80%E5%8F%91.md)|场景工具与双入口调用约定|怎么用 · 已实现的共同工具|

## 跨领域关联

- [00 空间数学](../00_spatial_math/README.md)　外参与参考系
- [02 参数化K帧与时间](../02_keyframes_temporal/README.md)　镜头轨及切镜
- [07 表情与视线](../07_expression_gaze/README.md)　双眼位置与视线
- [12 叙事与艺术](../12_narrative_art/README.md)　构图偏好

## 本类归档

主类 41 项，交叉收录 48 项。按逐文件索引中的 03_camera_cinematography 查询两类记录。

<details>
<summary>本轮补录与复核 · 5 项</summary>

- [experiments/camera_projection/reproject.py](../../experiments/camera_projection/reproject.py)　SRC-5B58E415E1A0
- [experiments/camera_projection/交接.md](../../experiments/camera_projection/交接.md)　SRC-CABD21A3BD66
- [experiments/camera_projection/points.csv](../../experiments/camera_projection/points.csv)　SRC-6E4DA9C52CC6
- [experiments/camera_projection/frames.csv](../../experiments/camera_projection/frames.csv)　SRC-6DA53080964B
- [experiments/camera_projection/summary.json](../../experiments/camera_projection/summary.json)　SRC-E8FB477A6AFC

</details>

<details>
<summary>同帧相机矩阵与骨骼屏幕坐标 · 1 项</summary>

- [GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/projection.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/projection.json)　SRC-B5E93B448FF3

</details>

<details>
<summary>预览镜头或取景参数 · 2 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/frontend/model-framing.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-framing.js)　SRC-3C25951820FA
- [OnionProtocol-Keyframe-beta-(src)/frontend/model-turntable.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-turntable.js)　SRC-2DFD18AA3B58

</details>

<details>
<summary>控制工况视口截图，关联同批观测 · 31 项</summary>

- [GameDate/step2/calibration/evidence/viewport/baseline.png](../../GameDate/step2/calibration/evidence/viewport/baseline.png)　SRC-1588520FFCCC
- [GameDate/step2/calibration/evidence/viewport/final_restored.png](../../GameDate/step2/calibration/evidence/viewport/final_restored.png)　SRC-06367B2950D5
- [GameDate/step2/calibration/evidence/viewport/fk_right_elbow_z_pos.png](../../GameDate/step2/calibration/evidence/viewport/fk_right_elbow_z_pos.png)　SRC-54B99F8F6C77
- [GameDate/step2/calibration/evidence/viewport/fk_right_wrist_z_pos.png](../../GameDate/step2/calibration/evidence/viewport/fk_right_wrist_z_pos.png)　SRC-372A08195A94
- [GameDate/step2/calibration/evidence/viewport/ik_right_wrist_y.png](../../GameDate/step2/calibration/evidence/viewport/ik_right_wrist_y.png)　SRC-F2FB3DA2C72C
- [GameDate/step2/calibration/evidence/viewport/root_rotate_y.png](../../GameDate/step2/calibration/evidence/viewport/root_rotate_y.png)　SRC-A87CEE18D0BF
- [GameDate/step3/calibration_next/evidence/viewport/baseline.png](../../GameDate/step3/calibration_next/evidence/viewport/baseline.png)　SRC-F6B87743028D
- [GameDate/step3/calibration_next/evidence/viewport/final_restored.png](../../GameDate/step3/calibration_next/evidence/viewport/final_restored.png)　SRC-BEB9F59F4130
- [GameDate/step3/calibration_next/evidence/viewport/fk_chain_shoulder_elbow.png](../../GameDate/step3/calibration_next/evidence/viewport/fk_chain_shoulder_elbow.png)　SRC-308DEB85515D
- [GameDate/step3/calibration_next/evidence/viewport/fk_control_right_knee.png](../../GameDate/step3/calibration_next/evidence/viewport/fk_control_right_knee.png)　SRC-F37D9A28FDE9
- [GameDate/step3/calibration_next/evidence/viewport/ik_right_hand_combined.png](../../GameDate/step3/calibration_next/evidence/viewport/ik_right_hand_combined.png)　SRC-00544914D0F8
- [GameDate/step4/master_capture/supplement/viewport.png](../../GameDate/step4/master_capture/supplement/viewport.png)　SRC-BFF463B985E8
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/baseline/viewport.png`（本地）　SRC-4C31F1B97CF1
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/final_restored/viewport.png`（本地）　SRC-1B2647DB90DB
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_z_pos/viewport.png`（本地）　SRC-138624B78E99
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_z_pos/viewport.png`（本地）　SRC-10567753CD19
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ik_right_wrist_y/viewport.png`（本地）　SRC-613817F6FD44
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_rotate_y/viewport.png`（本地）　SRC-A2D4BB572DCD
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/baseline/viewport.png`（本地）　SRC-E4BFB76DBEA1
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/final_restored/viewport.png`（本地）　SRC-754118054B73
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_z_pos/viewport.png`（本地）　SRC-65D535F78CBF
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_z_pos/viewport.png`（本地）　SRC-2E2DDACEEB72
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ik_right_wrist_y/viewport.png`（本地）　SRC-AE5E40A63A2B
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_rotate_y/viewport.png`（本地）　SRC-FEA969353D9D
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/baseline/viewport.png`（本地）　SRC-83BF5ED88863
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/final_restored/viewport.png`（本地）　SRC-E368516E4C59
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_chain_shoulder_elbow/viewport.png`（本地）　SRC-B59E8B9C6EBF
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/fk_control_right_knee/viewport.png`（本地）　SRC-76AEE2C28A09
- `GameDate/step3/calibration_next/.staging/e8ea6d4605f6474699cf62a8c955dd8e/ik_right_hand_combined/viewport.png`（本地）　SRC-DC56F3ABA36F
- `GameDate/step4/master_capture/.staging/viewport_preview.png`（本地）　SRC-2F3F1D4D7C23
- `GameDate/step4/master_capture/.staging/viewport_uncropped.png`（本地）　SRC-400DFA9EB10B

</details>

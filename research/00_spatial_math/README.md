# 00 空间数学

[研究索引](../_catalog/research_index.md) · [缺口清单](../_catalog/gaps.md) · [规划 v0.1](../_catalog/README_plan_v0.1.md) · [逐文件索引](../_catalog/index.jsonl)

**同一点或朝向经世界、角色与局部参考系切换后，哪些量应保持一致？**

已有实现，合成与受控坐标对照有记录。

## 已有证据与适用范围

原稿 §2.1–2.2 与 KN-001、002 给出多参考系和旋转表征。[EXP-001](../../experiments/exp001_result.txt) 和 [EXP-002](../../experiments/exp002_result.txt) 已在本机复算通过。DEV-005B 的 35 帧中记录根变换、19 组 FK 对照和禁用反例。三处已验证关节点的最大位置误差约 1.77×10⁻⁷ U，全节点最大值达 0.132216 U。两者适用对象不同。

## 术语、公式与假设

沿用列向量。刚体点 pᵂ=Rᵂᶠpᶠ+tᵂᶠ，方向仅乘 R。实机换基 B(x,y,z)=(x,z,y)，det B=−1，旋转按 BRBᵀ 换基。内部右手系 X 右、Y 前、Z 上，四元数 xyzw。合成距离 m，Unity 距离 U，角度按接口区分 rad 与 deg。带缩放的点坐标需用完整仿射矩阵。

## 语义映射建议

“手在前方”应给出参考点和朝向基，再检查相对向量在指定前轴上的分量。世界高度、角色前方和掌心局部方向各自保留。

## 尚待核实

真实米制换算、不同体型的基准、角色根与解剖系的关系仍缺独立证据。KN-001 的早期轴向待核记录与 DEV-005B 分期阅读。

## 下一次验证建议

先按会话复算已有根变换和逆变换，分别记录点、方向、旋转及镜像下的残差。补跨体型零位时单列 U 与 m 的尺度来源。

## 原文、实现与证据入口

|原位文件|主题|定位|
|---|---|---|
|[Lynch_Park_Modern_Robotics.pdf](../references/README.md)|REF-001 原文 · Modern Robotics: Mechanics, Planning, and Control|PDF 1 封面 · PDF 31 Ch.2|
|[01_coordinate_frames.md](../knowledge/01_coordinate_frames.md)|参考系与刚体不变量|原稿 §2.1 · 1. 科学问题|
|[02_rotation_representation.md](../knowledge/02_rotation_representation.md)|旋转表示与掌面朝向|原稿 §2.2 · 约定与结论|
|[transforms.py](../../src/python/kkai/transforms.py)|点、方向与刚体逆变换|L3 transform · L12 inverse|
|[rotations.py](../../src/python/kkai/rotations.py)|轴角与旋转测地距离|L4 axis_rotation · L12 rotation_angle|
|[dev005_calibration.md](../../docs/dev005_calibration.md)|坐标标定与 FK 回放|坐标与单位 · 离线回放|
|[calibration_validation.json](../../data/processed/game_calibration/calibration_validation.json)|坐标标定与 FK 回放|fields: session, frames, nodes, colliders, controllers, unit, metres_per_unit, basis, basis_det, repeat_maximum_displacement, root_tran|

## 跨领域关联

- [01 骨骼运动学](../01_skeleton_kinematics/README.md)　骨架层级的父子变换
- [03 摄影机与构图](../03_camera_cinematography/README.md)　投影的世界到相机外参
- [04 灯光与光影](../04_lighting_optics/README.md)　人物参考系中的灯位
- [11 标准与引擎](../11_standards_engines/README.md)　引擎坐标契约

## 本类归档

主类 103 项，交叉收录 760 项。按逐文件索引中的 00_spatial_math 查询两类记录。

<details>
<summary>本轮补录与复核 · 2 项</summary>

- [experiments/exp001_result.txt](../../experiments/exp001_result.txt)　SRC-DAD810091FF5
- [experiments/exp002_result.txt](../../experiments/exp002_result.txt)　SRC-4FBD630ED832

</details>

<details>
<summary>EXP-001 · 参考系与刚体不变量 · 1 项</summary>

- [experiments/exp001_reference_frames.py](../../experiments/exp001_reference_frames.py)　SRC-81BFB036F4B8

</details>

<details>
<summary>EXP-002 · 旋转表示与掌面朝向 · 1 项</summary>

- [experiments/exp002_rotation_representation.py](../../experiments/exp002_rotation_representation.py)　SRC-FAF397BB7104

</details>

<details>
<summary>REF-001 原文 · Modern Robotics: Mechanics, Planning, and Control · 1 项</summary>

- [research/references/textbooks/Lynch_Park_Modern_Robotics.pdf](../references/README.md)　SRC-9A11D88D72E2

</details>

<details>
<summary>REF-001 逐页提取语料 · Modern Robotics: Mechanics, Planning, and Control · 1 项</summary>

- [research/corpus/raw/Lynch_Park_Modern_Robotics.jsonl](../corpus/README.md)　SRC-B01B58B3643F

</details>

<details>
<summary>参考系与刚体不变量 · 1 项</summary>

- [research/knowledge/01_coordinate_frames.md](../knowledge/01_coordinate_frames.md)　SRC-838A353A632C

</details>

<details>
<summary>坐标或控制器响应标定 · 1 项</summary>

- [GameDate/step2/calibration/calibration.json](../../GameDate/step2/calibration/calibration.json)　SRC-0536C6B5FDE5

</details>

<details>
<summary>坐标轴与预览变换 · 1 项</summary>

- [OnionProtocol-Keyframe-beta-(src)/frontend/model-axis.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-axis.js)　SRC-5AD5F92DA678

</details>

<details>
<summary>坐标轴转换和仿射回放 · 1 项</summary>

- [src/python/kkai/game_calibration.py](../../src/python/kkai/game_calibration.py)　SRC-213CA3FCEFBB

</details>

<details>
<summary>数学核心与实验实现映射 · 1 项</summary>

- [docs/dev001_core.md](../../docs/dev001_core.md)　SRC-7ACD31F14350

</details>

<details>
<summary>旋转表示与掌面朝向 · 1 项</summary>

- [research/knowledge/02_rotation_representation.md](../knowledge/02_rotation_representation.md)　SRC-5C711A31693D

</details>

<details>
<summary>点、方向与刚体逆变换 · 1 项</summary>

- [src/python/kkai/transforms.py](../../src/python/kkai/transforms.py)　SRC-2127B6126570

</details>

<details>
<summary>轴角与旋转测地距离 · 1 项</summary>

- [src/python/kkai/rotations.py](../../src/python/kkai/rotations.py)　SRC-ABE2B684F29B

</details>

<details>
<summary>坐标标定与 FK 回放 · 6 项</summary>

- [data/processed/game_calibration/calibration.html](../../data/processed/game_calibration/calibration.html)　SRC-DF42F720E739
- [data/processed/game_calibration/calibration_3d.png](../../data/processed/game_calibration/calibration_3d.png)　SRC-2AD6768758E1
- [data/processed/game_calibration/calibration_validation.json](../../data/processed/game_calibration/calibration_validation.json)　SRC-D15594854AC0
- [docs/dev005_calibration.md](../../docs/dev005_calibration.md)　SRC-BA44C53FEB34
- [scripts/inspect_game_calibration.py](../../scripts/inspect_game_calibration.py)　SRC-5779F891DFAE
- [scripts/register_dev005_calibration.ps1](../../scripts/register_dev005_calibration.ps1)　SRC-80E7B2329F0B

</details>

<details>
<summary>根变换对照工况 · 18 项</summary>

- [GameDate/step2/calibration/evidence/observations/root_rotate_x.json](../../GameDate/step2/calibration/evidence/observations/root_rotate_x.json)　SRC-68379EFA8DD1
- [GameDate/step2/calibration/evidence/observations/root_rotate_y.json](../../GameDate/step2/calibration/evidence/observations/root_rotate_y.json)　SRC-FDD570F54782
- [GameDate/step2/calibration/evidence/observations/root_rotate_z.json](../../GameDate/step2/calibration/evidence/observations/root_rotate_z.json)　SRC-F76B54D17502
- [GameDate/step2/calibration/evidence/observations/root_translate_x.json](../../GameDate/step2/calibration/evidence/observations/root_translate_x.json)　SRC-FA9F02599F07
- [GameDate/step2/calibration/evidence/observations/root_translate_y.json](../../GameDate/step2/calibration/evidence/observations/root_translate_y.json)　SRC-8325B01E8CF7
- [GameDate/step2/calibration/evidence/observations/root_translate_z.json](../../GameDate/step2/calibration/evidence/observations/root_translate_z.json)　SRC-539B35396A94
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_rotate_x/observation.json`（本地）　SRC-F3A169DDF72B
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_rotate_y/observation.json`（本地）　SRC-ACF3D3474562
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_rotate_z/observation.json`（本地）　SRC-ED08F4DD2FD8
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_translate_x/observation.json`（本地）　SRC-58FAA1F89065
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_translate_y/observation.json`（本地）　SRC-A15739FB3B28
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/root_translate_z/observation.json`（本地）　SRC-7EA6C7882902
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_rotate_x/observation.json`（本地）　SRC-DDC6031F64BC
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_rotate_y/observation.json`（本地）　SRC-E54FA80A86AB
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_rotate_z/observation.json`（本地）　SRC-61B7145206B5
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_translate_x/observation.json`（本地）　SRC-88EB16DD9416
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_translate_y/observation.json`（本地）　SRC-BC1563E9B194
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/root_translate_z/observation.json`（本地）　SRC-438A76A65A49

</details>

<details>
<summary>参考系及受控输入对照 · 65 项</summary>

- [GameDate/step2/calibration/evidence/baseline-observation.json](../../GameDate/step2/calibration/evidence/baseline-observation.json)　SRC-B910C909DBCF
- [GameDate/step2/calibration/evidence/baseline_repeat-observation.json](../../GameDate/step2/calibration/evidence/baseline_repeat-observation.json)　SRC-0D4AA8EE755E
- [GameDate/step2/calibration/evidence/observations/baseline.json](../../GameDate/step2/calibration/evidence/observations/baseline.json)　SRC-1ABE1F30ED30
- [GameDate/step2/calibration/evidence/observations/baseline_repeat.json](../../GameDate/step2/calibration/evidence/observations/baseline_repeat.json)　SRC-6272CA910165
- [GameDate/step2/calibration/report.md](../../GameDate/step2/calibration/report.md)　SRC-E59B9DFCF5CD
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/baseline/observation.json`（本地）　SRC-02EB8D092D05
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/baseline_repeat/observation.json`（本地）　SRC-FFC4F99E1397
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/final_restored/observation.json`（本地）　SRC-8907BF87BE55
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_disabled_restored/observation.json`（本地）　SRC-83A101C272C7
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_off_right_elbow_z_pos/observation.json`（本地）　SRC-77F2C5F9D6D4
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_arm_enabled/observation.json`（本地）　SRC-BEF98D07FEA4
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_x_neg/observation.json`（本地）　SRC-B059C1422353
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_x_pos/observation.json`（本地）　SRC-83AF89B2450B
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_xy/observation.json`（本地）　SRC-D9E1DC1A50EA
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_y_neg/observation.json`（本地）　SRC-B400E35E4E00
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_y_pos/observation.json`（本地）　SRC-581DBD093F54
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_z_neg/observation.json`（本地）　SRC-9B13BBDD8BB4
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_elbow_z_pos/observation.json`（本地）　SRC-2214F354F07D
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_x_neg/observation.json`（本地）　SRC-E1CEC0995FC7
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_x_pos/observation.json`（本地）　SRC-39C83D3D0A24
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_y_neg/observation.json`（本地）　SRC-05F94B6B7E57
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_y_pos/observation.json`（本地）　SRC-33C5F22DCEE3
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_z_neg/observation.json`（本地）　SRC-130C28E0955F
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_shoulder_z_pos/observation.json`（本地）　SRC-EC4AD4E62332
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_x_neg/observation.json`（本地）　SRC-A5CCCC0F0C7F
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_x_pos/observation.json`（本地）　SRC-74F89F6C33B4
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_y_neg/observation.json`（本地）　SRC-8D21AB7EBDA6
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_y_pos/observation.json`（本地）　SRC-F31F72C693CE
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_z_neg/observation.json`（本地）　SRC-099815DFABA0
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/fk_right_wrist_z_pos/observation.json`（本地）　SRC-CAAC5F6C91EC
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ik_right_arm_enabled/observation.json`（本地）　SRC-212C2ADD26C7
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ik_right_wrist_x/observation.json`（本地）　SRC-2C0CF73CD0CF
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ik_right_wrist_y/observation.json`（本地）　SRC-6D6E42EA809D
- `GameDate/step2/calibration/.staging/77598a9a7a284efc913581f65113deff/ik_right_wrist_z/observation.json`（本地）　SRC-00E19CC644A8
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/baseline/observation.json`（本地）　SRC-8A9EA1B77258
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/baseline_repeat/observation.json`（本地）　SRC-095009920D02
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/final_restored/observation.json`（本地）　SRC-E35153954216
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_disabled_restored/observation.json`（本地）　SRC-0041F8D4AF0A
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_off_right_elbow_z_pos/observation.json`（本地）　SRC-0717BEECF5D3
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_arm_enabled/observation.json`（本地）　SRC-5421F881139C
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_x_neg/observation.json`（本地）　SRC-A86ACD306771
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_x_pos/observation.json`（本地）　SRC-8383771ADC95
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_xy/observation.json`（本地）　SRC-6901B658526C
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_y_neg/observation.json`（本地）　SRC-04D190CBF6F2
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_y_pos/observation.json`（本地）　SRC-D8E79882EF85
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_z_neg/observation.json`（本地）　SRC-CC9B1087F39B
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_elbow_z_pos/observation.json`（本地）　SRC-D4AD9C6F6EC2
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_x_neg/observation.json`（本地）　SRC-4E8E2962F9EC
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_x_pos/observation.json`（本地）　SRC-FE0CBBCD9916
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_y_neg/observation.json`（本地）　SRC-31F7E585FD06
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_y_pos/observation.json`（本地）　SRC-5AD14CACE703
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_z_neg/observation.json`（本地）　SRC-1E0573EE04C6
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_shoulder_z_pos/observation.json`（本地）　SRC-9CDC0DCA90EE
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_x_neg/observation.json`（本地）　SRC-268ECB28F92D
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_x_pos/observation.json`（本地）　SRC-E87168AF79D0
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_y_neg/observation.json`（本地）　SRC-3BF17FEF02D5
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_y_pos/observation.json`（本地）　SRC-56DAA762C665
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_z_neg/observation.json`（本地）　SRC-D1A441AE7E01
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/fk_right_wrist_z_pos/observation.json`（本地）　SRC-3103A128924A
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ik_right_arm_enabled/observation.json`（本地）　SRC-F46E631FB6D8
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ik_right_wrist_x/observation.json`（本地）　SRC-A1AF5DA753FD
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ik_right_wrist_y/observation.json`（本地）　SRC-B72684AA9552
- `GameDate/step2/calibration/.staging/fa281401546546c19cc05ebfed856ba8/ik_right_wrist_z/observation.json`（本地）　SRC-B2062FA37947
- `GameDate/step2/calibration/.staging/fbd54367570b4717a85baa2c7cad69ff/baseline/observation.json`（本地）　SRC-83C008DD0C91
- `GameDate/step2/calibration/.staging/fbd54367570b4717a85baa2c7cad69ff/baseline_repeat/observation.json`（本地）　SRC-8BAC3BE8881C

</details>

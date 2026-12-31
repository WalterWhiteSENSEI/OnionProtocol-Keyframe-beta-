# KKAI 第二阶段实机标定报告

## 采样与校验

读取当前 Studio 会话中同一个选中角色，匿名编号 character_001。正式批次从 Unity 第 454046 帧到第 455747 帧，共 35 个帧末快照。每帧包含 994 个 Transform、60 个碰撞组件和 141 条控制器记录，骨骼与碰撞体 ID 覆盖率均为 100%。首阶段校验器通过矩阵、向量、四元数、角色关联、父子引用和覆盖率检查。角色实例、骨骼与碰撞体 ID 集在正式批次中一致。[逐帧校验](evidence/capture-validation.json) · [数据清单](manifest.json)

baseline 与 baseline_repeat 相隔 45 帧。角色顶层位置和引导器原始值一致，所有骨骼的最大世界位置差约为 5.11×10⁻⁸ Unity 单位。本批基准来自当前 T 形姿态。每项单变量干预采样后恢复原输入，再等待 24 帧及核对引导目标。FK 与 IK 分别使用各自刚启用的模式帧作为对照，避免将模式切换引入的变化归到单轴干预。各项输入前值、设定值、读回值、帧号和恢复读数保存在结构化记录中。[操作与测量](calibration.json)

## Studio 坐标

根平移按世界 X、Y、Z 分别请求 +0.10，实测根目标位移分别为 (0.10000000, 0, 0)、(0, 0.10000002, 0)、(0, 0, 0.10000000) Unity 单位。根旋转分别绕角色根局部 X、Y、Z 输入 +15°，三个轴的实测四元数均符合相应正轴旋转，根位置保持原值。

零根旋转基准下，角色右肩的世界 X 大于左肩，头部的世界 Y 高于右足，拍摄正脸的相机位于角色的世界正 Z 侧。结合项目的右、前、上约定，基准场景的原生世界向量 (x, y, z) 转为 KKAI 向量 (x, z, y)。该正交换基矩阵的行列式为 −1，适用于本次核对的世界轴约定。角色姿态变化时，人体局部参考系需按其自身变换计算。实测单位保持 Unity unit，metres_per_unit 为 null。[基准正面](evidence/viewport/baseline.png) · [根 Y 轴旋转](evidence/viewport/root_rotate_y.png) · [相机与根控制器](evidence/observations/baseline.json)

## 右肩、右肘和右腕 FK

| 关节 | Studio 实际关节目标 | 有效结果 |
| --- | --- | --- |
| 右肩 | cf_j_arm00_R | X/Y/Z 各 ±15°，六次局部旋转均通过带符号四元数校验 |
| 右肘 | cf_j_forearm01_R | X/Y/Z 各 ±15°，六次通过 |
| 右腕 | cf_j_hand_R | X/Y/Z 各 ±15°，六次通过 |

FK 的 Studio Body 组位于 activeFK[3]，本机三条目标骨骼的组掩码均含 Body 位。FK 总开关、Body 组和条目启用同时成立时，原始角度写入实际目标 Transform.localRotation。正式批次另采了总 FK 关闭时的右肘 +15° 对照，实测局部旋转为 0°。第一次运行只打开了 FK 总开关，各目标条目仍为禁用，肘部同样无旋转。已保留该组门控反例。[组门控反例](evidence/fk_group_off.json) · [右肘画面](evidence/viewport/fk_right_elbow_z_pos.png) · [右腕画面](evidence/viewport/fk_right_wrist_z_pos.png)

右肘另测 X=15°、Y=25°。在固定轴列向量表示下，先 X 后 Y 的四元数与实测相差约 0.000002°，反序相差约 6.476°。本次只验证这个双轴输入下的顺序。右肩、肘、腕已验证到 Studio 操作关节与可见部位，其余 16 项语义映射保持暂定。解剖屈伸轴、掌面法线、手指局部方向和关节限位仍无足够证据。[双轴完整快照](snapshots/fk_right_elbow_xy.json)

## 右手 IK

启用了 Studio IK 与 RightArm 组，Final IK 同时生效。三次从启用后的基准沿世界轴各移动目标 +0.05。GuideObject 的写入目标与求解器目标为同一个 Transform，实际右腕为另一个 Transform，三者的日志 ID 和各帧矩阵已分别记录。

| 目标轴 | 目标位移 | 手腕同轴位移 | 手腕与目标的最终距离 |
| --- | ---: | ---: | ---: |
| +X | 0.050000 | 0.029610 | 0.021318 |
| +Y | 0.050000 | 0.050000 | 0.000928 |
| +Z | 0.050000 | 0.050000 | 0.000928 |

数值均为 Unity 单位。+X 的末端误差只说明本姿态和本求解设置下的观测结果，尚未对根因或可达范围作独立实验。[右手 IK 基准](evidence/observations/ik_right_arm_enabled.json) · [Y 轴画面](evidence/viewport/ik_right_wrist_y.png) · [三轴测量](calibration.json)

## 恢复与未验证项

最终帧恢复了根输入、FK/IK 模式与分组，以及全部 141 条控制器的参数和条目状态。19 个语义映射点和角色根在记录精度内回到原位置，最大世界旋转差为 0.0000025° 以内。全部节点中，发饰链仍有最大约 0.000371 Unity 单位的世界位移残差，表示当前动态模拟状态与动作前仍略有差异。[最终恢复帧](snapshots/final_restored.json)

608 个非均匀缩放节点的局部和世界变换原样保存。独立父级缩放、镜像和 Unity 原生碰撞器几何未做人为对照。保留原碰撞组件与 Dynamic Bone 登记，J694 对应未知。绑定静止局部矩阵依旧为 null。

使用已有 Runtime Unity Editor 和一次性协程。临时 F7 已恢复为 F12，编辑器配置文件校验值与试验前一致。实验没有保存角色卡或场景。首阶段交付保持在 GameDate/step1，先前的只读基准批次保留于 calibration-baseline.zip。[构建与复现](collector/README.md)


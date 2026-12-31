# KKAI 第三阶段实机采集

## 采集与验收

第三阶段在当前 CharaStudio 会话内使用 Studio.Duplicate 生成的一个内存副本，不复采前两阶段已经验证的帧。正式会话 e8ea6d4605f6474699cf62a8c955dd8e 含 31 个新快照、19 项控制写入，Unity 帧号 725589 至 727404。每帧均有 994 个 Transform、60 个碰撞组件和 141 条控制器记录。沿用第一阶段校验器验证了唯一 ID、父子层级、四元数、仿射矩阵组合和帧内覆盖率，两类快照 ID 覆盖率均为 100%。本批角色标签和路径只在本采集会话内使用。[数据清单](manifest.json) · [逐帧验收](evidence/capture-validation.json)

运行时 Unity 5.6.2f1，CharaStudio 的 Application.version 为 1.0，Studio.SceneInfo.version 为 1.0.4.2。Koikatu 主游戏版本缺少独立读取结果，保留 null。

## P0 · FK 三轴、绝对写入与连续链

右肩 cf_j_arm00_R、右肘 cf_j_forearm01_R、右腕 cf_j_hand_R 分别输入绝对角 (15°, 25°, 35°)。三条实际局部四元数均吻合 Unity 的 Quaternion.Euler 读回。六种固定轴排列中，实测支持 **Z → X → Y**。在列向量表示下，四元数乘积为 qY · qX · qZ，最高误差小于 0.00001°，其余顺序最近也相差约 6.48°。本机程序集显示 FKCtrl.TargetInfo.Update 受条目开关控制，并执行 Transform.localRotation = Quaternion.Euler(ChangeAmount.rot)。Unity 托管代码把度转成弧度后进入原生 InternalCall，轴序由实测区分。[程序集指令](evidence/control-implementation.txt) · [三轴快照与误差](calibration.json)

在右肘非零基准 (−13°, 17°, 29°) 上写入 (−6°, 8°, 41°)。实际旋转与绝对值模型误差小于 0.00001°。把欧拉分量差当作相对旋转并前乘、后乘旧四元数，误差分别为约 4.95°、5.97°。连续链先改右肩，再改右肘，保存了非零起点、中间帧、最终组合帧以及恢复帧。这些角度属于控制输入，解剖角度另行定义。[非零基准](snapshots/fk_nonzero_reference.json) · [肩部中间帧](snapshots/fk_chain_shoulder.json) · [肩肘组合帧](snapshots/fk_chain_shoulder_elbow.json)

## P0 · 根变换后的 IK 写入与反馈

测试副本从基准沿世界轴移动 (0.17, 0.06, −0.12)，根引导器写入 (8°, 32°, −6°)，随后只启用 RightArm IK。右手记录分别保留 GuideObject 写入端、求解器目标和实际手腕。此处前两者指向同一个运行时 Transform，手腕是另一个 Transform。nonconnect=false，explicit guide parent 为 null，使用实际目标父对象的局部空间。写入方法为 target.parent.InverseTransformPoint(desiredWorldPoint)，再将结果写入 ChangeAmount.pos。父矩阵乘原始读回值预测实际目标位置，四组最大误差约 1.69×10⁻⁷ Unity 单位。程序集也记录了 nonconnect=true 且显式父存在的 TransformPoint 分支，此角色未实测触发该分支。[变换后 IK 基准及目标父矩阵](evidence/observations/ik_transformed_reference.json) · [程序集指令](evidence/control-implementation.txt)

| 写入的世界位移 | 等待帧数 | 最终手腕距求解目标 |
| --- | ---: | ---: |
| (+0.04, 0, 0) | 45 | 0.008736 |
| (0, +0.04, 0) | 45 | 0.000928 |
| (0, 0, +0.04) | 45 | 0.000928 |
| (−0.03, +0.035, +0.025) | 45 | 0.000928 |

数值单位均为 Unity unit。每次写回原始输入后，引导和求解目标的位置恢复到约 10⁻⁷ Unity 单位。+X 恢复后，下一次写入前手腕仍离原目标 0.069017，且随后两次开始前也读到了相同偏差。将后续末端位移视为相同初态下的线性响应会丢掉这段状态差。原始操作中分别保存了每次写入前的实际手腕、目标、结果和恢复后的引导状态。偏差根因及持久时间未独立测定。结束 IK 并恢复副本后，跟踪关节才回到原位。[逐项写入、误差和原始读回](calibration.json) · [组合目标画面](evidence/viewport/ik_right_hand_combined.png)

## P0 · 控制器对应

输出了 30 项运行时对象对应，14 项经实际写入验证，16 项记录为暂定。FK 响应验证包括双肩、双肘、双腕、双膝、躯干和头。IK 响应验证涵盖双手及双足链。双足 IK 的实际末端绑定在 cf_j_leg03_L/R 踝 Transform，cf_j_foot_L/R 是其下游的足骨，另有独立 FK 条目。左右髋、踝的 FK 和其余 IK 条目通过实际对象关联及模式帧核对，未做逐条干预。每条记录保存会话内骨骼路径、引导 ID、组掩码、模式快照、目标及响应证据。[控制器对应表](controller_mapping.json)

## P1 · 人体参考、绑定与碰撞几何

- 从双肩差向量取右向，骨盆到头的向量去掉右向分量后取上向，前向的符号由正脸画面与相机侧确认。原地和变换后两个姿态中，将三轴投到实际骨盆去缩放的旋转参考系，最大差约 0.000024°。两帧的 4×4 参考变换与原始骨盆矩阵见标定记录。已有的原生轴到 KKAI 世界轴约定见第二阶段报告。[参考系数据](calibration.json) · [基准画面](evidence/viewport/baseline.png)
- 双膝各测局部 +X 12°。以髋、膝、踝实际位置构成的膝内角由约 180° 减至 168°，小腿远端相对膝向后约 0.08037 Unity 单位。本姿态下正屈曲符号有直接几何证据。肘部正屈曲轴、掌面法线、指尖方向和通用关节限位缺少可靠的三维标志或姿态对照，仍为未知。[双膝测量](calibration.json) · [右膝画面](evidence/viewport/fk_control_right_knee.png)
- 读取 50 个蒙皮渲染器的 2,000 条原始 Mesh.bindposes，并按 renderer.bones 逐索引关联。原始矩阵把网格绑定空间映到对应骨骼绑定空间。仅对同一渲染器内同时存在实际直接父骨骼的索引计算候选局部矩阵 parentBind · inverse(childBind)。1,009 个可比较索引中，552 个与当前 T 形局部矩阵的最大元素差超过 10⁻⁴。部分比较来自共享骨骼的不同渲染器，次数为网格索引级统计。整套人物绑定零位和米制比例仍为 null。[原始绑定矩阵](evidence/bindposes.json)
- 副本角色中有 41 个启用的 Outside DynamicBoneCollider，角色范围内记录 916 条 Dynamic Bone 消费登记。19 个 Unity 原生碰撞组件在此角色帧中禁用。角色中未观察到 Inside 类型，独立临时对象上分别调用了 Outside 与 Inside 分支。J694 映射缺少可识别对象证据。现有登记只覆盖枚举到的模拟消费者。[角色碰撞清单](colliders.json)

临时几何对象使用本地 Y 胶囊，Radius=0.1、Height=0.4。下表的半径和半高以 Unity unit 计，原生半径和半高由 Collider.Raycast 测得，动态半径和端部通过 Collide 反馈验证。

| 宿主缩放 | 原生胶囊半径／轴向半高 | 原生球半径 | Dynamic Bone 半径／Inside 轴向输出 |
| --- | ---: | ---: | ---: |
| (1, 1, 1) | 0.100／0.200 | 0.100 | 0.100／0.250 |
| (2, 2, 2) | 0.200／0.400 | 0.200 | 0.200／0.500 |
| (2, 3, 4) | 0.400／0.600 | 0.400 | 0.400／0.850 |
| (4, 3, 2) | 0.400／0.600 | 0.400 | 0.200／0.650 |

此次采样支持原生胶囊在测试范围内按横向最大尺度缩放半径、按 Y 尺度缩放本地总高，原生球用最大轴尺度。Dynamic Bone 半径继续符合 R×abs(lossyScale.z)，端点按完整 TransformPoint 计算。测试覆盖正的对角父缩放，剪切、镜像、退化胶囊和其他原生胶囊轴向仍未测量。[独立几何探针](evidence/geometry_probe.json)

## 恢复与复现

正式批次前的一次预检查把角色内部树节点计入了附挂对象，因此在复制前停止。修正后按 Studio 对象父引用识别独立附挂对象，正式实验完成。最终核对 141 条控制器的参数和条目状态、根输入与 FK/IK 开关均恢复。跟踪关节的最大世界位置差为 0，最大旋转差小于 0.000003°。副本发饰链仍有约 0.00836 Unity unit 的动态位移残差，随后副本被移除。原角色重新选中且可见，根原始输入和 Studio 对象键集合与实验前相同。Runtime Unity Editor 的 F12 设置和配置 SHA-256 与实验前一致。实验未写回角色卡或场景。[清理与原角色核对](evidence/cleanup.json) · [最终副本帧](snapshots/final_restored.json) · [采集与一次性调用说明](collector/README.md)


# KN-003 — 人体骨骼树与正向运动学

对应论文 2.3；实验 [EXP-003](../../experiments/exp003_forward_kinematics.py)。

## 模型约定

内部右手系 X 右、Y 前、Z 上；列向量；长度 m，旋转理论采用 rad，实验输入角度为 deg。树有唯一根节点，每个非根节点有唯一父节点，父节点先于子节点计算。此处假定刚性骨段、固定局部偏移、无缩放、无 IK 或闭链约束。

## 数学表达

- 静止变换 `T_rest[i] = [R_rest[i], offset[i]; 0, 1]`。
- 姿态旋转 Q 在骨骼静止局部轴中表达：`T_local[i] = T_rest[i] @ diag(Q[i], 1)`，即局部旋转 `R_rest[i] @ Q[i]`，局部平移保持不变。
- 根节点世界变换作为已知输入；非根节点 `T_world[i] = T_world[parent[i]] @ T_local[i]`。
- 位置：`p_world[i] = p_world[parent] + R_world[parent] @ offset[i]`。
- 朝向：`R_world[i] = R_world[parent] @ R_local[i]`。
- 逆向恢复局部变换：`T_local[i] = inv(T_world[parent]) @ T_world[i]`。这不是逆向运动学求解。
- 局部旋转只可能影响自身朝向及后代的位姿，非后代节点不受影响；自身参考点的位置固定。所有固定父子偏移的长度保持不变。

## EXP-003 实验

八节点双臂树，所有静止旋转为 I，根变换为 I。胸廓偏移 (0,0,0.45)，右/左肩偏移 (+/-0.18,0,0)，肘、腕偏移 (0,0.25,0)。右手局部 +Z 定义为掌面法线。四个累加工况：静止、右肩绕局部 Z -90 度、再令右肘绕局部 X +90 度、再令右腕绕局部 Y +90 度。肘腕位置与掌面法线和手算预测比较；检查骨段长度、局部变换恢复、左臂分支及祖先不受影响。容差 1e-12（位置/长度 m，方向及旋转矩阵分量无量纲；矩阵平移分量以 m 计）。参考环境通过，本机结果待记录。

这些约定是简化模型，不是 Koikatu 骨骼轴向、实际控制接口或解剖自由度的测量结果。尚未验证非单位静止旋转及缩放。

## 参考

- Lynch & Park, Modern Robotics, Chapters 2–4：https://modernrobotics.northwestern.edu/chapters/chapter4/ 。教材开链 PoE 与本文树形局部变换递推是不同表达方式。
- Buss, Introduction to Inverse Kinematics, §2 (2009)。

## EXP-003 本机实验结论（2026-11-27）

实验状态：PASS

| 评价指标 | 最大误差 |
|---|---:|
| 关节位置误差（m） | 2.29e-16 |
| 掌面法线误差 | 6.66e-16 |
| 骨段长度误差（m） | 1.67e-16 |
| 局部变换恢复误差 | 1.11e-16 |
| 独立分支变换误差 | 0 |

实验验证了骨骼树的递归变换、父子变换传递、
骨段长度不变性、局部变换恢复及独立分支关系。

实验程序：experiments/exp003_forward_kinematics.py
原始结果：experiments/exp003_result.txt


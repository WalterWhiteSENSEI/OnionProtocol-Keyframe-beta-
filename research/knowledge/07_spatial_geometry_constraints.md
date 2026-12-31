# KN-007 人体空间几何与物理约束

对应论文 2.7，实验 EXP-007。

- 几何代理：骨骼局部的球体、胶囊体随刚体变换进入世界空间；半径需按人物标定。
- 点到线段：投影参数 t=clip((p-a)·(b-a)/||b-a||²,0,1)，退化线段按点处理。
- 双线段：在参数方形 [0,1]² 上最小化两点平方距离。计算无约束最小二乘候选和四条边上的最小值，选择最小者。
- 胶囊间隙 g=d_axis-r1-r2；正值分离，零相切，负值重叠。负值不是一般网格穿透深度。
- 过滤相邻、设计上允许重叠的代理对；本实验只检测 torso-upper、torso-forearm、torso-hand、upper-hand 四对。
- 接触目标可用 0≤g≤epsilon 近似，或软目标 (g-g_target)²；接触不等于接触力平衡。
- 静态支撑：c=sum(m_i*c_i)/sum(m_i)，水平支撑面上以 CoM 竖直投影是否落在接触点凸包内为静态抗倾覆几何判据。需独立考虑摩擦、关节力矩及外力；不作为动态平衡证明。
- EXP-007 对同一双链 IK 目标以 0.5° 采样肘部可行位置圆，选取四个检测对最小间隙最大的采样姿态。不是连续全局最优，不验证完整人体或实际游戏骨骼。

## 资料
- Ericson, Real-Time Collision Detection (2005), §§5.1.2, 5.1.9. https://www.routledge.com/Real-Time-Collision-Detection/Ericson/p/book/9781558607323
- Drake InverseKinematics: https://drake.mit.edu/doxygen_cxx/classdrake_1_1multibody_1_1_inverse_kinematics.html
- Bretl & Lall, Testing Static Equilibrium for Legged Robots (2008), IEEE Transactions on Robotics 24(4), 794–807.

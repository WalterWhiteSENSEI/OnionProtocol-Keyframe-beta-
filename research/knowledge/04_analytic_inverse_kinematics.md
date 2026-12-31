# KN-004 双骨骼链解析逆向运动学

对应论文：2.4 人体逆向运动学与关节构型求解（解析部分）

参考：Lynch & Park, Modern Robotics, Chapter 6；Buss, Introduction to Inverse Kinematics, 2009, Section 2。

## 模型

右手坐标系：X 右、Y 前、Z 上，长度 m。肩 S、肘 E、腕 H；上臂长度 L1、前臂长度 L2 固定且为正。当前模型不考虑人体关节限位、碰撞或腕部目标朝向。

任务映射 f(q) = wrist(q)。IK 解是满足 f(q)=target 的构型集合，而不是必然唯一的逆函数。

## 几何解析解

令 d=||H-S||，a=(H-S)/d（d>0）。几何可达条件：

$$|L_1-L_2|\le d\le L_1+L_2.$$

$$x=\frac{L_1^2-L_2^2+d^2}{2d},\quad C=S+xa,\quad r=\sqrt{L_1^2-x^2}.$$

令 u 垂直于 a 且为单位向量，v=a×u：

$$E(\varphi)=C+r(u\cos\varphi+v\sin\varphi).$$

正常相交时肘部位置解为圆，边界相切时为一点。d=0 且 L1=L2 时为球面；d=0 且不等长时无解。

肘屈曲角（伸直为零）：

$$\theta=\arccos\frac{d^2-L_1^2-L_2^2}{2L_1L_2}.$$

## Pole direction 选解

给定同一参考系中的方向向量 b，将其投影到垂直于 a 的平面：

$$b_\perp=b-(a\cdot b)a,\quad E=C+r\frac{b_\perp}{\|b_\perp\|}.$$

若 b 与 a 平行或 b 为零，不能用它选择圆上的位置。直臂/完全折叠处 r=0，肘位置已确定但弯曲平面退化。

## FK 重建

对于非共线的解，令 A=(E-S)/L1、B=(H-E)/L2，X=(A×B)/||A×B||，Z=X×A。

肩旋转矩阵 Rs=[X,A,Z]；肘部局部旋转 Re=Rx(theta)，静止骨段沿 +Y。用 E'=S+Rs(0,L1,0)，H'=E'+Rs Re(0,L2,0) 验证位置目标。该构型不规定手掌朝向，不能当作真实人体解剖关节映射。

## 实验

程序：`experiments/exp004_analytic_ik.py`，NumPy、SciPy。

A–C：相同目标、不同 pole；D/G：伸直与折叠边界；E/F：外部与内部不可达；H：重合等长；I：平行 pole；J：非轴对齐不等长。容差 1e-12，长度与位置以 m 计。仅非共线解执行 FK 重建。

状态：参考环境已运行 PASS，本机待复核。边界按数值容差分类，不验证真实人体可达性或 LLM 准确率。

## EXP-004 本机实验结论（2026-11-28）

实验状态：PASS

| 评价指标 | 最大误差 |
|---|---:|
| 骨段长度误差（m） | 8.33e-17 |
| 理论肘部位置误差（m） | 6.21e-17 |
| FK 重建误差（m） | 8.89e-17 |

全部十组实验工况符合理论预测。

验证内容：
- 双骨骼链几何可达性。
- 肘关节位置解的多解性。
- 弯曲方向与肘部位置选解。
- 退化构型与选解条件失效。
- 不等长骨段与一般三维空间目标。
- 正常非共线构型的 IK-FK 重建一致性。

研究限制：
尚未引入人体解剖关节限制、碰撞约束与末端朝向约束。

实验程序：experiments/exp004_analytic_ik.py
原始结果：experiments/exp004_result.txt


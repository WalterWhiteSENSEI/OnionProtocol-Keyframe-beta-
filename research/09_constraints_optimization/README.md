# 09 约束与优化

[研究索引](../_catalog/research_index.md) · [缺口清单](../_catalog/gaps.md) · [规划 v0.1](../_catalog/README_plan_v0.1.md) · [逐文件索引](../_catalog/index.jsonl)

**约束冲突或临近奇异位形时如何判定求解成功？**

有数值实现及回归记录，保证范围限于已测工况。

## 已有证据与适用范围

原稿 §2.5–2.6、EXP-005/006 有多目标、奇异和超界样本。早期 test_unreachable_and_soft_priority 留有失败，V0.2.1 记录硬目标修正与历史 66 项回归通过。

## 术语、公式与假设

KN-005 的位置误差 e=x目标−f(q)，阻尼步 Δq=Jᵀ(JJᵀ+λ²I)⁻¹e，λ>0。实现宜解线性方程。q 可为 rad，位置为 m 或 U。规划 §7 要求按各自尺度归一化，每个硬目标独立检查 ‖rⱼ‖≤εⱼ。

## 语义映射建议

“保持脚不动，尽量伸手”需要将足部约束与手部偏好分开，保留权重、活动通道、容差和未满足原因。

## 尚待核实

局部收敛无法证明全局可行性。多目标尺度、权重来源、连续时间穿透与不可行解释缺系统基准。

## 下一次验证建议

重用超界、奇异、双目标与冲突样本，分别登记终止原因、各硬目标残差、软代价、迭代次数及失败时原状态。测试容差两侧的边界。

## 原文、实现与证据入口

|原位文件|主题|定位|
|---|---|---|
|[Buss_Introduction_to_Inverse_Kinematics.pdf](../references/README.md)|REF-002 原文 · Introduction to Inverse Kinematics with Jacobian Transpose, Pseudoinverse and Damped Least Squares methods|PDF 1 题名与版本 · PDF 4–12 §§2–6，伪逆、阻尼与奇异值|
|[05_numerical_inverse_kinematics.md](../knowledge/05_numerical_inverse_kinematics.md)|雅可比与阻尼最小二乘|原稿 §2.5 · 数学模型|
|[constraints.py](../../src/python/kkai/constraints.py)|边界求解与支撑余量|L5 solve_bounded · L13 center_of_mass|
|[motion_solver.py](../../src/python/kkai/motion_solver.py)|硬软目标和独立验收|L13 Goal · L22 __post_init__|
|[exp005_report.md](../../experiments/exp005_report.md)|EXP-005 · 雅可比与阻尼最小二乘|运行 · 模型与参数|
|[exp006_report.md](../../experiments/exp006_report.md)|EXP-006 · 关节活动范围与约束 IK|模型与工况 · 图像与数据|
|[offline-regression.txt](../../GameDate/motion_bridge_master/evidence/offline-regression.txt)|运动离线回归及失败证据|14 lines|
|[motion_v021_regression.txt](../../docs/evidence/motion_v021_regression.txt)|Motion V0.2.1 离线回归日志|71 lines|

## 跨领域关联

- [01 骨骼运动学](../01_skeleton_kinematics/README.md)　逆解候选
- [08 物理与交互](../08_physics_interaction/README.md)　接触约束
- [02 参数化K帧与时间](../02_keyframes_temporal/README.md)　区间优化
- [13 实验与评估](../13_evaluation/README.md)　失败样本

## 本类归档

主类 21 项，交叉收录 76 项。按逐文件索引中的 09_constraints_optimization 查询两类记录。

<details>
<summary>REF-002 原文 · Introduction to Inverse Kinematics with Jacobian Transpose, Pseudoinverse and Damped Least Squares methods · 1 项</summary>

- [research/references/papers/Buss_Introduction_to_Inverse_Kinematics.pdf](../references/README.md)　SRC-7C374FE8D36D

</details>

<details>
<summary>REF-002 逐页提取语料 · Introduction to Inverse Kinematics with Jacobian Transpose, Pseudoinverse and Damped Least Squares methods · 1 项</summary>

- [research/corpus/raw/Buss_Introduction_to_Inverse_Kinematics.jsonl](../corpus/README.md)　SRC-0BE6029D2B0E

</details>

<details>
<summary>硬软目标和独立验收 · 1 项</summary>

- [src/python/kkai/motion_solver.py](../../src/python/kkai/motion_solver.py)　SRC-B2ADB3C7A227

</details>

<details>
<summary>边界求解与支撑余量 · 1 项</summary>

- [src/python/kkai/constraints.py](../../src/python/kkai/constraints.py)　SRC-3AFAB21CB44F

</details>

<details>
<summary>雅可比与阻尼最小二乘 · 1 项</summary>

- [research/knowledge/05_numerical_inverse_kinematics.md](../knowledge/05_numerical_inverse_kinematics.md)　SRC-61A729E0150F

</details>

<details>
<summary>EXP-005 · 雅可比与阻尼最小二乘 · 16 项</summary>

- [experiments/exp005_numerical_ik.py](../../experiments/exp005_numerical_ik.py)　SRC-EB0B8B34DB1D
- [experiments/exp005_report.md](../../experiments/exp005_report.md)　SRC-4550ED05A050
- [experiments/exp005_result.txt](../../experiments/exp005_result.txt)　SRC-40A825FDC714
- [experiments/figures/exp005/A_reachable.html](../../experiments/figures/exp005/A_reachable.html)　SRC-BC4969B7C77E
- [experiments/figures/exp005/A_reachable_3d.png](../../experiments/figures/exp005/A_reachable_3d.png)　SRC-C60FB071442F
- [experiments/figures/exp005/A_reachable_convergence.png](../../experiments/figures/exp005/A_reachable_convergence.png)　SRC-9994F00302A9
- [experiments/figures/exp005/B_near_extension.html](../../experiments/figures/exp005/B_near_extension.html)　SRC-52B4D8D454D3
- [experiments/figures/exp005/B_near_extension_3d.png](../../experiments/figures/exp005/B_near_extension_3d.png)　SRC-04C02F5CD888
- [experiments/figures/exp005/B_near_extension_convergence.png](../../experiments/figures/exp005/B_near_extension_convergence.png)　SRC-62BFF1D40504
- [experiments/figures/exp005/C_outside.html](../../experiments/figures/exp005/C_outside.html)　SRC-5574902A3C29
- [experiments/figures/exp005/C_outside_3d.png](../../experiments/figures/exp005/C_outside_3d.png)　SRC-9837EE615871
- [experiments/figures/exp005/C_outside_convergence.png](../../experiments/figures/exp005/C_outside_convergence.png)　SRC-6A286E105A60
- [experiments/figures/exp005/D_singular.html](../../experiments/figures/exp005/D_singular.html)　SRC-0E95D090008C
- [experiments/figures/exp005/D_singular_3d.png](../../experiments/figures/exp005/D_singular_3d.png)　SRC-47286C5EA107
- [experiments/figures/exp005/D_singular_convergence.png](../../experiments/figures/exp005/D_singular_convergence.png)　SRC-297570C3D3AC
- [experiments/figures/exp005/history.json](../../experiments/figures/exp005/history.json)　SRC-F71171FD7F1B

</details>

# KN-006 人体解剖运动学与关节约束

对应论文 2.6，实验 EXP-006。

## 文献依据

- Wu et al. (2002), ISB joint coordinate systems, Part I: ankle, hip and spine. https://pubmed.ncbi.nlm.nih.gov/11934426/
- Wu et al. (2005), ISB joint coordinate systems, Part II: shoulder, elbow, wrist and hand. https://pubmed.ncbi.nlm.nih.gov/15844264/
- Holzbaur, Murray & Delp (2005), A model of the upper extremity for simulating musculoskeletal surgery and analyzing neuromuscular control. https://pubmed.ncbi.nlm.nih.gov/16078622/
- Normative values and affecting factors for the elbow range of motion (2019). https://pubmed.ncbi.nlm.nih.gov/31210794/
- CDC joint range of motion reference data: https://archive.cdc.gov/www_cdc_gov/ncbddd/jointrom/index_1715172647.html

## 数学模型

沿用右手参考系 X 右、Y 前、Z 上，长度 m，内部角度 rad。

骨骼局部参考系与解剖参考系的固定映射 C_i = R_JiAi，R_WAi = R_WJi C_i。父子解剖相对朝向 R_ApAi = C_p^T R_Wp^T R_Wi C_i。解剖角提取需另指定零位及关节参数化；游戏实际映射待验证。

单自由度关节使用区间 q_min <= q <= q_max。多自由度关节可能存在耦合限位，独立区间只是近似。对于等长双骨段 L=0.25 m，肩腕距离 d=2L cos(theta/2)（theta 属于 [0,pi]）。实验设定屈曲上限 140 度时，d_min=0.171010072 m。此角度仅为实验假设，不是医学标准。

使用 scipy.optimize.least_squares 求带边界的非线性最小二乘问题。两个实验组肩部 yaw、pitch 均为 [-90,90] 度，肘部对照组为 [-180,180] 度，约束组为 [0,140] 度。对照组并非所有关节均无约束。

腕部单目标残差 r=p_H-p_H*；双目标残差 r=[p_E-p_E*,p_H-p_H*]。优化器终止与任务达标分别判定。具体模型与运行说明见 experiments/exp006_report.md。

当前结论仅限简化骨架和实验假设：限制关节角度会缩小可达集合，末端位置相同不代表肘部构型相同。未建模肩部轴向旋转、关节耦合、碰撞或真实游戏骨骼。尚未验证 LLM 准确率。

# 原始文献索引

| ID | 文献 | 本地路径（相对本目录） | 版本与页数 | 研究方向 |
|---|---|---|---|---|
| REF-001 | Lynch & Park, Modern Robotics: Mechanics, Planning, and Control | `骨骼运动学/REF-001 现代机器人学（Lynch 与 Park）.pdf` | 2017 年初版，2019-12-30 更新的第一版预印本，644 页 | 刚体运动、构型、FK/IK |
| REF-002 | Samuel R. Buss, Introduction to Inverse Kinematics with Jacobian Transpose, Pseudoinverse and Damped Least Squares Methods | `约束与优化/REF-002 逆运动学入门（Buss）.pdf` | 2009-10-07，19 页，未正式出版的技术报告 | 雅可比矩阵、伪逆、DLS |
| REF-003 | Delmas et al., PoseScript: Linking 3D Human Poses and Natural Language | `姿态语义与自然语言/REF-003 PoseScript 三维姿态描述.pdf` | arXiv:2210.11795v3，2024-09-10，25 页 | posecodes、姿态语义 |
| REF-004 | Delmas et al., PoseFix: Correcting 3D Human Poses with Natural Language | `姿态语义与自然语言/REF-004 PoseFix 三维姿态修正.pdf` | arXiv:2309.08480v2，2024-01-17，15 页 | 姿态差异、自然语言编辑 |

## 来源

- REF-001: https://modernrobotics.northwestern.edu/ ; Chapter 3: https://modernrobotics.northwestern.edu/chapters/chapter3/ ; PDF: https://hades.mech.northwestern.edu/images/2/25/MR-v2.pdf
- REF-002: https://math.ucsd.edu/~sbuss/ResearchWeb/ikmethods/iksurvey.pdf
- REF-003: https://arxiv.org/abs/2210.11795v3 ; DOI: 10.1109/TPAMI.2024.3407570
- REF-004: https://arxiv.org/abs/2309.08480v2

## 按研究问题找文献

- **骨骼运动学**　用 REF-001 核对刚体变换、正向运动学和逆解。对应[空间数学](../研究领域/00%20空间数学.md)和[骨骼运动学](../研究领域/01%20骨骼运动学.md)。
- **约束与优化**　用 REF-002 对照雅可比转置、伪逆和阻尼最小二乘法。对应[数值逆运动学](../数学推导/05%20数值逆运动学.md)。
- **姿态语义与自然语言**　REF-003 描述单个姿态，REF-004 描述两个姿态之间的修改。对应[姿态语义](../数学推导/08%20姿态语义.md)和[题库实验](../实验/README.md)。

每份 PDF 和同名 JSONL 放在同一个学科目录，原文和逐页语料保留在采集机。新增材料沿用 REF 编号，记录作者、版本、来源和可复查页码。[逐页语料说明](逐页语料说明.md) · [703 页对照](../资料索引/文献页码对照.jsonl) · [待补全文的引用](../资料索引/待补全文的引用.jsonl)

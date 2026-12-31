# 原始文献索引

| ID | 文献 | 本地路径（相对本目录） | 版本与页数 | 研究方向 |
|---|---|---|---|---|
| REF-001 | Lynch & Park, Modern Robotics: Mechanics, Planning, and Control | `textbooks/Lynch_Park_Modern_Robotics.pdf` | 2017 年出版；本地下载为 MR-v2 预印本，644 PDF 页（本地报告，封面版本待核） | 刚体运动、构型、FK/IK |
| REF-002 | Samuel R. Buss, Introduction to Inverse Kinematics with Jacobian Transpose, Pseudoinverse and Damped Least Squares Methods | `papers/Buss_Introduction_to_Inverse_Kinematics.pdf` | 2009-10-07，19 页，未正式出版的技术报告 | 雅可比矩阵、伪逆、DLS |
| REF-003 | Delmas et al., PoseScript: Linking 3D Human Poses and Natural Language | `papers/Delmas_2022_PoseScript.pdf` | arXiv:2210.11795v3，2024-09-10，25 页 | posecodes、姿态语义 |
| REF-004 | Delmas et al., PoseFix: Correcting 3D Human Poses with Natural Language | `papers/Delmas_2023_PoseFix.pdf` | arXiv:2309.08480v2，2024-01-17，15 页 | 姿态差异、自然语言编辑 |

## 来源

- REF-001: https://modernrobotics.northwestern.edu/ ; Chapter 3: https://modernrobotics.northwestern.edu/chapters/chapter3/ ; PDF: https://hades.mech.northwestern.edu/images/2/25/MR-v2.pdf
- REF-002: https://math.ucsd.edu/~sbuss/ResearchWeb/ikmethods/iksurvey.pdf
- REF-003: https://arxiv.org/abs/2210.11795v3 ; DOI: 10.1109/TPAMI.2024.3407570
- REF-004: https://arxiv.org/abs/2309.08480v2

## 管理方式

`textbooks/` 教材；`papers/` 论文；`standards/` 标准；`documentation/` 官方技术文档。保持现有 PDF 文件名，以免破坏语料来源路径。新增文献时补充编号、版本、文件路径、来源与研究价值。PDF 与全文提取语料不纳入 Git。

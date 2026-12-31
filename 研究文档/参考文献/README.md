# 原始文献索引

| ID | 文献 | 本地路径（相对本目录） | 版本与页数 | 研究方向 |
|---|---|---|---|---|
| REF-001 | Lynch & Park, Modern Robotics: Mechanics, Planning, and Control | `骨骼运动学/REF-001 现代机器人学（Lynch 与 Park）.pdf` | 2017 年初版，2019-12-30 更新的第一版预印本，644 页 | 刚体运动、构型、FK/IK |
| REF-002 | Samuel R. Buss, Introduction to Inverse Kinematics with Jacobian Transpose, Pseudoinverse and Damped Least Squares Methods | `约束与优化/REF-002 逆运动学入门（Buss）.pdf` | 2009-10-07，19 页，未正式出版的技术报告 | 雅可比矩阵、伪逆、DLS |
| REF-003 | Delmas et al., PoseScript: Linking 3D Human Poses and Natural Language | `姿态语义与自然语言/REF-003 PoseScript 三维姿态描述.pdf` | arXiv:2210.11795v3，2024-09-10，25 页 | posecodes、姿态语义 |
| REF-004 | Delmas et al., PoseFix: Correcting 3D Human Poses with Natural Language | `姿态语义与自然语言/REF-004 PoseFix 三维姿态修正.pdf` | arXiv:2309.08480v2，2024-01-17，15 页 | 姿态差异、自然语言编辑 |
| REF-005 | Davide Gadia、Vincenzo Lombardo、Dario Maggiorini、Antonio Natilla，Implementing Many-Lights Rendering with IES-Based Lights | `灯光与光影/REF-005 基于 IES 配光的多光源渲染.pdf` | Applied Sciences 14(3), 1022，2024-01-25，15 页 | 灯具配光、方向采样 |
| REF-006 | Guoqian Ren、Chengzheng Huang、Tengxiang Su，From Building Deliverables to Open Scene Description: A Pipeline for Lifecycle 3D Interoperability | `材质与环境/REF-006 开放场景描述中的材质与贴图映射.pdf` | Buildings 15(24), 4503，2025-12-12，19 页 | IFC 转 USD、材质绑定 |
| REF-007 | Bartlomiej Wronski，GPU-Friendly Laplacian Texture Blending | `材质与环境/REF-007 面向 GPU 的拉普拉斯贴图混合.pdf` | JCGT 14(1), 21–39，2025-02-19，19 页 | 实时纹理混合、接缝和细节保持 |

## 来源

- REF-001: https://modernrobotics.northwestern.edu/ ; Chapter 3: https://modernrobotics.northwestern.edu/chapters/chapter3/ ; PDF: https://hades.mech.northwestern.edu/images/2/25/MR-v2.pdf
- REF-002: https://math.ucsd.edu/~sbuss/ResearchWeb/ikmethods/iksurvey.pdf
- REF-003: https://arxiv.org/abs/2210.11795v3 ; DOI: 10.1109/TPAMI.2024.3407570
- REF-004: https://arxiv.org/abs/2309.08480v2
- REF-005　[期刊页](https://doi.org/10.3390/app14031022) · [出版方 PDF](https://mdpi-res.com/d_attachment/applsci/applsci-14-01022/article_deploy/applsci-14-01022.pdf) · © 2024 作者，首页 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
- REF-006　[期刊页](https://doi.org/10.3390/buildings15244503) · [出版方 PDF](https://mdpi-res.com/d_attachment/buildings/buildings-15-04503/article_deploy/buildings-15-04503.pdf) · © 2025 作者，首页 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
- REF-007　[期刊页](https://jcgt.org/published/0014/01/02/) · [出版方 PDF](https://jcgt.org/published/0014/01/02/paper.pdf) · © 2025 Bartlomiej Wronski，末页 [CC BY-ND 3.0](https://creativecommons.org/licenses/by-nd/3.0/)。分享时保留署名和原版，逐页提取用于本地检索。

## 按研究问题找文献

- **骨骼运动学**　用 REF-001 核对刚体变换、正向运动学和逆解。对应[空间数学](../研究领域/00%20空间数学.md)和[骨骼运动学](../研究领域/01%20骨骼运动学.md)。
- **约束与优化**　用 REF-002 对照雅可比转置、伪逆和阻尼最小二乘法。对应[数值逆运动学](../数学推导/05%20数值逆运动学.md)。
- **姿态语义与自然语言**　REF-003 描述单个姿态，REF-004 描述两个姿态之间的修改。对应[姿态语义](../数学推导/08%20姿态语义.md)和[题库实验](../实验/README.md)。

- **灯光与光影**　REF-005 第 5–7 页 §3 和第 10–11 页图 5 讨论灯具按方向分配光强。IES 的方向权重与 Unity 的受光层位掩码分别处理。工作室物体是否具备受光条件，见[掩码复算](../实验/灯光与材质/交接.md)。
- **材质与环境**　REF-006 第 9–10 页 §3.2.3 和第 13–14 页 §4.2 可用于区分材质属性、贴图资源与绑定对象。IFC 到 USD 的类级绑定用于对照，ME 槽位和撤销行为以[插件和实测](../实验/灯光与材质/交接.md)为准。
- **实时着色**　REF-007 第 5 页图 3、第 8 页图 6 和第 14 页图 11 分别展示颜色接缝、分解层数及法线过渡。可对照 [PreviewToon.shader](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Resources/PreviewToon.shader) 第 56–66 行，固定底图、覆盖图和相机，比较 `_Under`、`_Over` 线性混合与多尺度混合的边界细节。透明裁切仍需单独检查。

每份 PDF 和同名 JSONL 放在同一个学科目录，原文和逐页语料保留在采集机。新增材料沿用 REF 编号，记录作者、版本、来源和可复查页码。[逐页语料说明](逐页语料说明.md) · [756 页对照](../资料索引/文献页码对照.jsonl) · [待补全文的引用](../资料索引/待补全文的引用.jsonl)

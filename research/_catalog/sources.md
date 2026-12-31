# 来源、版本与待补信息

[研究索引](research_index.md) · [本地书目链接](source_links.jsonl) · [逐文件缺项](metadata_gaps.jsonl) · [候选版本](version_candidates.jsonl) · [精确重复组](duplicate_groups.jsonl)

## 原始资料

总体规划来自用户指定的 %USERPROFILE%/Downloads/README.md，v0.1 草案。[逐字节副本](README_plan_v0.1.md) 的 SHA-256 为 845bd46a1f98da9d7f7fcf64765b7daf9ccdeaf1f7130c9d7f655c0b8e3260d6。旧版总 README（本地归档 navigation_before_merge.zip） 与 [原始设计](../../docs/research_proposal.md) 保留当时的范围。当前进度见 [项目首页](../../README.md)。

[Word 原稿](../../%E5%A6%82%E4%BD%95%E9%80%9A%E8%BF%87%E5%8F%82%E6%95%B0%E5%8C%96%E7%A9%BA%E9%97%B4%E8%A1%A8%E5%BE%81%E4%B8%8E%E4%BA%BA%E4%BD%93%E8%BF%90%E5%8A%A8%E5%AD%A6%E7%BA%A6%E6%9D%9F.docx) 署名行 WalterWhiteSensei1。正文以 1 标注机构。OOXML 修订计数 9，未发现可据此认定的正式稿版次。正文直接段落 1,102、顶层表格 71、数学对象 514、嵌图 43。公式对象中包括行内符号。物理页随排版变化，定位优先使用节号与 XML 块。


|原文 / 页数|作者与标题|本地版本|来源记录|
|---|---|---|---|
|[REF-001](../references/README.md) · 644|Kevin M. Lynch、Frank C. Park · Modern Robotics: Mechanics, Planning, and Control|2019-12-30 · updated first edition preprint|[原书 PDF](https://hades.mech.northwestern.edu/images/2/25/MR-v2.pdf) · [语料](../corpus/README.md)|
|[REF-002](../references/README.md) · 19|Samuel R. Buss · Introduction to Inverse Kinematics with Jacobian Transpose, Pseudoinverse and Damped Least Squares methods|2009-10-07 · online report|[来源](https://math.ucsd.edu/~sbuss/ResearchWeb/ikmethods/iksurvey.pdf) · [语料](../corpus/README.md)|
|[REF-003](../references/README.md) · 25|Ginger Delmas、Philippe Weinzaepfel、Thomas Lucas、Francesc Moreno-Noguer、Grégory Rogez · PoseScript: Linking 3D Human Poses and Natural Language|2024-09-10 · arXiv:2210.11795v3|[来源](https://arxiv.org/abs/2210.11795v3) · [语料](../corpus/README.md)|
|[REF-004](../references/README.md) · 15|Ginger Delmas、Philippe Weinzaepfel、Francesc Moreno-Noguer、Grégory Rogez · PoseFix: Correcting 3D Human Poses with Natural Language|2024-01-17 · arXiv:2309.08480v2|[来源](https://arxiv.org/abs/2309.08480v2) · [语料](../corpus/README.md)|

REF-001 封面明确标注 2019-12-30 更新版第一版预印本及 2017 年初版信息，文件来源名 MR-v2 保留。REF-002 按封面说明登记为互联网技术报告。REF-003 首页 DOI 10.1109/TPAMI.2024.3407570，并有 IEEE 再分发说明。REF-003/004 文件名年份与本地预印本版本日期分列。上述链接继承 [原始文献索引](../references/README.md)，本次核对本地封面及 [703 条逐页定位](corpus_pages.jsonl)。正文文本提取可能丢失公式、空格和图注，引用时回看 PDF。

## 笔记已有引用，项目内待补原文

|引用原记|出处|原链接|
|---|---|---|
|Wu et al. (2002), ISB joint coordinate systems, Part I: ankle, hip and spine.|[06_anatomical_joint_constraints.md](../knowledge/06_anatomical_joint_constraints.md) L7|[记录地址](https://pubmed.ncbi.nlm.nih.gov/11934426/)|
|Wu et al. (2005), ISB joint coordinate systems, Part II: shoulder, elbow, wrist and hand.|[06_anatomical_joint_constraints.md](../knowledge/06_anatomical_joint_constraints.md) L8|[记录地址](https://pubmed.ncbi.nlm.nih.gov/15844264/)|
|Holzbaur, Murray & Delp (2005), A model of the upper extremity for simulating musculoskeletal surgery and analyzing neuromuscular control.|[06_anatomical_joint_constraints.md](../knowledge/06_anatomical_joint_constraints.md) L9|[记录地址](https://pubmed.ncbi.nlm.nih.gov/16078622/)|
|Normative values and affecting factors for the elbow range of motion (2019).|[06_anatomical_joint_constraints.md](../knowledge/06_anatomical_joint_constraints.md) L10|[记录地址](https://pubmed.ncbi.nlm.nih.gov/31210794/)|
|CDC joint range of motion reference data:|[06_anatomical_joint_constraints.md](../knowledge/06_anatomical_joint_constraints.md) L11|[记录地址](https://archive.cdc.gov/www_cdc_gov/ncbddd/jointrom/index_1715172647.html)|
|Ericson, Real-Time Collision Detection (2005), §§5.1.2, 5.1.9.|[07_spatial_geometry_constraints.md](../knowledge/07_spatial_geometry_constraints.md) L15|[记录地址](https://www.routledge.com/Real-Time-Collision-Detection/Ericson/p/book/9781558607323)|
|Drake InverseKinematics:|[07_spatial_geometry_constraints.md](../knowledge/07_spatial_geometry_constraints.md) L16|[记录地址](https://drake.mit.edu/doxygen_cxx/classdrake_1_1multibody_1_1_inverse_kinematics.html)|
|Bretl & Lall, Testing Static Equilibrium for Legged Robots (2008), IEEE Transactions on Robotics 24(4), 794–807.|[07_spatial_geometry_constraints.md](../knowledge/07_spatial_geometry_constraints.md) L17|未记链接|
|Shoemake, 1985, Animating rotation with quaternion curves|[09_temporal_motion.md](../knowledge/09_temporal_motion.md) L3|[记录地址](https://doi.org/10.1145/325334.325242)|

以上 9 项来自 KN-006、007 及时序稿。[引用表](cited_only.jsonl) 保留原笔记行号。规划 §12 的 PBRT、OpenUSD、glTF、ACES、FACS、SceneCraft、SceneGPT、Reason-3D 仅列作后续查证入口。同名工作仍需核作者、版本与原始链接。

## 工程与观测来源

- [OnionProtocol 本地源码](../../OnionProtocol-Keyframe-beta-%28src%29/README.md) 的 Git 远端为 [本地配置记录](https://github.com/WalterWhiteSENSEI/OnionProtocol-Keyframe-beta-.git)，main 提交 44621fb4b47f70847d973460b43a5bb2c4a0eaeb。仓库标示 LicenseRef-MITNC-1.1，版权行 hazyshore，分项声明见 [LICENSE](../../OnionProtocol-Keyframe-beta-%28src%29/LICENSE) · [KKSceneTimelineInfo-NOTICE.txt](../../OnionProtocol-Keyframe-beta-/notices/KKSceneTimelineInfo-NOTICE.txt) · [SDK-NOTICES.txt](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/SDK-NOTICES.txt)。该许可记录限仓库上下文，其他资源或派生物的许可适用范围待逐项核查。
- 原始场景卡调查保留 [scene-index.json](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/scene-index.json) · [scenes.csv](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/scenes.csv) · [verified.json](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/verified.json)。118 张历史样本的原卡位于本次项目扫描范围之外。编号、哈希和汇总可查，原卡复算需要对应输入。
- [OBS-KK-001](../../interfaces/koikatu_collider_interface.md) 为 2026-11-29 用户截图与说明。截图可见胶囊，J694 运行时实例关联仍缺独立证据。
- 历史采集的真值范围以各批次 manifest、验证输出及会话 ID 为准。暂存、失败尝试和零行占位文件在索引中独立标记。

[成果和图表交接](../notes/results/交接.md) 按正文块和包内路径定位原稿图片。独立时序草稿的图 31 与原始 PNG 逐字节一致。原稿中的相似候选单列。

## 待补信息口径

逐文件未填外部 URL 1617 项，许可 unknown 1626 项，既无外部 URL 又无单独上下文路径 215 项。内部代码、原稿、汇总报告、暂存文件通常没有出版日期或网址。缺项表以字段是否填写计数，优先补足以下可追溯性问题。

|待查事项|涉及文件数|
|---|---|
|旧任务书日期或版本缺失|6|
|归档快照，原始生成批次需结合包内清单|7|
|暂存或早期会话，勿并入正式样本|647|
|场景调查或配置，涉及原卡的复算依赖项目外输入|18|
|署名声明，逐项适用范围待核|8|
|参考版本生成环境待核|6|
|历史结果运行环境与时间待核|7|
|用户观察有记录，原始场景和截图文件出处待核|1|
|原文许可范围待核|8|
|稿件日期、正式版次与图源待核|1|

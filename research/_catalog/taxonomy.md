# 目录映射与分类口径

[索引](research_index.md) · [逐文件归档计划](archive_plan.jsonl) · [全量清单](inventory.jsonl)

本次以项目根目录 D:/Code/KKAI 为相对路径原点。每份研究原件有一个主类，多类复用由 secondary_categories、related_ids 和知识卡串联。新规划副本单列为规划依据，下表统计当前逐文件索引。首次盘点数字见 [归档报告](archive_report.md)。

## 14 类与相邻研究问题

|入口|目录名|主类 / 交叉|下游或支撑领域|
|---|---|---|---|
|[00 空间数学](../00_spatial_math/README.md)|00_spatial_math|103 / 760|[01 骨骼运动学](../01_skeleton_kinematics/README.md)、[03 摄影机与构图](../03_camera_cinematography/README.md)、[04 灯光与光影](../04_lighting_optics/README.md)、[11 标准与引擎](../11_standards_engines/README.md)|
|[01 骨骼运动学](../01_skeleton_kinematics/README.md)|01_skeleton_kinematics|864 / 786|[00 空间数学](../00_spatial_math/README.md)、[08 物理与交互](../08_physics_interaction/README.md)、[09 约束与优化](../09_constraints_optimization/README.md)、[02 参数化K帧与时间](../02_keyframes_temporal/README.md)|
|[02 参数化K帧与时间](../02_keyframes_temporal/README.md)|02_keyframes_temporal|141 / 106|[01 骨骼运动学](../01_skeleton_kinematics/README.md)、[03 摄影机与构图](../03_camera_cinematography/README.md)、[08 物理与交互](../08_physics_interaction/README.md)、[11 标准与引擎](../11_standards_engines/README.md)|
|[03 摄影机与构图](../03_camera_cinematography/README.md)|03_camera_cinematography|41 / 48|[00 空间数学](../00_spatial_math/README.md)、[02 参数化K帧与时间](../02_keyframes_temporal/README.md)、[07 表情与视线](../07_expression_gaze/README.md)、[12 叙事与艺术](../12_narrative_art/README.md)|
|[04 灯光与光影](../04_lighting_optics/README.md)|04_lighting_optics|4 / 76|[00 空间数学](../00_spatial_math/README.md)、[03 摄影机与构图](../03_camera_cinematography/README.md)、[05 色彩与风格](../05_color_science/README.md)、[06 材质与环境](../06_material_rendering/README.md)|
|[05 色彩与风格](../05_color_science/README.md)|05_color_science|10 / 19|[04 灯光与光影](../04_lighting_optics/README.md)、[06 材质与环境](../06_material_rendering/README.md)、[12 叙事与艺术](../12_narrative_art/README.md)、[13 实验与评估](../13_evaluation/README.md)|
|[06 材质与环境](../06_material_rendering/README.md)|06_material_rendering|54 / 81|[04 灯光与光影](../04_lighting_optics/README.md)、[05 色彩与风格](../05_color_science/README.md)、[11 标准与引擎](../11_standards_engines/README.md)、[13 实验与评估](../13_evaluation/README.md)|
|[07 表情与视线](../07_expression_gaze/README.md)|07_expression_gaze|10 / 21|[01 骨骼运动学](../01_skeleton_kinematics/README.md)、[02 参数化K帧与时间](../02_keyframes_temporal/README.md)、[03 摄影机与构图](../03_camera_cinematography/README.md)、[12 叙事与艺术](../12_narrative_art/README.md)|
|[08 物理与交互](../08_physics_interaction/README.md)|08_physics_interaction|147 / 577|[01 骨骼运动学](../01_skeleton_kinematics/README.md)、[02 参数化K帧与时间](../02_keyframes_temporal/README.md)、[09 约束与优化](../09_constraints_optimization/README.md)、[13 实验与评估](../13_evaluation/README.md)|
|[09 约束与优化](../09_constraints_optimization/README.md)|09_constraints_optimization|21 / 76|[01 骨骼运动学](../01_skeleton_kinematics/README.md)、[08 物理与交互](../08_physics_interaction/README.md)、[02 参数化K帧与时间](../02_keyframes_temporal/README.md)、[13 实验与评估](../13_evaluation/README.md)|
|[10 LLM与智能体](../10_llm_agents/README.md)|10_llm_agents|29 / 47|[01 骨骼运动学](../01_skeleton_kinematics/README.md)、[09 约束与优化](../09_constraints_optimization/README.md)、[11 标准与引擎](../11_standards_engines/README.md)、[13 实验与评估](../13_evaluation/README.md)|
|[11 标准与引擎](../11_standards_engines/README.md)|11_standards_engines|247 / 939|[00 空间数学](../00_spatial_math/README.md)、[02 参数化K帧与时间](../02_keyframes_temporal/README.md)、[06 材质与环境](../06_material_rendering/README.md)、[10 LLM与智能体](../10_llm_agents/README.md)|
|[12 叙事与艺术](../12_narrative_art/README.md)|12_narrative_art|0 / 0|[02 参数化K帧与时间](../02_keyframes_temporal/README.md)、[03 摄影机与构图](../03_camera_cinematography/README.md)、[05 色彩与风格](../05_color_science/README.md)、[07 表情与视线](../07_expression_gaze/README.md)、[13 实验与评估](../13_evaluation/README.md)|
|[13 实验与评估](../13_evaluation/README.md)|13_evaluation|282 / 1102|[00 空间数学](../00_spatial_math/README.md)、[02 参数化K帧与时间](../02_keyframes_temporal/README.md)、[09 约束与优化](../09_constraints_optimization/README.md)、[10 LLM与智能体](../10_llm_agents/README.md)、[12 叙事与艺术](../12_narrative_art/README.md)|

## 旧目录的继续用途

|原位入口|内容与证据用途|
|---|---|
|[research/references](../references)|保留 REF 编号和 PDF 文件名|
|[research/corpus/raw](../corpus/README.md)|按 source 与 page 连接 PDF，物理页从 1 计数|
|[research/knowledge](../knowledge)|保留 KN-001–008 与时序草稿|
|[research/notes](../notes)|[成果与图表出处](../notes/results/交接.md) · [独立时序草稿](../notes/KKAI_2.9_从姿态到动作.docx)|
|[docs](../../docs)|课题、DEV 记录和历史回归证据|
|[interfaces](../../interfaces)|截图观察、字段草案|
|[experiments](../../experiments)|EXP-001–008 的程序、输出与图表|
|[data/synthetic](../../data/synthetic)|合成快照与 EXP-009 预备材料|
|[data/processed](../../data/processed)|实机派生、运动候选、对照题库|
|[GameDate](../../GameDate)|采集、程序集证据、各会话、旧包与中间状态|
|[src/python/kkai](../../src/python/kkai)|核心计算、查询、运动求解与工具|
|[scripts](../../scripts)|提取、复算、评测和登记程序|
|[tests](../../tests)|历史入口、数据依赖和回归定义|
|[OnionProtocol-Keyframe-beta-(src)/](../../OnionProtocol-Keyframe-beta-%28src%29)|已有软件框架和资产，按场景、模型、材质、预览关联性选入|
|[OnionProtocol-Keyframe-beta-/](../../OnionProtocol-Keyframe-beta-)|验证版、补丁、调查和许可|
|`research/_inbox`（本地）|新资料待识别入口，本轮留空|

## 逐文件字段

SRC- 后缀取规范化相对路径 UTF-8 的 SHA-256 前 12 位大写十六进制。文件内容另用完整 sha256 标识。同内容多路径保留多个 ID，以免混淆不同会话。archive_path 为空表示原位保管，notes_path 指向主类入口。未显式题名的记录用文件名、代码文档字符串或格式标识加文件名检索。publication_date 限明确出版日期，预印日期另记 version_date。authors 空数组及 null、unknown 表示待核。

source_context_path 是同批清单、原始 PDF、开发报告或项目登记的定位线索。related_ids 还包含同主题、同实验、近似图及版本候选，关系本身不能证明派生。原生时间、快照 ID、会话、单位、版本和能力标记按能读取的字段保留，未转写的值查原文件。文件修改时间仅作完整性核对。

### 内容识别

PDF 用封面、物理页与正文，DOCX 用标题、段落、表格、公式及图像关系。笔记按研究问题和引用对应实验，源码按定义、注释、接口和上下文归类。JSON/JSONL 解析结构并提取字段，结合清单、会话和工况分类。长快照主题识别使用字段与头部样本。CSV 按列头、轨道模型和行数汇总。HTML 静态检查，无脚本执行。26 张研究结果图以缩略图抽查题图和工况，其他 PNG 以尺寸、同批数据、引用和文件哈希定位。EXE、DLL 仅登记上下文及摘要。候选主题经过业务规则校正，例如 PPCAM 源码处理服装透明遮罩，归入材质。

### 状态使用


|状态|文件数|判定范围|
|---|---|---|
|unreviewed|629|暂存、空文件或二进制，仍可完成结构登记|
|unverified|806|按上下文分类，结论或效果未核|
|reviewed|61|已核正文、图表或章节主题|
|verified|11|本轮核对封面、页号或清单哈希，具体见 status_scope|
|implemented|386|静态代码或测试定义可定位，执行结果另查|
|experimentally_validated|23|历史实验日志及本轮复算结果，限明示对象和样本|

计划研究见进度和缺口表。学科成熟度由具体证据决定，文件数量受每帧快照、分组及暂存结构影响。

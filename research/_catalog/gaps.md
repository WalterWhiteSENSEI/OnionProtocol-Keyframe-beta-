# 知识缺口与验收条件

[研究进度](progress.md) · [来源缺口](sources.md) · [行动次序](next_steps.md)

**最先影响研究结论的缺口** 是跨人物重绑及多对象混合轨道恢复、目标与实际末端的差异，以及真实 LLM 的独立对照。叙事与艺术目前缺少独立资料。灯光、色彩、材质和表情已有软件实现或样本，专业理论与游戏实测覆盖偏薄。

优先级为本次整理建议。先解决影响现有结论复核的问题，再补联合场景，最后拓展跨角色、跨引擎和艺术评价。

|领域|优先级|当前缺口|可验收的下一项工作|
|---|---|---|---|
|[00 空间数学](../00_spatial_math/README.md)|优先|真实米制换算、不同体型的基准、角色根与解剖系的关系仍缺独立证据。KN-001 的早期轴向待核记录与 DEV-005B 分期阅读。|先按会话复算已有根变换和逆变换，分别记录点、方向、旋转及镜像下的残差。补跨体型零位时单列 U 与 m 的尺度来源。|
|[01 骨骼运动学](../01_skeleton_kinematics/README.md)|优先|spine03 缺直接 FK。旧腿部初始偏差在默认预设上未复现。辅助点方向与骨点绝对位置需分开评价，掌背符号和跨角色映射待核。|复用[两档腕位回收](../../experiments/body_residuals/交接.md)，改变体型和初始肩朝向，核对肘部投影方向、半径及腿部初始偏差。|
|[02 参数化K帧与时间](../02_keyframes_temporal/README.md)|优先|双人物卡的同帧冲突和保存重载已验。同一预设的两档身高重绑已验。独立人物、混合轨道恢复、全插件环境和旧桥退出原因待查。S34 首尾头颈方向跳变。|复用[成对预检和另存卡](../../experiments/timeline_readback/交接.md)，测混合轨道冲突、路径缺失和中断恢复。|
|[03 摄影机与构图](../03_camera_cinematography/README.md)|优先|旧机位有 108 个下边界外的点。变焦、平移、三画幅和镜后点已验，两个槽位交替召回已验，遮挡与切换首帧待测。|在[画幅对照](../../experiments/camera_projection/交接.md)基础上，核对切镜边界、活动相机与遮挡。|
|[04 灯光与光影](../04_lighting_optics/README.md)|联合原型|聚光灯六项参数读回已验。其他灯型、真实单位、角色光和地图光叠加、受控亮度反馈待标定。|固定相机、曝光和材质，单独改变对象灯的距离、方向及强度，记录线性区域亮度、阴影覆盖和轮廓分离度。按灯型分别拟合并留出复测。|
|[05 色彩与风格](../05_color_science/README.md)|联合原型|缺输入纹理编码、线性工作空间、显示输出、LUT 输入输出与游戏截图的一致性基准。未找到本地 ACES 或 CIE 专门资料。|用中性灰、色块和亮度阶梯逐级记录原始值与显示值，先检查中性轴、剪切和往返，再固定白点与色差定义做双端比较。|
|[06 材质与环境](../06_material_rendering/README.md)|联合原型|已验证同资源道具的两个独立材质实例。尚缺多槽实例、材质共享、纹理、环境光、属性持久化和重载的控制对照。|选一个已知浮点槽及一份同名干扰实例，记录变更前、回读、恢复和重载值，核对非目标槽以及依赖贴图。|
|[07 表情与视线](../07_expression_gaze/README.md)|扩展|缺 FACS 原始依据、角色表情字典、目标准确度、眨眼与口型时序、覆盖优先级及跨角色复现。|固定头部和镜头，先单通道扫眼、眉、口，再移动目标点。记录双眼角误差、迟滞、极限与无效绑定，另设组合控制复测。|
|[08 物理与交互](../08_physics_interaction/README.md)|联合原型|真实皮肤与代理误差、J694 关联、足底平面、质量、摩擦、动态平衡和服装头发物理待核。动态骨登记仅证明组件关系。|对真实接触补充独立表面标注，分开报告代理间隙、皮肤距离、误报率与滑移，覆盖缩放和不同体型。保留同一时间窗内的骨点与代理读回。|
|[09 约束与优化](../09_constraints_optimization/README.md)|联合原型|局部收敛无法证明全局可行性。多目标尺度、权重来源、连续时间穿透与不可行解释缺系统基准。|重用超界、奇异、双目标与冲突样本，分别登记终止原因、各硬目标残差、软代价、迭代次数及失败时原状态。测试容差两侧的边界。|
|[10 LLM与智能体](../10_llm_agents/README.md)|优先|真实模型调用、跨入口一致性、连续反馈修正、语义提升与成本尚缺对照。双接口的 XML 草稿与游戏执行属于不同验收点。|先用相同场景和确定性请求比对两端的对象 ID、工具返回、提案哈希及拒绝原因，再在独立批准的模型试验中测成功率、费用、延迟和纠错次数。|
|[11 标准与引擎](../11_standards_engines/README.md)|优先|已验证同骨架重绑、双人物卡保存重载以及聚光灯挂接和缩放补偿。其他父子组合、Schema 迁移和跨引擎一致性待测。|复用[双入口差分核对](../../experiments/timeline_readback/交接.md)，插入对象错配、旧会话、禁用组及缺失属性反例。|
|[12 叙事与艺术](../12_narrative_art/README.md)|扩展|缺叙事目标词典、视线匹配与轴线规则的适用条件、人工盲评流程和观察者一致性证据。|先对同一短场景设计两个候选分镜，冻结角色和对白，逐镜标注目标、起止时刻、切点、视线与评价理由。独立评分后保留分歧及一致性统计。|
|[13 实验与评估](../13_evaluation/README.md)|优先|缺真实模型回答、评分回执、跨角色测试、预算一致的 A–D 组及人工评价。frame_agreement 现有 194 对 6 的类别不均衡需要报告多数类基线。|保留旧 A/B/C 题库，另立版本记录新组定义、随机种子、模型与提示、同等预算和失败样本。按家族分层复测，公布分题型结果与置信区间。|

## 资料与版本冲突

项目导航已合并，KN-005 和 EXP-005 的入口已修正。旧版导航（本地归档 navigation_before_merge.zip） 保留原来的记录。

|发现|证据|处理建议|
|---|---|---|
|最初提案聚焦人体|[research_proposal.md](../../docs/research_proposal.md) · [README.md](../../README.md) · [KKAI-项目接续.md](../../OnionProtocol-Keyframe-beta-/KKAI-%E9%A1%B9%E7%9B%AE%E6%8E%A5%E7%BB%AD.md)|历史范围按各自阶段保留，现按总 README 和总体规划 §4 的 14 类检索|
|KN-005 编号已修正|[README.md](../knowledge/README.md) · [05_numerical_inverse_kinematics.md](../knowledge/05_numerical_inverse_kinematics.md) · [06_anatomical_joint_constraints.md](../knowledge/06_anatomical_joint_constraints.md)|按实际标题定位 KN-005 数值 IK、KN-006 解剖。已按实际笔记标题合并目录|
|时序稿与原稿 §2.8.10 重号|[如何通过参数化空间表征与人体运动学约束.docx](../../%E5%A6%82%E4%BD%95%E9%80%9A%E8%BF%87%E5%8F%82%E6%95%B0%E5%8C%96%E7%A9%BA%E9%97%B4%E8%A1%A8%E5%BE%81%E4%B8%8E%E4%BA%BA%E4%BD%93%E8%BF%90%E5%8A%A8%E5%AD%A6%E7%BA%A6%E6%9D%9F.docx) · [09_temporal_motion.md](../knowledge/09_temporal_motion.md)|章节引用附文件名，正式合稿时再确定顺序。时序稿未登记正式 KN 编号|
|已补 EXP-005 独立导航|[README.md](../../experiments/README.md) · [exp005_numerical_ik.py](../../experiments/exp005_numerical_ik.py) · [exp005_report.md](../../experiments/exp005_report.md)|已补 [EXP-001](../../experiments/exp001_result.txt) 与 [EXP-002](../../experiments/exp002_result.txt) 本轮复算日志，旧原始输出仍缺|
|历史阶段一链接失效|[step1 报告第 34 行](../../GameDate/step1/report.md) · [旧链接明细](legacy_broken_links.jsonl)|原图实际位于 [interfaces 目录](../../interfaces/koikatu_collider_observation.png)|
|采集路径变更导致跳测|[test_dev005_calibration.py](../../tests/test_dev005_calibration.py) · [test_dev005c_control.py](../../tests/test_dev005c_control.py) · [test_dev006_master.py](../../tests/test_dev006_master.py) · [test_motion_v02.py](../../tests/test_motion_v02.py)|旧入口在 GameDate 直接查找采集目录，实际位于 step2、step3、step4。复现使用路径映射并记录跳过项|
|旧引用缺文件|[dev005c_control.md](../../docs/dev005c_control.md) · [dev_motion_v021.md](../../docs/dev_motion_v021.md) · [dev_motion_v02.md](../../docs/dev_motion_v02.md)|本地未见 GameDate/README_CONTROL_BRIDGE.md、docs/KKAI_RESEARCH_DEVELOPMENT_RULES.md 及 data/processed/motion_v02/report.json。按历史引文保留，另查后续任务书和已有原始日志|
|旧失败与后续回归并存|[offline-regression.txt](../../GameDate/motion_bridge_master/evidence/offline-regression.txt) · [motion_v021_regression.txt](../../docs/evidence/motion_v021_regression.txt) · [KKAI-项目接续.md](../../OnionProtocol-Keyframe-beta-/KKAI-%E9%A1%B9%E7%9B%AE%E6%8E%A5%E7%BB%AD.md)|前者保留失败，后者 66 项通过。根目录直接运行时曾执行 39 项、跳 4 类。按[开发记录](../../docs/README.md)临时还原路径后本轮实跑 66 项，全过|
|缺少可独立复算的输入|[scene-index.json](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/scene-index.json) · [regression.log](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/regression.log)|项目内保留卡片摘要和统计，缺原卡及两项 V2 测试样本。后续按源卡哈希匹配|
|引用未落地及图源待核|[来源表](sources.md) · [13 组图源候选](image_candidates.jsonl)|KN-006、007、时序稿共 9 项仅书目引用。[图表来源](../notes/results/图表来源.csv) 已逐张核对 43 张嵌图，13 个相似候选待确认，30 张待找外部出处|

作者原稿第 68 块题注有“表5表6”连号，第 447 块表 22 的最后一格为空。详见 [原稿定位](../notes/results/交接.md)。后续由作者决定如何处理。

## 资料补齐顺序

1. 优先找回历史结果、原始出处和采集复现依赖，先对照项目内现有 ZIP 版本。
2. 将人体关节坐标、碰撞几何、四元数曲线的现有引文核到具体原版及页码。
3. 对照相机标定、光度学、线性颜色和材质参数分别建立最小参考书目。后续再补 FACS、镜头连续性、分镜盲评及跨引擎交换规范。外部入口目前只有书目线索。

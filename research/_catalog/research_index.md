# KKAI 研究索引

[首次归档报告](archive_report.md) · [研究进度](progress.md) · [知识缺口](gaps.md) · [下一阶段](next_steps.md) · [来源与版本](sources.md) · [目录映射](taxonomy.md) · [总体规划原文](README_plan_v0.1.md)

整场景研究从三个入口开始。[人体研究原稿](../../%E5%A6%82%E4%BD%95%E9%80%9A%E8%BF%87%E5%8F%82%E6%95%B0%E5%8C%96%E7%A9%BA%E9%97%B4%E8%A1%A8%E5%BE%81%E4%B8%8E%E4%BA%BA%E4%BD%93%E8%BF%90%E5%8A%A8%E5%AD%A6%E7%BA%A6%E6%9D%9F.docx)覆盖 §2.1–2.8.10，[关键帧调查](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/K%E5%B8%A7%E8%B0%83%E6%9F%A5%E4%B8%8E%E5%A4%8D%E7%94%A8%E6%8A%A5%E5%91%8A.md)连接轨道和预览，[双接口记录](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E4%B8%8E%E6%95%B4%E5%9C%BA%E6%99%AF%E5%BC%80%E5%8F%91.md)汇集人物、镜头、道具、灯光与 ME 的草稿验证。原始人体课题和项目演进可查 [research_proposal.md](../../docs/research_proposal.md) · [README.md](../../README.md) · [KKAI-项目接续.md](../../OnionProtocol-Keyframe-beta-/KKAI-%E9%A1%B9%E7%9B%AE%E6%8E%A5%E7%BB%AD.md)。

[项目现状](../../README.md) · [当前分工](../../docs/并行任务与对话提示词.md) · 整理前的导航与清单（本地归档 navigation_before_merge.zip）

## 本轮交付

[联合采集清单](../../docs/并行任务与对话提示词.md#实机任务清单) · [同一进程的实测结果](../notes/results/交接.md#联合采集与连续任务回归) · [常驻入口](../../experiments/timeline_readback/studio_session.py)

| 需要查的内容 | 复现与原位记录 |
|---|---|
| 早期 889 帧与常驻回归 122 帧 | [A 交接](../../experiments/timeline_readback/交接.md) · [首四轮](../../experiments/timeline_readback/summary.json) · [三维、重载和草稿](../../experiments/timeline_readback/roundtrip.json) |
| 机位、变焦、移机及三画幅对照 | [B 交接](../../experiments/camera_projection/交接.md) · [逐点误差](../../experiments/camera_projection/points.csv) |
| FK 写入与恢复、IK 逐目标偏差 | [C 交接](../../experiments/body_residuals/交接.md) · [复算结果](../../experiments/body_residuals/residuals.json) |
| 全骨架和右腕链的计算耗时 | [实验方法](../../experiments/README.md#求解器性能对照) · [各轮数据](../../experiments/solver_benchmark/result.json) |
| 结论、实验材料与论文图表 | [D 交接](../notes/results/交接.md) · [成果表](../notes/results/成果表.csv) · [图表来源](../notes/results/图表来源.csv) |

首次归档收录 1,885 条。当前索引 1,953 条，包含补登的分工页、独立草稿、两份复算日志、四组交付、求解器基准与实机联调。[实际变更](changes.jsonl) 记录更新前后的摘要。主稿的 43 张嵌图、65 张内容表与独立时序稿的图 31 和表 48 均可按 [图表来源](../notes/results/图表来源.csv) 回查。首次归档的报告、验收记录和归档计划按当时口径保留。

## 按学科查资料

点击领域名查看研究问题、公式、适用范围、实测边界和原位链接。主类按路径计数，括号内为暂存及早期尝试。交叉数允许重叠。

|领域|主类（其中暂存与旧尝试）|交叉|判断|
|---|---|---|---|
|[00 空间数学](../00_spatial_math/README.md)|103（72）|760|已有实现，合成与受控坐标对照有记录|
|[01 骨骼运动学](../01_skeleton_kinematics/README.md)|864（258）|786|同一预设两档身高 FK 与双轨实播通过，旧批次 IK 末端 3/11|
|[02 参数化K帧与时间](../02_keyframes_temporal/README.md)|141（21）|106|连续实播累计 1,011 帧，跨身高重绑、冲突预检与场景卡重载已验|
|[03 摄影机与构图](../03_camera_cinematography/README.md)|41（19）|48|变焦、移机、三种画幅、镜后点和双槽召回已验|
|[04 灯光与光影](../04_lighting_optics/README.md)|4（0）|76|聚光灯六项参数和附挂缩放已验，渲染亮度待标定|
|[05 色彩与风格](../05_color_science/README.md)|10（0）|19|框架已有色域与后处理代码，跨端色彩未经标定|
|[06 材质与环境](../06_material_rendering/README.md)|54（0）|81|同名道具的独立 ME Cutoff 写入、读回和恢复通过|
|[07 表情与视线](../07_expression_gaze/README.md)|10（0）|21|已有框架实现与轨道样本，角色级映射待验|
|[08 物理与交互](../08_physics_interaction/README.md)|147（106）|577|静态几何及离线运动有结果，真实接触仍待验证|
|[09 约束与优化](../09_constraints_optimization/README.md)|21（0）|76|有数值实现及回归记录，保证范围限于已测工况|
|[10 LLM与智能体](../10_llm_agents/README.md)|29（1）|46|同卡双入口草稿一致，内置端使用 HTTP 模拟，真实模型效果待测|
|[11 标准与引擎](../11_standards_engines/README.md)|247（0）|939|工作室已支持同进程多任务，已验道具挂灯和缩放补偿|
|[12 叙事与艺术](../12_narrative_art/README.md)|0（0）|0|计划研究，独立专题资料空缺|
|[13 实验与评估](../13_evaluation/README.md)|282（170）|1102|实验材料与评分程序已实现，模型对照待开展|

## 从论文到实验

正文定位使用 Word 中的节号。[结构表](docx_structure.jsonl)按 document.xml 的 body 子节点从 1 计数，记录章节、公式对象数、表格及图片关系。[43 张嵌图](docx_images.jsonl)保留包内路径和邻接图题。[图表近似匹配](image_candidates.jsonl)为图 21、25、30 提供了 13 个候选图源。

|章节与主题|笔记|程序|历史证据|原始依据|
|---|---|---|---|---|
|§2.1　参考系与刚体不变量|[KN-001](../knowledge/01_coordinate_frames.md)|[EXP-001](../../experiments/exp001_reference_frames.py)|[本轮复算](../../experiments/exp001_result.txt)|[REF-001](../references/README.md)|
|§2.2　旋转表示与掌面朝向|[KN-002](../knowledge/02_rotation_representation.md)|[EXP-002](../../experiments/exp002_rotation_representation.py)|[本轮复算](../../experiments/exp002_result.txt)|[REF-001](../references/README.md)|
|§2.3　骨骼树与 FK|[KN-003](../knowledge/03_forward_kinematics.md)|[EXP-003](../../experiments/exp003_forward_kinematics.py)|[PASS 日志](../../experiments/exp003_result.txt)|[REF-001](../references/README.md)|
|§2.4　双骨链解析 IK|[KN-004](../knowledge/04_analytic_inverse_kinematics.md)|[EXP-004](../../experiments/exp004_analytic_ik.py)|[PASS 日志](../../experiments/exp004_result.txt)|[REF-001](../references/README.md) · [REF-002](../references/README.md)|
|§2.5　雅可比与阻尼最小二乘|[KN-005](../knowledge/05_numerical_inverse_kinematics.md)|[EXP-005](../../experiments/exp005_numerical_ik.py)|[PASS 日志](../../experiments/exp005_result.txt) · [报告](../../experiments/exp005_report.md) · [图与数据](../../experiments/figures/exp005)|[REF-001](../references/README.md) · [REF-002](../references/README.md)|
|§2.6　关节活动范围与约束 IK|[KN-006](../knowledge/06_anatomical_joint_constraints.md)|[EXP-006](../../experiments/exp006_joint_constraints.py)|[PASS 日志](../../experiments/exp006_result.txt) · [报告](../../experiments/exp006_report.md) · [图与数据](../../experiments/figures/exp006)|[仅有引用](sources.md)|
|§2.7　间隙、接触与静态支撑|[KN-007](../knowledge/07_spatial_geometry_constraints.md)|[EXP-007](../../experiments/exp007_spatial_constraints.py)|[PASS 日志](../../experiments/exp007_result.txt) · [报告](../../experiments/exp007_report.md) · [图与数据](../../experiments/figures/exp007)|[仅有引用](sources.md)|
|§2.8　姿态语义与查询|[KN-008](../knowledge/08_pose_semantics.md)|[EXP-008](../../experiments/exp008_pose_semantics.py)|[PASS 日志](../../experiments/exp008_result.txt) · [报告](../../experiments/exp008_report.md) · [图与数据](../../experiments/figures/exp008)|[REF-003](../references/README.md) · [REF-004](../references/README.md)|

时序稿 [09_temporal_motion.md](../knowledge/09_temporal_motion.md) 从 §2.8.10 延伸至 §2.8.22，与 Word 末节重号。另有 [§2.9 独立草稿](../notes/KKAI_2.9_从姿态到动作.docx)，后续写作由作者确定。EXP-009 见 [dev002_003_data.md](../../docs/dev002_003_data.md) · [dev006_master.md](../../docs/dev006_master.md) · [exp009](../../data/synthetic/exp009) · [exp009_real](../../data/processed/exp009_real)。

## 从任务追到证据

|任务|理论或接口|结果或原始记录|局限|
|---|---|---|---|
|参考系、姿态与语义|[dev001_core.md](../../docs/dev001_core.md) · [query.py](../../src/python/kkai/query.py)|[dev005_calibration.md](../../docs/dev005_calibration.md) · [dev005c_control.md](../../docs/dev005c_control.md)|合成 m 与实机 U 量纲分别记录|
|时间轴与实机|[dev_motion_v02.md](../../docs/dev_motion_v02.md) · [dev_motion_v021.md](../../docs/dev_motion_v021.md)|[timeline_delegate_witness.json](../../GameDate/motion_bridge_master/execution/timeline_delegate_witness.json) · [report.json](../../data/processed/timeline_native/report.json) · [task_status.json](../../GameDate/motion_bridge_master/task_status.json)|[七轮隔离实播](../../experiments/timeline_readback/交接.md)，旧桥两次退出原因待查|
|摄影机投影与场景搭建|[scene_environment.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_environment.go) · [scene_objects.go](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_objects.go)|[projection.json](../../GameDate/step4/master_capture/sessions/030a551ab542400c80bd2ac6a1c33d48/evidence/projection.json) · [observations.json](../../GameDate/step4/master_capture/supplement/observations.json) · [kkai_scene.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_scene.go)|[变焦、移机已验](../../experiments/camera_projection/交接.md)，布局提案待实例化|
|灯光、色彩、材质|[PreviewLighting.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/PreviewLighting.cs) · [model-postfx.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-postfx.js) · [me-evidence.txt](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/me-evidence.txt)|[verified.json](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/verified.json) · [kkai_draft.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_draft.go)|属性级草稿待画面验证|
|表情与表演|[model-eye-tracking.js](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-eye-tracking.js) · [ExpressionRig.cs](../../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/ExpressionRig.cs)|[models.csv](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/models.csv) · [tracks.csv](../../OnionProtocol-Keyframe-beta-/K%E5%B8%A7%E7%A0%94%E7%A9%B6/tracks.csv)|轨道名可定位数据，缺表演标注|
|双入口控制|[motion_tools.py](../../src/python/kkai/motion_tools.py) · [kkai_tools.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_tools.go) · [kkai_api.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_api.go)|[verify.py](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/verify.py) · [kkai_api_test.go](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/kkai_api_test.go) · [regression.log](../../OnionProtocol-Keyframe-beta-/%E5%8F%8C%E6%8E%A5%E5%8F%A3%E7%A0%94%E7%A9%B6/regression.log)|内置端以 HTTP 模拟模型|
|实验评价|[master_benchmark.py](../../src/python/kkai/master_benchmark.py) · [run_exp009_real.py](../../scripts/run_exp009_real.py)|[summary.json](../../data/processed/exp009_real/summary.json) · [motion_v021_regression.txt](../../docs/evidence/motion_v021_regression.txt)|回答与模型准确率待取证|

## 实机采集沿革

|批次|报告及清单|适用范围|对应实现记录|
|---|---|---|---|
|step1|[报告](../../GameDate/step1/report.md) · [清单](../../GameDate/step1/manifest.json)|1 帧初始结构与代理|[dev005_raw_capture.md](../../docs/dev005_raw_capture.md)|
|step2|[报告](../../GameDate/step2/calibration/report.md) · [清单](../../GameDate/step2/calibration/manifest.json)|35 帧坐标系与控制对照|[dev005_calibration.md](../../docs/dev005_calibration.md)|
|step3|[报告](../../GameDate/step3/calibration_next/report.md) · [清单](../../GameDate/step3/calibration_next/manifest.json)|31 帧控制器与逆解|[dev005c_control.md](../../docs/dev005c_control.md)|
|step4|[报告](../../GameDate/step4/master_capture/report.md) · [清单](../../GameDate/step4/master_capture/manifest.json)|371 帧，200 姿态，100 编辑对|[dev006_master.md](../../docs/dev006_master.md)|
|motion_bridge_master|[报告](../../GameDate/motion_bridge_master/report.md) · [清单](../../GameDate/motion_bridge_master/manifest.json)|独立新基准、插值和失败证据|[dev_motion_v021.md](../../docs/dev_motion_v021.md)|

## 批量检索

[逐文件记录](index.jsonl) 使用稳定路径 ID。按 legacy_ids 查 REF、KN、EXP、DEV，按 original_path 取原件，按 related_ids 取关联证据，按 primary_category 或 secondary_categories 查领域。[领域关系表](knowledge_links.jsonl) 记录每条跨学科联系的原因。[首次复核](evidence_checks.json) 包含从原表汇总的数字。

# KKAI · 开发协作指南

[GitHub 项目首页](README.md) · [联合采集清单](docs/并行任务与对话提示词.md#实机任务清单)

“让人物抬起右手，镜头跟过去。”KKAI 的目标是把这句话变成动作和运镜的关键帧，交给工作室播放，再看手腕实际到了哪里、在画面上占哪个位置。项目覆盖人物、相机、场景搭建、灯光和 ME 材质。

[分工与 Agent 提示词](docs/并行任务与对话提示词.md) · [成果与图表](research/notes/results/交接.md) · [研究资料](research/README.md) · [实验](experiments/README.md) · [工程与复现](docs/README.md) · [运行验证版](OnionProtocol-Keyframe-beta-/双接口研究/双接口与整场景开发.md)

## 技术架构

沿用 OnionProtocol 的 **Go + Wails v2** 桌面程序。外部模型通过 stdio MCP 调用场景工具。内置端通过 HTTP 访问模型，再通过进程内 MCP 调用同一套工具。两端共用对象解析、轨道绑定和草稿校验，各自维护会话。[程序入口](OnionProtocol-Keyframe-beta-/双接口研究/main.go) · [内置调用](OnionProtocol-Keyframe-beta-/双接口研究/kkai_api.go) · [工具注册](OnionProtocol-Keyframe-beta-/双接口研究/kkai_tools.go)

| 模块 | 现有基础 | 成品方向 |
|---|---|---|
| HTML、CSS、JavaScript | [原版前端](OnionProtocol-Keyframe-beta-%28src%29/frontend/)、[Three.js / WebGL](OnionProtocol-Keyframe-beta-%28src%29/frontend/model-renderer.js) 和 [Unity 预览工程](OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/) | 沿用现有界面和资产，预览场景与动作 |
| Go | 场景卡、原始轨道、模型调用和草稿。独立[联调程序](experiments/timeline_readback/relay.go)已按整段调用 C++ | 桌面双入口复用同一套任务调度、对象匹配及读回校验 |
| C++ | [全骨架 FK](experiments/solver_benchmark/fk.cpp) 已离线对照，[平面及三维双骨链 IK](experiments/timeline_readback/arm.cpp) 已经工作室播放验证 | 验证跨体型、碰撞检测和多目标轨迹优化 |
| C# | [工作室采集与控制](GameDate/step4/master_capture/collector/MasterCapture.cs) 及 [BepInEx 实验插件](experiments/timeline_readback/TimelineProbe.cs)，已验证原生播放、重绑、冲突预检、场景卡重载和另存 | 接入完整插件环境，核对多对象场景的编辑和恢复 |

**已验证的调用路径**　隔离工作室读出臂长，Go 把整段腕位交给 C++，C# 把肩、肘四元数写成 66 个原生键。桌面验证版的外部 MCP 与内置 API 对同一张双人物卡生成一致的编辑草稿。实验程序用它在工作室实播、另存，桌面端再读回核对。内置 API 使用本机模拟响应。桌面端直接调度求解和实机执行仍待接入。[实机与复现](experiments/timeline_readback/交接.md)

**研究和回归**　[Python 求解器](src/python/kkai/motion_solver.py) 和 [17 个运动工具](src/python/kkai/motion_tools.py) 用作实验、数值基准和测试数据生成。成品运动算法以原生实现为目标。现有 [性能对照](experiments/README.md#求解器性能对照) 仍用 SciPy 做优化，只替换了 FK 和参与计算的节点范围。

## 验证进度

| 范围 | 已核对的结果 | 证据 |
|---|---|---|
| 场景卡与双入口 | 118 张原卡中 90 张含轨，17,728 轨、722,901 键。S33 有 16 条类型冲突。外部 MCP 在 8 张原卡和 1 张实验卡上共 49 次成功、20 次预期拒绝。双入口实验卡的两个键经工作室另存后核对通过 | [K 帧调查](OnionProtocol-Keyframe-beta-/K帧研究/K帧调查与复用报告.md) · [验证记录](OnionProtocol-Keyframe-beta-/双接口研究/verified.json) |
| 动作和时间轴 | 原七轮 889 帧，加两档身高的 122 帧，共 1,011 帧。两档腕位相对各自目标的最大误差为 0.000291 U。旧桥两次退出原因待查 | [原生播放](experiments/timeline_readback/交接.md) · [重载与草稿](experiments/timeline_readback/roundtrip.json) |
| 相机 | 旧机位 672 点复算。变焦和移机 60 点最大误差 0.00014746 px。三种画幅和镜后点复算最大误差 0.00014401 px。两机位召回 20 点最大误差 0.000124 px | [投影和实机对照](experiments/camera_projection/交接.md) |
| 道具、灯光和材质 | 灯光挂接后随父级变换，六项参数与 Unity 读数一致。同资源道具的 Cutoff 单实例写入和恢复通过 | [层级与灯光](experiments/timeline_readback/联合采集/scene/summary.json) · [ME 对照](experiments/timeline_readback/联合采集/material/summary.json) |
| 人体 | 历史 371 帧、200 姿态、100 编辑对。FK 37/39，IK 末端整组 3/11。默认预设复测右腿三轴均通过，左肘在两档腕位下跟随辅助方向，骨点位置仍超差，spine03 直接 FK 为 0 | [综合采集](GameDate/step4/master_capture/report.md) · [残差与补测](experiments/body_residuals/交接.md) |
| 研究与评测 | EXP-001 至 008 有独立结果。EXP-009 已有题库，真实模型对照待做。论文暂停，D 负责成果与图源 | [实验目录](experiments/README.md) · [成果表](research/notes/results/成果表.csv) · [图表来源](research/notes/results/图表来源.csv) |

## 从哪儿接手

- **看资料**　[总体规划](research/_catalog/README_plan_v0.1.md) · [14 个研究领域](research/_catalog/research_index.md) · [数学推导](research/knowledge/README.md) · [作者原稿](如何通过参数化空间表征与人体运动学约束.docx) · [原始研究设计](docs/research_proposal.md)
- **查数据**　[实机批次](GameDate/) · [派生结果](data/processed/) · [碰撞体与原生接口](interfaces/README.md) · [未解决问题](research/_catalog/gaps.md)
- **开发与复现**　[Python 模块](src/python/kkai/) · [脚本与输入](scripts/README.md) · [测试](tests/) · [完整回归命令](docs/README.md) · [环境依赖](environment.yml)
- **软件与构建**　[OnionProtocol 源码](OnionProtocol-Keyframe-beta-%28src%29/) 在开发机为独立仓库。发布树内保存完整源码快照，更新上游时先核对基准提交和署名。[编译及验证目录](OnionProtocol-Keyframe-beta-/) 集中存放构建结果。优先沿用现有架构、资源和界面，正式功能与交互方案由项目负责人拍板。

## 在本机复查

```powershell
Set-Location 'D:\Code\KKAI'
conda activate KKAI
$env:PYTHONPATH = (Resolve-Path 'src/python').Path
python -B research/_catalog/verify_archive.py --checkout
```

[首次归档](research/_catalog/archive_report.md) · 整理前原件（本地归档 navigation_before_merge.zip） · [变更记录](research/_catalog/changes.jsonl)

## 文档与协作

- 技术选型先列约束、复用范围和实测结果。可逆的实验原型直接验证，正式架构和产品方案经项目负责人确认后再定。
- 架构、接口、实验结论或分工变化时，在同次交付中更新对应页面。GitHub 首页概括功能和复现入口，本页维护架构和当前进度，分工页维护任务，实验交接页维护复现细节。其他页面引用原处。
- 原位替换过期说明，合并重复内容，清理本次产生的临时文件。保留原始资料、样本、失败证据和必要的版本依据。统筹同步索引、校验链接和哈希。
- 实机由统筹使用 [常驻入口](experiments/timeline_readback/studio_session.py) 统一调度。先查 status、合并清单，子任务并行开发及验收，工作室按队列执行。保留同一进程接收补测，显式 stop 后才释放隔离副本。身体 FK 先核对人物、组开关和路径，头发、裙摆、胸部单列。未知值用 null，区分离线计算、原生调用和实际播放。

<!-- 旧版 register 脚本按以下标记判断该阶段已登记。
## DEV-002/003 - 统一快照与空间查询
## DEV-005B - Koikatu 实机标定
## DEV-005A - Koikatu 原始数据接入
## DEV-005C - 实机控制器与离线逆解
## DEV-006B - 综合采集接入与实机题库
## Motion V0.2 - 本地参数化运动求解器
## Motion V0.2.1 - Timeline 插值与约束修正
-->

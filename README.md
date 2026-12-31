# KKAI

给《恋活！》CharaStudio 做的动作和场景研究工具。

“抬起右手，镜头跟过去。”这句话里藏着两个问题。手腕要去哪儿？观众能看见吗？KKAI 试着把它们拆成能编辑的关键帧，送进工作室播放，再用关节位置和画面坐标检查结果。

目前是**研究验证版**。桌面程序能读场景卡、查对象和轨道、生成 Timeline XML 草稿。实机执行由独立的工作室实验程序负责。外部 MCP 和内置模型接口共用同一组工具，内置接口的自动测试使用本地模拟模型。

[构建与使用](OnionProtocol-Keyframe-beta-/双接口研究/双接口与整场景开发.md) · [实机实验](experiments/timeline_readback/交接.md) · [研究索引](research/_catalog/research_index.md) · [开发协作](agentreadme.md)

## 一份动作，两种身高

同一个人物预设，身高参数从 0.2 改到 0.8。把完全相同的 66 个肩肘关键帧交给工作室，在 0.5 秒处，两次手腕相对起点的位移相差 **0.011715 个 Unity 世界单位**。肩和肘照着原来的角度转了，手却走了不同的路。

两条轨各有 33 个键。实验逐键跳转，再连续播放，用每帧的父级矩阵和关节旋转重新计算腕位。原来就有肘轨时，成对导入会保留原轨并拒绝整次写入。[原始事件](experiments/timeline_readback/联合采集/连续任务回归/rebind/observations.jsonl) · [复算结果](experiments/timeline_readback/联合采集/连续任务回归/rebind/summary.json)

## 已经跑通的部分

| 范围 | 结果 | 证据 |
|---|---|---|
| 场景卡 | 调查 118 张卡，90 张含轨道，共 17,728 轨、722,901 键。保留 16 条对象类型冲突样本 | [K 帧调查](OnionProtocol-Keyframe-beta-/K帧研究/K帧调查与复用报告.md) |
| 人物与时间轴 | 累计 1,011 帧连续播放。双入口生成同一份草稿，工作室另存后逐键复读，66 键中仅指定的两键改变 | [播放与重载](experiments/timeline_readback/roundtrip.json) · [成果表](research/notes/results/成果表.csv) |
| 镜头与场景 | 两个机位保存并交替召回，20 个点的最大复投影误差约为 0.000123 px。道具放大 1.25 倍时，附挂聚光灯的局部缩放约为 0.8，世界缩放为 1 | [镜头和层级](experiments/timeline_readback/联合采集/scene/summary.json) |
| 灯光与材质 | 聚光灯六项参数与 Unity 组件读数一致。两件同资源道具中，一件的 ME Cutoff 从 0.5 改到 0.625 再恢复，另一件保持原值 | [灯光读回](experiments/timeline_readback/联合采集/scene/observations.jsonl) · [材质对照](experiments/timeline_readback/联合采集/material/summary.json) |

接下来要验证画面遮挡、固定曝光下的亮度、材质保存重载和混合轨道恢复。模型对动作质量的影响还需要独立实验。[研究进度](research/_catalog/progress.md) · [待验证问题](research/_catalog/gaps.md)

## 快速复算

在项目根目录，用 Python 3.11、NumPy 和 SciPy 读取仓库里的实测数据。下面两项可以离线运行。

```powershell
python -B experiments/timeline_readback/check_rebind.py "experiments/timeline_readback/联合采集/连续任务回归/rebind/observations.jsonl"
python -B experiments/timeline_readback/check_scene.py "experiments/timeline_readback/联合采集/scene/observations.jsonl"
```

在 Git 工作区运行 `python -B research/_catalog/verify_archive.py --checkout` 可核验已发布的档案。完整环境和工作室启动方式见 [环境文件](environment.yml)、[工程复现](docs/README.md) 和 [采集指南](experiments/timeline_readback/交接.md)。

## 构建桌面验证版

在 Windows 上准备 PowerShell 7、Go 1.24.6 或更高版本，以及桌面运行所需的 WebView2。在仓库根目录运行下面两条命令。首次构建需要取回 Go 模块依赖。

```powershell
pwsh -NoProfile -File "./OnionProtocol-Keyframe-beta-/双接口研究/build.ps1" -Test
pwsh -NoProfile -File "./OnionProtocol-Keyframe-beta-/双接口研究/build.ps1"
```

生成的 `OnionProtocol.KKAI.exe` 位于 `OnionProtocol-Keyframe-beta-/双接口研究/`。打开「场景卡工具」后，可用仓库内的[双人物实验卡](experiments/timeline_readback/card/arm-card.png)分析轨道。外部 MCP 客户端启动同一程序，依次传入 `--kkai-mcp` 与场景卡绝对路径。[两种入口的配置与示例](OnionProtocol-Keyframe-beta-/双接口研究/双接口与整场景开发.md)

## 技术架构

| 位置 | 职责 |
|---|---|
| [Go、Wails 和原版前端](OnionProtocol-Keyframe-beta-/双接口研究/) | 场景解析、内置 HTTP 模型调用、外部 stdio MCP 和草稿校验 |
| [C++](experiments/timeline_readback/arm.cpp) | 原生双骨链求解，按整段轨迹与 Go 联调 |
| [C#](experiments/timeline_readback/StudioSession.cs) | 在隔离的 CharaStudio 内执行任务、记录帧末状态并恢复场景 |
| [Python](src/python/kkai/) | 数学基准、实验调度、独立复算和回归测试 |

[实机采集](GameDate/) · [派生数据](data/processed/) · [接口记录](interfaces/) · [数学推导](research/knowledge/) · [实验与图表](experiments/) · [原始研究设计](docs/research_proposal.md)

## 来源与许可

桌面框架沿用 hazyshore 的 OnionProtocol，基准提交为 `44621fb`。仓库内含完整上游源码快照，构建时通过 Go overlay 加入 KKAI 改动。原框架及其衍生部分沿用 **LicenseRef-MITNC-1.1**。第三方组件分别保留原许可与署名。[上游说明](OnionProtocol-Keyframe-beta-%28src%29/README.md) · [许可全文](OnionProtocol-Keyframe-beta-%28src%29/LICENSE) · [第三方声明](OnionProtocol-Keyframe-beta-/notices/)

仓库提供项目源码、研究原稿、测量数据和复算材料。游戏安装、个人场景库、构建缓存和第三方教材和论文全文由本地环境提供。书目、来源与本地档案编号见[来源记录](research/_catalog/sources.md)。

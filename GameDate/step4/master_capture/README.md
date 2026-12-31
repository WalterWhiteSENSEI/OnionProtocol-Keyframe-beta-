# KKAI 实机采集文件

report.md 汇总实测结果，task_status.json 给出各子任务状态，manifest.json 记录文件和证据哈希。

sessions 下的快照兼容 kkai.game.raw.v1。原始坐标与矩阵来自 Unity。各快照由同一个会话的 manifest 绑定，控制器和骨骼引用随会话解释。dataset 中的 JSONL 用 session 和 snapshot ID 引用快照。相邻编辑通过 pose_family_id 归组。

运行 collector/Build-Master.ps1 需本机 .NET SDK、原始游戏程序集以及同一 GameDate 中的前三阶段源码。构建产物进入 .staging。新采集应使用空批次并选中一个无附挂的已加载角色。在现有 Runtime Unity Editor C# REPL 通过 runCoroutine 调用 KkaiCalibrationCapture.RunMaster，并传入批次根目录。采集在 Unity 主线程协程执行，输入、同帧读回、目标、骨骼和恢复结果分别保留。CaptureSupplement 是补充的离散网格和双对象观测入口。复现该入口时可隐藏工具覆盖层以采集视口。

用 Python 3.10 或以上版本和 NumPy 运行 collector/publish_master.py，传入批次根、会话目录、游戏目录及压缩包路径。历史文件按 GameDate 相对路径和 SHA-256 引用。压缩包保留原始 JSON，解压可直接复用，没有静态拓扑重建步骤。

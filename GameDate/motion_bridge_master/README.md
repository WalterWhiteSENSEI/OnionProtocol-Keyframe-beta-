# KKAI Motion Bridge Master

本包交付已取得的本机插件、实机基准、原生 Timeline 插值和离线求解证据。实机腕部闭环与运动数据集因 Studio 退出而未完成。读 `report.md` 与 `task_status.json` 获取结论与缺口。

- `capture/` 可直接由项目的 `MasterCapture` 导入。入口快照 ID 为 `motion_baseline`。
- `generated/game_motion.json` 是该实际基准的离线候选。候选和交接文件都绑定已停止的会话。再次实机执行需要在新会话重采并重求。
- `execution/timeline_delegate_witness.json` 是 12 个原生委托实测。 `execution/candidate_seen.json` 仅证明运行时看到交接文件。
- `anatomy/fk_response_index.json` 索引身体、手指和分开的服装及头发控制。 `evidence/attempt-01` 和 `evidence/attempt-02` 保留故障现场，不与发布基准连接。

## 构建和复现

在原项目 `GameDate` 下的新空输出目录中使用 `collector/Build-Motion.ps1` 编译。该脚本复用前三阶段已有源码，编译产物放进临时目录。复现要先选中无 Studio 附挂物且允许复制的测试人物。通过现有 Runtime Unity Editor 的 REPL 调用 `RunMotionBridge`，并行运行 `prepare_motion.py <输出根> --wait 145`。该 Python 脚本调用 `scripts/demo_motion.py` 的 `game_case`，并在 `verify_hashes` 后写出仅包含本轮腕部目标所需的右肩、肘、腕的交接。研究容差沿用 0.002 U 和 0.5°。

两次实机进程退出的触发原因尚未定位。恢复实机试验时需先单独验证候选接收后的实时基准重读及第一条反馈落盘。程序包不包含游戏 DLL 或旧 master 数据集。

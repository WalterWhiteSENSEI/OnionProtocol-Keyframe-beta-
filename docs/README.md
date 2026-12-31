# KKAI 开发记录

[项目首页](../README.md) · [开发协作](../agentreadme.md) · [分工与开工提示词](并行任务与对话提示词.md) · [原始研究设计](research_proposal.md)

按问题找实现和证据。DEV 编号对应当时的实验批次，历史任务书里的路径按下表定位。

| 想查什么 | 开发记录 | 从哪里核对 |
|---|---|---|
| 坐标、旋转、骨骼和几何 | [DEV-001](dev001_core.md) | [算法模块](../src/python/kkai/) · [EXP-001 至 008](../experiments/README.md) |
| 快照、空间查询、姿态差异 | [DEV-002/003](dev002_003_data.md) | [查询代码](../src/python/kkai/query.py) · [合成题库](../data/synthetic/exp009/) |
| 原始骨架与碰撞体 | [DEV-005A](dev005_raw_capture.md) | [第一次采集](../GameDate/step1/report.md) · [碰撞体截图和字段](../interfaces/README.md) |
| 坐标映射及受控标定 | [DEV-005B](dev005_calibration.md) | [第二次采集](../GameDate/step2/calibration/report.md) |
| FK、IK 与离线腕部逆解 | [DEV-005C](dev005c_control.md) | [第三次采集](../GameDate/step3/calibration_next/report.md) |
| 综合采集和 EXP-009 | [DEV-006B](dev006_master.md) | [第四次采集](../GameDate/step4/master_capture/report.md) · [实机题库](../data/processed/exp009_real/summary.json) |
| 运动求解和 Timeline | [Motion V0.2](dev_motion_v02.md) · [V0.2.1](dev_motion_v021.md) | [原生委托与退出记录](../GameDate/motion_bridge_master/report.md) · [离线轨迹](../data/processed/timeline_native/report.json) · [原生单轨和双轨实机联调](../experiments/timeline_readback/交接.md) |
| 场景卡与软件双入口 | [框架复用评估](../OnionProtocol-Keyframe-beta-/KKAI-框架复用评估.md) · [构建与补丁](../OnionProtocol-Keyframe-beta-/KKAI-项目接续.md) | [K 帧](../OnionProtocol-Keyframe-beta-/K帧研究/K帧调查与复用报告.md) · [MCP 与内置 API](../OnionProtocol-Keyframe-beta-/双接口研究/双接口与整场景开发.md) |

## 复现

从 Git 克隆后可执行 `python -B research/_catalog/verify_archive.py --checkout` 核对仓内档案。完整本地档案执行 `python -B research/_catalog/verify_archive.py --all`。Git 版保留研究索引里的来源、哈希和历史实验路径，工具链、个人配置、临时采集目录、旧打包件及第三方全文留在采集机。

[常驻工作室与合批命令](../experiments/timeline_readback/交接.md#常驻工作室) · [联合采集清单](并行任务与对话提示词.md#实机任务清单)

从项目根目录运行。实机观测采用 U，四元数按 xyzw 存储，Unity 位置换到 KKAI 采用 (x,z,y)。完整仿射变换用于位置，旋转单独处理。原始度数、局部朝向、末端世界位置应分别比对。

[常用脚本](../scripts/README.md) 列出输入输出。旧测试从 GameDate 直接找标定目录。下面这段命令在临时目录里还原旧布局，覆盖原来会跳过的四个测试类。2026-12-31 在 KKAI 环境实跑 66 项，全部通过，跳过 0 项。

```powershell
@'
from pathlib import Path
from tempfile import TemporaryDirectory
import os, shutil, subprocess, sys

root = Path.cwd()
data = root / 'GameDate'
stage = root / 'OnionProtocol-Keyframe-beta-' / '.build-44621fb'
sources = ['step1', 'step2/calibration', 'step3/calibration_next',
           'step4/master_capture', 'motion_bridge_master']
with TemporaryDirectory(dir=stage, prefix='kkai-tests-') as tmp:
    for rel in sources:
        shutil.copytree(data / rel, Path(tmp) / 'GameDate' / Path(rel).name)
    env = dict(os.environ, PYTHONPATH=str(root / 'src/python'), TEMP=tmp, TMP=tmp)
    result = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover',
                             '-s', str(root / 'tests'), '-v'], cwd=tmp, env=env)
sys.exit(result.returncode)
'@ | python -B -
```

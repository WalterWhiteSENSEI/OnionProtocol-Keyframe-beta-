# 数据处理与复现脚本

[项目首页](../README.md) · [开发记录和完整回归命令](../docs/README.md)

| 任务 | 入口 | 主要输入或结果 |
|---|---|---|
| 语料提取 | [extract_corpus.py](extract_corpus.py) | [文献](../research/references/) → [按页文本](../research/corpus/README.md) |
| 快照和合成题库 | [demo_snapshot.py](demo_snapshot.py) · [prepare_exp009.py](prepare_exp009.py) | [合成数据](../data/synthetic/) |
| 人体采集与标定 | [原始](inspect_game_capture.py) · [坐标](inspect_game_calibration.py) · [控制器](inspect_game_control.py) | [step1](../GameDate/step1/) · [step2](../GameDate/step2/calibration/) · [step3](../GameDate/step3/calibration_next/) |
| 综合采集和题库 | [inspect_game_master.py](inspect_game_master.py) · [run_exp009_real.py](run_exp009_real.py) | [step4](../GameDate/step4/master_capture/) · [题库](../data/processed/exp009_real/) |
| 时间轴 | [demo_motion.py](demo_motion.py) · [audit_timeline_native.py](audit_timeline_native.py) | [运动采集包](../GameDate/motion_bridge_master/) · [离线比对](../data/processed/timeline_native/) |

脚本从项目根目录运行，解释器见 [环境声明](../environment.yml)。老脚本里的默认采集路径早于 step2 至 step4 分目录。重算时显式指定输入与新输出目录。inspect_game_control.py 等脚本使用固定路径，按开发记录在临时目录中还原布局并运行。历史 register 脚本只负责追加旧里程碑，现行技术导航见 [开发协作指南](../agentreadme.md)。

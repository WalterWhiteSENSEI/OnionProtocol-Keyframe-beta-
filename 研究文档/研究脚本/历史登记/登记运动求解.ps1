$marker = '## Motion V0.2 - 本地参数化运动求解器'
if (-not (Test-Path 'agentreadme.md') -or -not (Select-String -Path 'agentreadme.md' -SimpleMatch $marker -Quiet -Encoding UTF8)) {
@'

## Motion V0.2 - 本地参数化运动求解器

- src/python/kkai/motion_model.py：通用研究骨架及实机仿射骨架后端。
- src/python/kkai/motion_solver.py：多目标与硬软约束求解、独立验收。
- src/python/kkai/motion_timeline.py：参数轨道、时间插值、动态目标、采样修正、平滑及时间伸缩。
- src/python/kkai/motion_tools.py：17个本地LLM工具协议和调用记录（尚未调用模型）。
- scripts/demo_motion.py：真实三维数值演示与离线JSON/PNG/HTML。
- tests/test_motion_v02.py：新增自动化测试；保留原有测试。
- docs/dev_motion_v02.md：模块设计、单位、调用与限制。
- GameDate/README_MOTION_BRIDGE_MASTER.md：集中动画接口及闭环补采任务。
- scripts/register_motion_v02.ps1：本项目登记脚本。
- 输出 data/processed/motion_v02/；默认不写游戏、不联网、不开发UI。
- 状态：参考环境验证；本机与实际动画执行待复核。
- 继续遵守 UI、正式功能与交互共同设计；优先使用实测碰撞数据，不虚构未标定字段。

'@ | Add-Content -Encoding UTF8 agentreadme.md
}

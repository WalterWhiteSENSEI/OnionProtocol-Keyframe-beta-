# KKAI Motion V0.2：本地参数化运动求解器与工具协议

## 范围与运行

在 DEV-006B 基础上新增，不改 EXP-001~008、原始 GameDate 或既有算法文件。Python NumPy/SciPy，绘图使用 Matplotlib/Plotly。`PYTHONPATH=src/python`；`python -m unittest discover -s tests -v`；`python scripts/demo_motion.py`。支持 `--no-game`（不要求实机数据）、`--no-plots`、`--capture`、`--game-frame`、`--output`。默认读取 GameDate/master_capture；输出 data/processed/motion_v02。所有参数是数学模型/历史实测数据的离线候选，不执行游戏、不调用 LLM、不设计 UI。

## 模块

- `motion_model.py`：统一 Pose 后端。ResearchRig 63节点/76通道（根6、躯干、双臂、双腿、30指节自由度）；右手、X右Y前Z上，m/rad；质量点、关节范围及胶囊均为研究示意参数。GameRig 在 master 的纯FK基准上读取994个仿射节点，只开放同帧启用且有响应证据的20条控制路径（60个 raw Euler deg 通道）。ZXY 固定轴、独立旋转链、矩阵含非均匀缩放。长度U，不混入SI。原始绝对Euler的±30°局部试验范围不是人体关节限位。GameRig没有标定质量模型、完整解剖限制或独立根运动写入能力；38个当前帧筛选代理随骨骼仿射计算端点，半径保持基准值，宿主相对骨骼变换固定，剪切/半径和真实自碰撞过滤关系仍待实测。只能显式选取代理对做几何诊断。
- `motion_solver.py`：位置、朝向、方向、距离、参数、接触间隙、最小间隙、高度及显式支撑点的联合目标。位置可以指定世界或某骨骼局部旋转参考系；direction使用骨骼局部+Z（非掌面法线）；朝向目标xyzw，误差rad。支持活动通道选择、参数上下限、硬目标验收容差、软目标权重和参考构型正则项。先 bounded least_squares，再在硬约束不达标时 SLSQP 细化；每个硬目标 `norm(residual)<=tolerance` 独立核验，optimizer_success 不是达标。局部优化失败不是无解证明；不保证优化迭代始终可行。
- `motion_timeline.py`：秒制独立参数轨道，支持 linear/pchip/smoothstep/hold，未建轨道保持初始值；关键帧包含0隐式基准与独立时间戳。持续目标、空间目标轨迹；orientation目标轨迹用SLERP（最短路径，长旋转应显式增加目标键）。raw Euler曲线按分量插值，不强行做SLERP后逆解Euler。生成以采样点为主，默认锁定用户直接关键帧；活动区间目标可以通过局部逆解投影修正，插入新帧后独立检查，不自动修改既有锁定键。密集输出插值为linear（纯hold无修正时为hold）。`repeat`要求首尾参数相等，不保证速度连续；`retime`统一时间伸缩；`smooth_candidate`对采样序列二阶差分做二次正则，锁定端点/作者键，只有采样约束仍通过且目标下降才接受。速度/加速度为差分指标，未实施动力学/力矩约束或全局非线性轨迹优化。所有验证均离散采样，不是连续碰撞证明。
- `motion_tools.py`：provider-neutral JSON工具协议，17个本地函数（describe, create_timeline, get_pose, query_spatial_relation, check_gap, solve_pose, set_keyframe, commit_solution, remove_keyframe, add_interval, add_goal_track, get_timeline, generate_motion, smooth_motion, retime_motion, validate_motion, export_motion）。修改轨道清除过期运动和求解；失败导出默认拒绝，可显式 allow_failed 保存研究失败样本（仍 offline_only）。生成、修改及导出没有直接游戏写入或任意文件访问。`tool_manifest()`为JSON schema草案，供应商适配/调用预算/沙箱/授权后续开发；`dispatch`的日志供研究复核，非长期项目存储或安全边界。
- `scripts/demo_motion.py`：多目标双腕位置/朝向、动态手-躯干碰撞、根横移双脚锁定、真实骨架右腕运动（脚本工具调用，不是LLM）。生成 JSON/PNG/离线HTML/工具记录。
- `tests/test_motion_v02.py`：14项新增自动化测试（包括局部不可行、硬软目标、FK回放、锁定、旋转SLERP、平滑及时间伸缩）。
- `GameDate/README_MOTION_BRIDGE_MASTER.md`：集中式实机动画调查任务；包含旧问题补采，不重复371帧。
- `scripts/register_motion_v02.ps1`：幂等追加README，不覆盖旧项目记录。

## 直接工具调用示例

```python
from kkai.motion_model import ResearchRig
from kkai.motion_tools import MotionSession, tool_manifest
s=MotionSession(ResearchRig())
print(s.dispatch('describe', {}))
s.dispatch('create_timeline', {'duration_s': 2.0, 'fps': 30})
s.dispatch('set_keyframe', {'time_s': 1.0, 'values': {'right_elbow.x': 1.0}})
s.dispatch('generate_motion', {'active': ['right_elbow.x']})
print(s.dispatch('export_motion', {}))
```

实际 LLM 不应自行解释 raw game degrees 为解剖屈曲角；调用 describe 查询本次后端、单位、可用通道、骨骼和代理标识；必要时查询求解结果，达标后 commit；对所有运动进行验证；日志保存实际请求和响应。使用 GameRig 的导出包含会话、基准快照hash、controller IDs、stable bone paths、expected_before；不能作为 live command 使用。新会话须重建基准并重新求解。游戏 Timeline 具体格式暂未知。

## 本阶段研究验证与边界

参考环境：双腕联合位置及旋转目标通过；手-躯干检测从负间隙到正间隙；两脚前后两个采样点在根横移时保持位置；真实骨架腕部路径通过离线容差。具体值以运行生成的 report.json 为准。该结果只支持当前任务和模型的数值正确性，不能证明全身所有碰撞、临床合理性、动力学稳定、任意动作或跨人物泛化，也尚不能证明LLM准确率提升。

后续必需外部数据：实际 Timeline轨道/插值/保存加载、批量写入与刷新时序、新会话实机闭环；其余解剖、体型及碰撞标定见综合任务书。UI、正式产品功能、交互仍须与负责人共同设计。用户确认的运行架构：纯参数化生成，LLM自主规划、直接参数/空间目标混合、工具求解反馈，本地确定性计算，无需动作模板或图像生成。

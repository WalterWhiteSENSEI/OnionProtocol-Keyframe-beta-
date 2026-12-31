# KKAI 实验目录

[项目首页](../README.md) · [推导笔记](../research/knowledge/README.md) · [分工与提示词](../docs/并行任务与对话提示词.md)

## 人体和空间表征

| 实验 | 程序 | 可以复查的结果 |
|---|---|---|
| EXP-001 | [参考系与刚体不变量](exp001_reference_frames.py) | [本轮复算](exp001_result.txt) |
| EXP-002 | [旋转顺序和骨骼朝向](exp002_rotation_representation.py) | [本轮复算](exp002_result.txt) |
| EXP-003 | [骨骼树和正向运动学](exp003_forward_kinematics.py) | [日志](exp003_result.txt) |
| EXP-004 | [双骨链解析 IK](exp004_analytic_ik.py) | [日志](exp004_result.txt) |
| EXP-005 | [数值 IK](exp005_numerical_ik.py) | [报告](exp005_report.md) · [日志](exp005_result.txt) · [图与数据](figures/exp005/) |
| EXP-006 | [解剖关节约束](exp006_joint_constraints.py) | [报告](exp006_report.md) · [日志](exp006_result.txt) · [图与数据](figures/exp006/) |
| EXP-007 | [空间几何、接触与支撑](exp007_spatial_constraints.py) | [报告](exp007_report.md) · [日志](exp007_result.txt) · [图与数据](figures/exp007/) |
| EXP-008 | [人体空间语义](exp008_pose_semantics.py) | [报告](exp008_report.md) · [日志](exp008_result.txt) · [图与数据](figures/exp008/) |
| EXP-009 | [题库与评分](../scripts/run_exp009_real.py) | [合成数据](../data/synthetic/exp009/) · [实机题库](../data/processed/exp009_real/summary.json) · [分组定义](../docs/dev006_master.md)。真实模型结果待测 |

从项目根目录运行，例如 `python -B experiments/exp001_reference_frames.py`。EXP-001 用合成坐标检查往返、相对向量与肩腕距离，往返误差和相对向量误差阈值为 1e−12 m。

## 时间轴和后续复算

[Motion 演示](../data/processed/motion_v02/) · [历史输出](motion_v02_result.txt) · [离线插值误差](../data/processed/timeline_native/native_error.png) · [原生调用观测](../GameDate/motion_bridge_master/execution/timeline_delegate_witness.json)

| 用现有实机记录回答的问题 | 复算和证据 |
|---|---|
| 一份动作换身高后手腕走多远？ | [两种身高实播](timeline_readback/联合采集/连续任务回归/rebind/summary.json) · [同输入 FK 对照](timeline_readback/联合采集/body/summary.json) |
| 相机、灯光和材质能读回哪些值？ | [机位与灯光附挂](timeline_readback/联合采集/scene/summary.json) · [材质槽隔离](timeline_readback/联合采集/material/summary.json) |
| 两个人物共用骨骼路径，重载后谁在动？ | [三维动作、冲突和草稿复读](timeline_readback/交接.md) · [三会话复算](timeline_readback/roundtrip.json) · [实验卡](timeline_readback/card/arm-card.png) · [改后卡](timeline_readback/draft/edited.png) |
| 原生播放时，肩肘两条轨能把右腕带到哪？ | [实机与复现](timeline_readback/交接.md) · [四会话验收](timeline_readback/summary.json) |
| 一条右肩轨上两个键，中间的腕部位置怎么算？ | [计算方法与退出记录](timeline_readback/交接.md) · [5 个预测点](timeline_readback/preflight.json) |
| 世界坐标投到屏幕上，和工作室读数差多少？ | [右腕算例](camera_projection/交接.md) · [672 个骨点](camera_projection/points.csv) · [56 帧](camera_projection/frames.csv) |
| IK 目标已到，为什么前臂还差 0.076417 U？ | [控制器和骨点对照](body_residuals/交接.md) · [逐项残差](body_residuals/residuals.json) |

## 求解器性能对照

使用 [1 秒右腕目标轨迹](../GameDate/motion_bridge_master/generated/game_motion.json)。右肩、右肘共 6 个自由度，手腕有指定键，位置容差为 0.002 U。四组均使用现有 SciPy 优化器和同一套生成、补点逻辑。输入含 54 个控制器，原实现每次姿态评估都会计算 994 个节点、19 个标志点和 38 个碰撞代理。本例只约束右腕的位置，局部对照只求它依赖的 15 个节点。给多目标动作加入接触或避碰约束时，需要把有关的骨链和碰撞体一起纳入计算。

| 姿态评估实现 | 生成及补点中位数 | 姿态评估次数 | 相对原实现 |
|---|---:|---:|---:|
| Python / NumPy 全骨架 | 5,546.87 ms | 6,021 | 1.00× |
| C++ 全骨架 FK，保留 Python 标志点和碰撞代理 | 2,076.29 ms | 5,915 | 2.67× |
| Python / NumPy 右腕链 | 643.41 ms | 6,021 | 8.62× |
| C++ 右腕链 | 449.44 ms | 5,915 | 12.34× |

**等量计算**　在原轨迹 101 个固定输入上，只计全骨架世界矩阵和旋转矩阵的 FK 计算，10 轮中位数分别为 55.5785 和 3.9636 ms。C++ 原型含逐样本调用开销，耗时约为现有实现的 1/14。逐元素最大绝对差 1.78×10⁻¹⁵。该比值包含两种实现的内存访问和循环组织差异。

**整段生成**　固定为右腕链后，换用 C++ 的生成及补点耗时又减少约 194 ms，速度比为 1.43×。两种实现的姿态评估次数不同。

**动作验收**　四组均生成 13 个时刻，使用原始全骨架模型在 101 个时刻复查，最大右腕目标误差低于 0.001368 U。两种 Python 路径都复现原角度。两种 C++ 路径的右肘 Y 角分量在 0.6 s 与原解相差 1.405°。另取 C++ 右腕链结果核对，该时刻右肘局部旋转夹角约 1.503°。同一时刻两解的肘部位置相差 0.002979 U。两组动作都满足腕位约束，肘部姿态仍有差异。后续回归需同时检查肘部姿态、关节限位、轨迹连续性及碰撞。

**测量范围**　i7-14650HX，Windows x64，GCC 6.2.0，Python 3.11.18，NumPy 2.4.6，SciPy 1.17.1。初测波动较大，正式计时固定逻辑处理器 4，各方案预热后轮换运行 5 次，计时覆盖 generate 和 refine。编译、载入、独立验收、Go 通信、游戏播放与模型请求均在计时范围外。完整原生优化器的端到端耗时待测。

[各轮原始记录](solver_benchmark/result.json) · [对照脚本](solver_benchmark/compare.py) · [C++ FK](solver_benchmark/fk.cpp)。使用项目环境和 64 位 MinGW-w64。可通过 `--cxx` 指定编译器，`--cpu` 指定逻辑处理器。临时 DLL 在测试结束后清理。

```powershell
python -B experiments/solver_benchmark/compare.py --cxx 'D:/FPGA/Xilinx/Vivado/2020.2/tps/win64/msys64/mingw64/bin/g++.exe' --cpu 4 --repeats 5
```

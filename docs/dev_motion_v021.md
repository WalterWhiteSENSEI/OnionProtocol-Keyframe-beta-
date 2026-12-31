# Motion V0.2.1 — Timeline 插值适配与硬约束修正

记录日期：2026-12-03。保留 DEV-001 至 Motion V0.2 的原记录；本记录为未来论文软件实现部分的索引，不是论文正文。

## 输入与验收

GameDate/motion_bridge_master（用户提交的原始包）登记 72 文件哈希、大小均匹配，内层基准 9 文件通过。会话 7ed246f061b94e33908ab00bff686b1e。994 Transform、60 碰撞体、141 控制器、54 身体及手指 FK 路径；162 参数通道。Timeline 1.5.6 实测 12 个脱离轨道树的委托工况，实际播放/注册轨道/保存加载未验证。两次进程退出，原因未知，0 帧实际运动反馈，候选不得执行。保留原始报告及失败日志。

## 修改

- motion_solver.py：SLSQP 约束引入相对 1e-5 的内部余量，独立验收容差不放宽；若仍未通过，保留可行初始状态或尝试仅硬目标的有界最小二乘投影。非全局可行性证明。
- timeline_native.py：完整 XYZ Guide 旋转轨按 SciPy 最短路径 SLERP + 线性时间因子建模。原始绝对 ZXY Euler 保留为参数，内部回转选择邻近 Euler 图；奇异处及大角度、超试验范围、非线性/超调曲线需另行验证。输出仅对变化的控制器建立完整旋转轨候选，记录 session、snapshot hash、前值、骨骼路径、owner/id 提示，executable=false；不是游戏 XML、不是实际写入命令。运行时身份与绑定需要重新解析。
- audit_timeline_native.py：检查包完整性、基准匹配、独立复算委托和实际腕部轨迹，并输出 JSON、PNG、HTML。未注册轨道，不修改游戏。
- test_motion_v021.py：6 项新增测试。参考环境完整 66 项测试通过；旧硬软优先测试复现失败后修复，严格误差 0.009999900000000284 rad（容差0.01）。冲突硬目标仍失败。

## 数值结果

13 个输出点，3 个变化控制器，按 0.01s 网格与原始 K 帧并集去重后 101 个采样时刻。原 Euler 线性最大腕误差 0.001372905 U；SLERP 模型最大 0.001367679 U；二者腕位置最大差 0.0000643153 U，最大控制旋转差 0.0899003°。容差 0.002 U，SLERP 采样失败数0。由实测原始线性 XYZ 样本拟合端点后独立复算 SciPy SLERP，委托读回旋转最大差 0.00535555°；位置/缩放原始值差为0。与报告 Unity 自身比较角差0的测量方式不同，不将两者等同。数值通过不等同于真实动画运行通过。

## 限制

只支持当前 FK-only、完整 Guide rotation、线性曲线的离线适配；无真实 Timeline 注册、时钟、原生曲线及存储实测。碰撞体半径仍固定，解剖和米制未标定，游戏运行中可能有其他插件覆盖。导出不能直接执行，也不允许将旧会话 ID 用于新会话。后续轻量 C# 游戏桥接及外部 MCP Server 分离，遵循 docs/KKAI_RESEARCH_DEVELOPMENT_RULES.md，不安装整体 KKAI 插件，不设计 UI。

## 复现

```powershell
$env:PYTHONPATH = (Resolve-Path 'src/python').Path
python -m unittest discover -s tests -v
python scripts/audit_timeline_native.py
```

输出 data/processed/timeline_native/。后续论文集中写入时，保留本记录及原始证据，区分离线预测、委托观测和实际播放。

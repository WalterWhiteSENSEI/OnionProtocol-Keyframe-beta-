# DEV-006B 综合采集接入与 EXP-009 实机题库

## 输入

`GameDate/master_capture/manifest.json` 及同目录 sessions、dataset 等原始文件。读取，不修改原始采集数据。基于已标定的 B 坐标转换（U 保留为 Unity Unit）、ZXY 绝对 FK 约定。此实现限于当前采集会话和已验证的控制路径；不存在可直接执行的游戏命令。UI、产品功能、交互设计须经项目负责人讨论。

## 文件

- `src/python/kkai/game_master.py`: 文件完整性、仿射矩阵、会话和引用校验、纯 FK 工况回放、紧凑实机姿态、同会话离线腕部逆解。
- `src/python/kkai/master_benchmark.py`: 按姿态族及相同局部 FK 矩阵合并分组；生成 A/B/C 三种表征的实机题库。
- `scripts/inspect_game_master.py`: 校验与导出、真实骨骼三维 PNG/HTML。
- `scripts/run_exp009_real.py`: 可选 HTTP chat-completions 兼容研究客户端、离线评分、日志和断点继续；需明确指定请求 URL 和模型，密钥只读环境变量。不会自动调用。
- `tests/test_dev006_master.py`: 原始采集回归测试。
- `GameDate/README_MASTER_FOLLOWUP.md`: 后续实机执行验证集中任务（非启动 EXP-009 的前置条件）。
- `scripts/register_dev006_master.ps1`: 幂等 README 登记。

运行：`$env:PYTHONPATH = (Resolve-Path 'src/python').Path`，`python scripts/inspect_game_master.py`。输出 `data/processed/game_master/` 与 `data/processed/exp009_real/`。依赖现有 NumPy、SciPy、Matplotlib、Plotly。无需新依赖。

## 实验设计

200 姿态、100 编辑对，按 100 个局部构型/姿态族连通组划分（120/40/40 姿态；1,200/400/400 道题/组）。局部矩阵按五位小数去重，不是近邻或跨角色去重。A: 19 个暂定语义骨骼原点及世界四元数、角色根旋转矩阵、根位置；B: A 加计算量；C: B 加标签。参考系 root 是 Studio 根 Guide 旋转参考系，非解剖骨盆参考系，不反演缩放。位置阈值 0.02 U，角度阈值 8°（探索性选择，适配目前幅度较小样本，后续独立样本须冻结阈值）。折角无符号。world/root 关系一致题类别偏斜（194/6）；左右腕关系一致题 96/104。C 基本题含直接标签，只测试确定性辅助后的信息使用；两类组合题仅提供组成事实。按题类单独报告；不得据此单独宣称模型空间推理能力提升。正式运行前冻结测试集、提示词、模型版本、采样配置。多数类基线由 train 计算。当前只有一个角色，不能评估跨角色泛化。无掌背符号、真实接触、米制尺度、真实生理角限制标签。样本是观察姿态，不保证自然或物理可行。

### 运行对照

在用户明确授权外部模型数据传输后，按 A/B/C 分别运行。`--endpoint` 是完整 POST 请求 URL（由用户选择的服务提供），`--model` 是实际模型标识，`--temperature` 可选，省略时使用服务默认设置。若需要鉴权，在本机环境变量 `KKAI_LLM_API_KEY` 设置密钥，勿写入文件或聊天。可用 `--limit 5` 做接口烟测；正式结果必须全量完成且同设置。示例仅占位，不含可用 URL：

```powershell
python scripts/run_exp009_real.py --arm A --split test --answers data/processed/exp009_real/answers_A.jsonl --endpoint $env:KKAI_LLM_ENDPOINT --model $env:KKAI_LLM_MODEL
```

将 `A` 改为 `B`/`C` 及相应文件名。评分也支持 `--score-only` 与外部 `{"id":"...","answer":"..."}` JSONL。自动记录返回模型名、usage（若服务返回）、耗时、缺失及每题类准确率；不自动重试失败请求，续跑需相同配置。外部模型实际能力和费用尚未测试。没有模型准确率结果。

## 实机控制边界

37 组 FK 目标成功、2 组失败均保留。FK 预测只验证跟踪骨骼，不能替代全游戏求解。IK 控制和最终末端结果分开。离线候选在已记录基准帧求解，标记 executable=false；新会话必须实时采集、重新求解和门控，不可直接写入旧值。全身人体联合约束、掌面符号、实际自碰撞与 J694 对应、动态物理均尚未解决。

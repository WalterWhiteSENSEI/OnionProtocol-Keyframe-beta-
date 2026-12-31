# DEV-002/003 内部快照与空间查询；EXP-009 预备实验

本阶段只新增内部工程模块、实验脚本、测试及数据采集说明。旧实验与 DEV-001 文件不修改；没有 UI、正式产品功能或网络/游戏操作。UI、功能和交互需与负责人讨论。碰撞体实际数据采集见 GameDate/README.md（保留目录拼写）。

- `src/python/kkai/snapshot.py`：`kkai.snapshot.v1` 规范化刚体快照；单根骨骼树、最终世界变换、显式语义映射、解剖旋转、局部球/胶囊代理、显式碰撞检测对。支持 JSON 往返、局部变换恢复；不假定实际快照可恢复原控制器参数。
- `src/python/kkai/query.py`：相对位置、距离、无符号几何屈曲角、解剖方向、几何代理间隙、姿态差异。单位 m/rad，角度展示可另行转换，方向轴标签相对指定参考系；缺解剖映射时报错，禁用碰撞体不参与配置对检测。
- `src/python/kkai/benchmark.py`、`scripts/prepare_exp009.py`：固定随机种子合成姿态，A 原始坐标与四元数、B 增加连续几何、C 再加离散语义。默认 24 个姿态 × 6 问题 = 144 条/组。导出提示与答案键；严格按 ID 与选项字符串评分，缺失计错。每个问题/组独立调用、相同模型版本与推理设置，答案键不得提供模型。测试使用同一确定性查询生成答案，因此仅测该规则体系下的任务准确率；部分 C 输入直接包含答案相关标签，度量的是显式几何/语义计算外包的效益，并非模型三维推理能力本身。含跨参考系组合题，但类别不保证平衡；正式实验前应扩充独立校验、边界/冲突样本及实机数据；目前未调用 LLM，无准确率结果。
- `scripts/demo_snapshot.py`：合成骨架 JSON、facts.json 及 Plotly 交互三维骨架诊断图（沿用实验可视化，不是产品 UI）。
- `tests/test_dev002_003.py`：6 项新增测试，与原 10 项共同运行。
- `GameDate/README.md`：真实游戏只读采集任务与原始数据约定 `kkai.game.raw.v1`。原始数据不是 `kkai.snapshot.v1`，需要根据真实证据实现转换器；禁止将缩放/镜像直接当刚体变换，不能假定骨骼映射、骨长及碰撞器尺寸。

## 本机运行

```powershell
$env:PYTHONPATH = (Resolve-Path 'src/python').Path
python -m unittest discover -s tests -v
python scripts/demo_snapshot.py
python scripts/prepare_exp009.py
```

数据生成在 `data/synthetic/dev002/`、`data/synthetic/exp009/`，不覆盖真实游戏文件。评分示例：`python scripts/prepare_exp009.py --answers path/to/answers_A.jsonl`，每行 `{"id":"p000_body_z","answer":"above"}`（仅格式示例，非真实模型回答）。

参考环境运行：原有与新增共 16 项测试通过；生成 144 问/组；示例骨架与知识文件生成成功。下一阶段阻塞：实际 CharaStudio 原始数据、坐标/单位标定和控制器映射未取得；正式 LLM 调用方式、模型和产品功能未经确认。

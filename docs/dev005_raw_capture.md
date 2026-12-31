# DEV-005A：Koikatu 只读原始数据接入

本阶段基于首份 `GameDate.zip` 的实际采集文件及 `report.md` / `evidence/local-api.txt`，没有执行游戏写入。DEV-004 的模型调用与科学评价暂未开展；先补实机数据链。

- `kkai/game_raw.py`：原始帧读取，父子仿射矩阵一致性检查，原始位置/几何角查询，按已取证 DynamicBoneCollider.Collide 计算几何输入。保留原生 Collider 原始参数，拒绝未经证实的几何转换。
- `scripts/inspect_game_capture.py`：诊断数据导出和真实三维骨架/碰撞代理图；不是正式 UI。
- `tests/test_dev005_raw.py`：6 项新测试，使用本地 GameDate 首帧。未安装实机数据时明确跳过。
- `GameDate/README_CALIBRATION.md`：第二阶段实机标定任务。不覆盖既有 README 或数据。

## 关键区别

原始 Unity 仿射矩阵含缩放。位置由 world_position 读取；碰撞中心线使用完整宿主矩阵，不能用关联骨骼的矩阵或正交化后的矩阵代替。DynamicBone 半长 max(0,(height-radius)/2)，世界半径 radius*abs(lossyScale.z)，零半径保留原始记录。预览只绘制有骨骼关联、有登记、启用、激活、Outside、正半径的 DynamicBone 组件（本帧 37）。预览不是完整人体碰撞模型，不是实际碰撞事件。所有 60 条均输出原始字段；原生 19 条几何留空。

`to_rigid_snapshot` 仅在调用者明确提供实测正交基 B、正长度比例 s、证据后使用。p'=s B p，R'=B R B^T；R 来源为实测 world quaternion 而非从缩放矩阵直接截取。局部坐标也重标记为 B 基。该转换是当前帧的刚体投影，不等价于游戏仿射 FK 或姿态控制器。碰撞几何先在原始世界计算，再转换并相对刚体骨骼烘焙，不能用于预测改变缩放后的碰撞几何。无真实标定前不生成 SI Snapshot。测试使用人工基与比例仅验证代数，不代表实机标定。不填解剖轴和自碰撞对；仅显式传入已验证 landmark 名称。

## 运行

从项目根目录：`$env:PYTHONPATH = (Resolve-Path 'src/python').Path`，运行 `python scripts/inspect_game_capture.py`，输出 `data/processed/game_initial/` 下 summary.json、raw_facts.json、collider_geometry.json、raw_capture_3d.png、raw_capture.html。所有原始长度标为 Unity world unit。几何屈曲角无符号，不是解剖关节角。

参考环境 22 项测试通过（此前 16 + 新增 6）。首帧独立采集校验通过。待第二批坐标、FK/IK 及解剖轴标定；真实骨骼静止构型、联合约束、模型评价与产品 UI 均未完成。UI、产品功能、交互设计须与项目负责人讨论。

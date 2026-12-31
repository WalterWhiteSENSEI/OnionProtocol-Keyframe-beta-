# DEV-005B — 实机坐标标定与仿射 FK 回放

输入 `GameDate/calibration/` 正式采集批次（35 帧、同一会话）；不要用 calibration-baseline.zip 覆盖正式 baseline，该压缩包为另一会话。初次采集现放在 `GameDate/step1`，原始测试兼容旧目录。

## 坐标与单位
B = [[1,0,0],[0,0,1],[0,1,0]], det B = -1。点/向量 p'=Bp，旋转 R'=BRB^T（不是 BR），仿射矩阵 T'=H T H^T，H=diag(B,1)。Unity unit 不等于已标定的米；禁止写入 SI Snapshot，直到获得证据。character_root 参考系按角色根世界四元数定义，不冒充骨盆解剖系。右肩、右肘、右腕仅验证到控制器对应部位；其余映射保留 tentative。

## 离线回放
以 FK 模式启用帧的局部仿射矩阵为基准，替换已验证控制骨的局部旋转，保留局部位置和缩放，沿父子链矩阵相乘。绝对控制参数不是解剖角。总开关、Body、条目及 FK 组件需启用，且 Final IK 不生效。支持三关节单轴及右肘 X/Y 双轴（先 X 后 Y）；仅在所测角度/姿态有直接实测证据，其他输入属于预测，不能保证准确。其他局部变换冻结，未模拟变形骨、辅助骨、动态骨、Final IK。禁止把回放结果直接当作实际写入成功。

19 组对照中最大局部旋转误差 1.78647e-6 deg；三个已验证关节点最大位置误差 1.77314e-7 U；全节点最大误差 0.132216 U。FK 关闭反例成立。IK 目标/实际骨骼分开读取，三轴最终距离为 0.021317590、0.000927979、0.000927990 U，不推断失败原因。根平移与旋转三轴分别验证；最终 19 个语义点位置恢复，141 控制器输入状态恢复，全节点残差约 0.000371 U。

## 新增文件
- `src/python/kkai/game_calibration.py`：坐标变换、受控 FK 回放、IK 反馈、正式批次校验。
- `scripts/inspect_game_calibration.py`：输出 JSON 和 PNG、离线 Plotly HTML（科研诊断，无产品 UI）。
- `tests/test_dev005_calibration.py`：8 项实机回归测试。
- `tests/test_dev005_raw.py`：仅增加 step1 目录兼容。
- `GameDate/README_CALIBRATION_NEXT.md`：下一次采集任务。
- `scripts/register_dev005_calibration.ps1`：README 登记。

30 项测试在现有数据下通过。尚无在线写入、全身 IK、解剖标定、真实自碰撞过滤关系及米制比例。不得混用两个会话的 ID。UI、正式产品功能、交互方式仍需共同讨论。

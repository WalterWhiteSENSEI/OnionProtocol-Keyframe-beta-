# KKAI 实机第二阶段采集：坐标、运动控制与静止构型标定

交给 Codex / 本地 Agent。项目 `D:\Code\KKAI`，游戏 `E:\H\Koikatu`，输出统一放在 `D:\Code\KKAI\GameDate\calibration\`。保留第一阶段的 manifest.json、skeleton.json、colliders.json、snapshots/initial.json、collector/ 与 evidence/ 原样。先阅读 GameDate/report.md、collector/README.md、原始采集源码及本文件。

## 当前已经完成，不重复调查

首帧 45578：994 个 Transform、19 个暂定语义映射、60 个碰撞组件、128 FK + 13 IK。离线读取器已实现。DynamicBoneCollider 的实际程序集已给出中心线半长 max(0,(H−R)/2) 与世界半径 R×abs(lossyScale.z)。Unity 原生碰撞器几何语义未验证，不能照搬此公式。此任务重点是建立可复现的受控多帧数据。

## 安全与采集原则

使用已有 Runtime Unity Editor / 一次性协程，尽量复用 collector。任何角色姿态修改、启用 FK/IK、变更控制器、移动物体、临时插件安装均需用户授权；优先在测试场景和角色副本上执行，逐项记录并恢复初始状态，不写回角色卡或场景，不改原游戏文件。允许采集器在 GameDate/calibration/collector 下新增源码，不能覆盖首帧交付。若不能获准操作，返回已获得的只读证据和缺项原因即可。

## 优先任务 1：同角色、多帧、坐标标定（必须）

在同一会话、同一角色、同一层级、不更换体型下采集新基准帧。每次改变单个控制量，采集稳定后的完整快照，恢复基准后再做下一项。每项保存操作前后原始控制字段、世界/局部变换矩阵、帧号、角色关联 ID 与操作者实际动作。跨会话 scene-id 或 sibling index 可能改变：不要用路径字符串假定一致；如必要，提供可审计的旧新 ID 映射，并标注不确定项。

- `baseline` 与 `baseline_repeat`：验证空操作及动态骨骼稳定性。
- `root_translate_x/y/z`：沿明确的 Studio 世界轴分别移动 +0.10 Unity 单位；记录实际输入和根节点世界位移。每项恢复基准。
- `root_rotate_x/y/z`：分别绕明确的世界/局部轴执行 +15°（注明旋转空间、实际输入及观察到的旋转），记录前后矩阵、四元数和坐标变化。必要时再做两轴非交换顺序对照。
- 通过真实角色左右、上、前方的可识别标志或已知朝向的操作来确定轴方向；明确区分原生世界坐标与人体参考系。记录世界轴到 KKAI 右手坐标的 3×3 正交基变换 B（若未验证则 null）。长度单位仍为 Unity unit；只有实际可信的尺度依据才能填 metres_per_unit。若无依据，请明确写 null，不得把人物身高猜成真实米数。可提出需用户确认的项目单位约定，但不能冒充实测。

## 优先任务 2：FK/IK 受控标定（必须）

- FK：从新基准开始，分别启用有关分组，右肩与右肘、右腕各做独立单轴 ±15°（至少正负一个可用轴）；同时保留未启用模式对照。记录真实 GuideObject 参数、写入目标骨骼 ID、目标 Transform.localRotation、最终世界矩阵，以及模式/组/条目开关。若需确定各旋转轴和 Euler 组合顺序，另做双轴非零角度试验，如 15°/25°，不要由单轴实验推断顺序。至少一组右肘和右腕操作要获取完整前后数据。
- IK：记录启用前后模式、右手目标位置与旋转，沿三个明确的轴单独移动目标 +0.05 Unity unit；记录实际骨骼最终状态和偏差。若只允许一个操作，优先右腕目标移动。分别注明 GuideObject、IK target、实际 wrist transform；记录何时和何种模式下生效。
- 将右肩/右肘/右腕解剖屈伸轴、手掌法线、手指方向与实际骨骼局部轴区分开。使用实机截图、明确标志点及对照操作验证；不能用近似骨骼名称当成解剖轴证据。对 19 项语义映射给出 verified/tentative/unknown 及证据；不需要一次完成全部。

## 任务 3：缩放与静止参考构型（可并行，缺失允许）

- 对当前 608 个非均匀缩放节点保留真实 localPosition/localRotation/localScale 和完整 world/local matrix。若获授权，对独立测试对象做均匀及非均匀父缩放对照，测量已知大腿胶囊的 TransformPoint 两端点、lossyScale.z 与组件值；原生 Unity Collider 只在有证据的情况下给出缩放规则。
- 不把 T 姿态、当前零控制器数值或 Mesh.bindposes 自动当成静止局部变换。若确有模型零位来源，记录具体 API/资产/调用路径及对照；若无，只保留 baseline 作为本次实验参考姿态，rest_local_matrix 仍为 null。
- DynamicBone 的消费者登记与全身人体自碰撞不是同一概念。当前 60 个组件中有禁用组件、零半径组件、大范围未关联球体。保持原始记录，不擅自删除，不推测全身碰撞对。J694 的映射若尚未确认则保留未知。

## 输出契约

`GameDate/calibration/manifest.json`、`skeleton.json`、`colliders.json`、`snapshots/*.json` 继续兼容 `kkai.game.raw.v1` 与原采集器字段；同一目录中的每个快照与静态骨骼/碰撞 ID 对齐。manifest.frames 列出全部帧，控制字段以各帧快照为准。若无法保持同一 ID 集合，按会话/角色分子目录导出独立完整采集，再提供 mapping.json，不填造数据。

另交付 `calibration.json`（建议格式，未知为 null）：

```json
{
  "schema": "kkai.calibration.v1",
  "capture_session": null,
  "basis_raw_to_kkai": null,
  "metres_per_unit": null,
  "basis_evidence": [],
  "scale_evidence": [],
  "verified_landmarks": [],
  "anatomical_axes": {},
  "controller_calibration": [],
  "operations": [],
  "unresolved": []
}
```

operations 每项包含 baseline_snapshot、result_snapshot、controlled_field、before_input、after_input、units、coordinate_frame、affected_bone_id、证据路径及是否恢复。controller_calibration 包含实际 target ID、写入空间、单位、轴映射、模式门控和证据，未确认用 null。anatomical_axes 仅填已验证的局部单位方向及其骨骼 ID/零位/来源，不擅自生成角度限位。

附 `report.md`、`evidence/`（受控操作截图、原始日志、测量依据）、`collector/`（修改后的采集器源码）、`evidence/capture-validation.json`。优先取得任务 1、2；任务 3 可以不完成。复用原 validate_capture.py 校验每套数据，实际运行并输出结果；若采集器以独立目录导出，按实际目录验证。不要编写正式 KKAI UI 或功能。完成后将 calibration 目录打包，连同必要新增证据交回。

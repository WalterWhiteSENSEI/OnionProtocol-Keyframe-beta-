# 本机动画接口

证据来自实际安装的 Timeline 1.5.6 和 ShalltyUtils 程序集，以及当前 CharaStudio 的 BepInEx 与 Timeline 模型清单。程序集路径、GUID、依赖和哈希见 `inventory/installed.json`。实时模型的 compatible 字段是插件自己的兼容性查询结果，Guide 的位置、旋转、缩放门控依然需要按目标单独检查。

| 能力 | 已观察行为 | 程序集证据 |
|---|---|---|
| 模型与对象绑定 | 模型通过 owner 和 id 注册。轨道实例关联 `ObjectCtrlInfo` 及可选参数。通用 Guide 轨道的参数使用选中的 Guide，保存为目标根下的相对 `guideObjectPath`；加载通过目标 Transform 与 Guide 映射解析。 | `timeline-signatures.txt` 中的 `AddInterpolableModelDynamic`、`Interpolable::.ctor`；`timeline-il.txt` 的 `TranslateRotationScale` 及其回调 |
| 根平移、旋转、缩放 | `guideObjectPos` 与 `guideObjectScale` 对 `Vector3` 调用 `LerpUnclamped`。 `guideObjectRot` 对两个四元数调用 `SlerpUnclamped`，将 `eulerAngles` 写入 `ChangeAmount.rot`。对临时人物的根位置、根缩放及右肩旋转均有委托实测。 | `TranslateRotationScale` 回调，`execution/timeline_delegate_witness.json` |
| 身体、手指、服装、头发 | Studio FK registry 实际存在 15 个左手、15 个右手、48 个裙摆和 14 个头发条目。逐指节使用独立 Guide。Timeline 还注册 `characterLeftHand` 和 `characterRightHand` 组姿势。 | 同会话 `controller_mapping.json`；`timeline_live_models.json` 对应模型；`CharacterEyesMouthHands` |
| IK 和组切换 | Studio 有 13 个实际目标。场景实时注册的模型含 ShalltyUtils `fkEnabled`、`ikEnabled`，以及 KKPE 的多项解算权重。目标位置和可旋转的末端可由相应 Guide 模型表达。实际求解覆盖顺序、禁用目标行为和框内模式切换尚缺时序实测。 | `timeline_live_models.json`；`shalltyutils-track-il.txt` 的 `LoadedEvent`；基准控制器门控 |
| ShalltyUtils XYZ 子轨 | 实时注册独立的 X/Y/Z 位置、旋转及缩放模型。每个旋转轴委托以当前其他 Euler 分量构造两端四元数再做 Slerp，最后整体回写 Euler。多个轴结果可能依赖执行顺序。 | `shalltyutils-track-il.txt` 的 `LoadedEvent` 和 `b__60_43`、`b__60_44` 等回调 |
| 关键帧和缺省时间 | 轨道使用 `SortedList<float, Keyframe>`。插件的 `AddKeyframe` 用 `Mathf.Approximately` 查询重复时间。首个键默认线性曲线，后续新键可复制前键曲线。前后边界取最近端值，空轨无值调用。两个端点间由左键的 `AnimationCurve.Evaluate` 调制归一化时间。实际最小可分辨间隔随 float 大小变化，尚无实机实测下限。 | `AddKeyframe`、`FindOccupant`、`<Interpolate>b__0` |
| 播放、暂停、停止、跳转 | 插件公开 `Play()`、`Pause()`、`Stop()`、`Seek(float)`、`playbackTime`。播放进度为 `(Time.time - _startTime) % _duration`，单位秒，受 Unity timeScale 影响。前置阶段在 `Update`，后置阶段来自 Expression LateUpdate 补丁。 `SeekPlaybackTime` 改变时钟并依次调用两个阶段，同时间直接返回。 | `Update`、`PostLateUpdate`、`InterpolateBefore`、`Expression_LateUpdate_Patches.Postfix`、`SeekPlaybackTime` |
| 多轨顺序 | 在两个阶段分别递归遍历轨道树。各轨操作按遍历顺序逐条执行，未发现同一时间戳的事务式提交。 | `Interpolate` 和 `<Interpolate>b__0` |
| 道具与附挂 | 基础注册含道具轨道。Guide 参数是对象内部路径，附挂目标的重绑定、移除和实机矩阵尚未验证。 | `BuiltInInterpolables.Item` 与 `ReadInterpolable` |
| 持久化 | `SceneWrite/SceneLoad` 读写 duration、blockLength、divisions、timeScale、轨道树。轨道记录 owner/id、场景对象排序索引、enabled、参数、键时间和值、曲线节点。 `SaveSingleFile/LoadSingleFile` 使用独立 XML 路径。完整测试场景的保存、载入和重放尚未执行。 | `SceneWrite`、`ReadInterpolable`、`WriteInterpolable`、`SaveSingleFile`、`LoadSingleFile` |

## 运行约定

现有示例 `BepInEx/plugins/Console/Lib/vnscenescriptext_timeline10.py` 调用 Play、Pause、Stop 和按秒 Seek。本轮的 `TimelineWitness` 在 Unity 主线程通过已加载的程序集获取三个现有模型，对当前临时人物建立不加入轨道树的 `Interpolable`，调用其前置和后置委托。这样可单独复算插值与 Guide 回写。没有注册可播放轨道，也没有修改全局 Timeline 时钟。

新 Motion V0.2 候选输出的是绝对 XYZ Euler 参数序列。从模型和实机委托证据看，Timeline 通用旋转轨及 ShalltyUtils 的各轴轨均不能直接当作逐帧等价的原始 XYZ 线性插值。对输出序列的等价性仍需逐帧位置与姿态闭环。

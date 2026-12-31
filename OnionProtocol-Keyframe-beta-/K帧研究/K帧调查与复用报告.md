# KKAI 场景关键帧调查与回放对照

2026-12-31　·　OnionProtocol main，提交 `44621fb4b47f70847d973460b43a5bb2c4a0eaeb`　·　本机 KK Timeline 1.5.6、KKPE 2.21.5.0

**原框架能承担场景筛选、无损选轨和 FK 预览。** 这批卡的右臂控制主要落在 IK 目标上，另有 KKPE 直接控制肩和前臂。只找右手 FK 会漏掉主要输入。5 张卡里有 10 个人物同时具备肩、肘、手位置和手旋转这四条活动轨道。原预览器已经能用 8 条曲线通道承载头颈的两个四元数，现阶段可沿用其场景树、轨道列表和播放器。

## 先看这些文件

| 文件 | 用法 |
|---|---|
| 验证版程序（本地 `OnionProtocol.KeyframeCheck.exe`） | 从原版界面的场景卡工具进入。含上一轮骨骼字典顺序修正、本轮计数和预览提示修正。启动前先关闭其他 OnionProtocol 版本，避免切回旧窗口。 |
| [逐卡清单](scenes.csv) · [逐轨清单](tracks.csv) · [模型清单](models.csv) | 用 scene、track 与 object_index 联查。编号从零开始的字段有 track、object_index 和 tree_index。scene 的 S01 从 1 开始。 |
| [控制器覆盖表](control-coverage.csv) · [路径及 CRC32](control-paths.json) · [右臂样本索引](right-arm-cases.csv) | 查看 54 条实测 FK 路径、13 条 IK 工作目标与命中的轨道。右臂索引给出同一对象的轨道号、时间交集和附加 KKPE 轨道。 |
| [S34 七条控制轨](S34-controls.json) · [曲线差值](curve-comparison.json) | 原卡数值按 Single 读入，保留键时间、控制值和四列曲线参数。仅供数据分析。原 XML 字节以源卡和 SHA-256 为准。 |
| [S34 头颈动作](S34-head-neck.onion.json) · [回放核对](playback-audit.json) | 仅头颈 FK，可交给原角色预览的动作 JSON 导入入口。可用本目录的 Node 脚本离线检查。完整窗口预览依赖匹配的播放器组件。 |
| [汇总](summary.json) · [临近键](near-times.csv) · [时间规则](clock-audit.json) | 全样本统计、潜在编辑冲突和首尾边界。 |

## 1　样本和导出

只读遍历本机 `E:\H\Koikatu\UserData\studio\scene`。按顶层、子目录两组分别按文件大小升序排列，同大小沿用遍历顺序。S01 至 S90 为顶层。文件相对路径只保存 SHA-256，记录 XML 偏移、长度与校验值，方便本地复查。按卡计数，相同 XML 也照计。S50 与 S12、S114 与 S07 分别相同，共 88 份不同的非空 XML。

| 结果 | 文件数 |
|---|---:|
| 顶层 KKEx 的 Timeline 含轨道 | 90 |
| Timeline 仅有时间设置 | 10 |
| 已解析 KKEx，未列入 Timeline 插件 | 8 |
| 未建立顶层索引，原回退扫描也未识别 Timeline | 7 |
| 仅 PNG，IEND 后无数据 | 3 |
| 合计 | 118 |

90 张含轨卡的场景版本均为 1.0.4.2。对象树包含 20,988 个对象，其中 297 个人物。共 **17,728 条轨道、722,901 个键、1,598,901 个曲线节点**。17,236 条启用，1,561 条只有一个键。16,540 条有对象引用，都在完整树中找到排序位置，其余 1,188 条没有 objectIndex。运行时还要检查插件、参数和实际 Transform。

逐卡调用原 `exportSceneTimeline`。90 份完整 XML 和源片段逐字节相同，另选每卡键数最多的轨道，90 份 interpolable 元素均与源片段逐字节相同。S20、S34 又通过原 `App.SceneAnalyze` 入口核对对象、时间、轨道和绑定。S34 的 7 轨组合导出单独验证，658 个键全部保留。[调查日志](survey.log) · [桌面后端与回归](regression.log)

S89 和 S90 分别约 1.24 和 1.82 GB。研究程序在 1 GiB 范围内读取 PNG 头，用实际文件长度定位附加段，再分块读顶层索引，累计读到 47,736 个键。研究上限 2 GiB，XML 上限 64 MiB。验证版桌面入口使用原有 1 GiB 限制。大卡兼容可先复用这条按区块读取的路径，避免为显示轨道扫描全部角色资源。

## 2　轨道、控制器和插件

原生场景保存按 Studio 的字典键升序排列，objectIndex 是其中的排名。S34 的 objectIndex 0 指向对象树下标 8、字典键 0。完整场景加载与独立 XML 加载存在差别，`LoadSingle` 把当前选中对象交给 `ReadInterpolableTree`，有指定对象时优先使用它。跨人物转移需按目标对象和完整路径重绑。选轨导出保留源索引，直接导入多人物 XML 的结果待实机确认。[Timeline IL](../../GameDate/motion_bridge_master/evidence/timeline-il.txt)

10 个 owner、77 种 owner/id 组合。用既有实机的 235 条模型注册记录比对，5 条 RendererEditor / targetEnabled 在该记录中没有匹配项。有的 owner/id 对应多个模型，例如 charClothes 有 9 条注册记录。因此需同时保留模型专属参数、分组、路径及启用状态。[注册记录](../../GameDate/motion_bridge_master/inventory/timeline_live_models.json)

**筛选口径。** 同一轨相邻四元数按绝对点积计算最短角差，超过 0.01° 记作有变化。位置或缩放使用欧氏距离超过 0.00001。阈值是本次离线筛选选择。gate 表示场景保存的总开关和对应控制组均开启，运行时骨骼响应仍需实测。统计覆盖整条轨道，含时长外的原键。

| 通路 | 读数与解释 |
|---|---|
| Timeline FK | 54 条已标定路径里 38 条出现于 Guide 轨。2,393 条旋转轨中 2,017 条启用且角度变化，1,976 条通过开关核对，分布在 65 张卡。头 100、颈 86、左手指 944、右手指 846。其余 41 条受开关限制。 |
| Timeline IK | 按实机 base_object_path 末段和游戏添加的 (work) 后缀匹配 13 个目标。968 条轨道中，583 条位置和 110 条旋转启用、有变化且通过开关核对，分布在 45 张卡。右肩位置 39、右肘位置 65、右手位置 46、右手旋转 41。 |
| KKPE | 人物上有 1,067 条 bonePos、boneRot、boneScale。其中 126 条路径命中已标定骨骼，22 张卡共 112 条启用且有变化，含位置 47、旋转 58、缩放 7。KKPE 使用 parameter 路径。SetBoneRotation 遇到 FK 总开且关联 BoneInfo.active 为真会提前返回，其余路径可进入手动骨骼修正。 |
| 其他 | 126 条人物 Guide 路径为空，33 条是 Look At Target。精确命中既有辅助骨骼表的有 6 条胸部和 1 条裙摆。头发、裙摆、胸部均单列，未计入人体 54 条 FK。头发路径随人物资源变化，本次匹配范围限于已有基准。 |

本机 FKCtrl.parts 顺序为 Hair、Neck、Breast、Body、RightHand、LeftHand、Skirt，对应 128、256、512、1、32、64、1024。FK 按掩码相交检查。IK 的 activeIK[i] 对应 1 左移 i 位。S34 对象 0 的 FK 仅开 Neck 组，IK 开五组，还存在 10 条变化的 KKPE 已标定骨骼轨。右肩的 KKPE 修正与 IK 目标应同时记录。[开关证据](native-groups.json) · [KKPE 回调](kkpe-il.txt) · [既有 FK 实测](../../GameDate/motion_bridge_master/anatomy/fk_response_index.json)

## 3　关键帧时间和曲线

- Timeline 时间单位为秒。读取键用 XmlConvert.ToSingle，按 float 排序。实际样本有 705,173 个相邻间隔，中位数约 0.300 秒，最小约 0.954 微秒，95 分位约 3.195 秒。原数组有序，同轨未发现完全相同的 float32 时间。5 个微小负时间照原样保留。
- 编辑时 AddKeyframe 先调用 FindOccupant，通过本机 Mathf.Approximately 判断是否已有键。XML 读入直接调用 SortedList.Add。离线按本机公式复算，10 张卡的 29 条轨上有 34 对相邻时间可能被编辑入口视为重复，19 对除时间外的键属性文本不同。例为 S16 轨 77 的 169 和 169.00001525878906 秒。逐键重建前要记录冲突，不能直接合并。[Mathf IL](mathf-il.txt)
- 播放用 (Time.time − startTime) 对 duration 取余。Play 在已播放状态会暂停，Seek 到同一时刻会提前返回，Stop 会回零并调用前后两段插值。47 条 timeScale 轨中 41 条启用。离线时间点均为 Timeline 秒，未换算成墙钟耗时。
- 两键之间取左键的曲线，输入为当前时刻在两键间的比例。Guide 旋转使用 SlerpUnclamped，位置和缩放使用 LerpUnclamped。区间外保持最近键。无曲线节点时原生补线性。XML 中的一个键可以拥有多个 curveKeyframe，表中按拥有该曲线的键计数，含末键。

| 曲线形态 | 键数 |
|---|---:|
| 两个标准端点，出入斜率均 0 | 490,008 |
| 两个标准端点，出入斜率均 1 | 127,171 |
| 两个标准端点，其他有限斜率 | 39,318 |
| 多节点且切线有限 | 52,494 |
| 至少一处无穷切线 | 13,910 |

3,344 个键的曲线存在值在 0 至 1 外的节点。213,880 个 Guide 旋转键中，S52 轨 34 的 7 个非人物键模长约 0.90242，超出本次单位模长平方容差 0.0001。通过模长核对的 Guide 旋转轨中有 44,923 对相邻四元数点积为负。导出保留原值，转换预览时才按相邻方向对齐符号。无穷切线与非单位四元数的原生行为待单独对照。

## 4　S34 独立复算

同一人物、同一时间轴，时长 93 秒。下表比较保留曲线与直接使用线性时间比例两种计算。每个相邻键间采 99 个内点。位置误差按原控制值空间计算，旋转误差按最短角差计算。

| 轨道号 | 数据 | 键数 | 忽略曲线时的最大差 |
|---|---|---:|---:|
| 48 | KKPE 右肩旋转 | 211 | 8.638° |
| 52 | IK 右手位置 | 55 | 0.106802 |
| 53 | IK 右手旋转 | 54 | 26.342° |
| 54 | IK 右肘位置 | 103 | 0.047845 |
| 55 | IK 右肩位置 | 88 | 0.123420 |
| 57 | FK 颈旋转 | 64 | 16.175° |
| 58 | FK 头旋转 | 83 | 17.425° |

这些轨道使用两节点有限曲线。Python 以 Hermite 权重和四元数球面插值计算控制值，再把头颈动作拟合成原播放器支持的分段三次多项式 stream。Node 调用原 motionSource、makeRig、animation 和编码入口，以独立的两端斜率公式和 Three.js 四元数运算核对。240 Hz 时间网格加原键、分段边界和边界前取样，总计 22,670 个时间点。头颈局部方向最大差约 **0.000111°**，使用编码包中的 float32 系数重算后最大差约 0.000109°。编码包为 20,680 字节。

末键到 93 秒前保持末值，93 秒整按原播放器回到零。首尾颈姿相差 21.88°，头姿相差 12.94°，样本保留这个回环差异。以上度量针对两个局部控制旋转。完整人物姿态还受 IK、KKPE、体型、约束、动画与实际执行顺序影响。CharaStudio 的轨道注册、逐帧反馈、保存重载及完整 Unity 画面尚待验证。[对照程序](bridge.py) · [原采样器验证](check-bridge.mjs)

## 5　两个 Bug 和框架复用

1. **轨道扩展节点被计入关键帧。** 合成样本共 3 个直接 keyframe，原版统计为 9，分类从 dynamic 变为 animation。补丁只统计直接 keyframe，选轨仍保留扩展节点。真实 90 张卡里额外直接节点为 0。[复现](baseline.log) · [计数补丁](keyframe-count.patch)
2. **预览隐藏超时键时可能缺提示。** 414 条轨道超过 256 个键。44 张卡有 4,136 个键晚于 duration，其中 493 条轨道的某一段跨过结束时刻，末段插值可能依赖后面的键。剔除后端已省略部分预览的情况，仍有 27 张卡合计 2,397 个点被隐藏且原版没有提示。S20 轨 0 的 120 个键中只画出 43 个。验证版沿用原有提示、布局和样式。显示范围与原始导出分别保留。[原函数检查](preview.log) · [提示补丁](preview-notice.patch)

**接入顺序。** 使用原场景树和选轨导出保留完整 XML，在现有解析结果旁保留 owner、模型参数、原始值和曲线。预览器继续读取原有 stream 格式。对右臂，先以 S30 对象 0 复核四条 IK 输入，再用 S34 对象 0 检查 KKPE 覆盖。S86 对象 31 含 4 个带无穷切线的键，适合另做边界验证。复用现有时间轴、对象筛选和动作导入入口即可开展这些对照。

## 6　复核与来源

原 Git 工作树保持干净。验证版通过 Go overlay 构建，沿用上一轮 [骨骼字典补丁](../验证/scene-key-first.patch)。Go 选定回归通过 20 项，另有 2 项缺 V2 参考数据跳过。全卡调查另行通过。前端通过原函数和最小 DOM 核对 S20 与 8 个对照，已检查修正脚本嵌入 EXE。桌面窗口和游戏画面未进行人工交互验证。

本机复算可在本目录运行 `python -B survey.py`、`python -B clock.py`、`python -B bridge.py`、`node check-bridge.mjs` 和 `node preview-check.mjs`。需要原卡、相邻 Git 源码与原 KKAI 采集目录。复算会更新相应调查表和派生数据。原卡或排序发生变化时先复核编号与 XML 哈希。只读定位 S34 可在此目录运行以下命令。

```powershell
python -B -c "from survey import files,index; print(files[index[33]['PathHash']])"
```

[Go 调查入口](kkai_survey_test.go) · [统计代码](survey.py) · [构建映射](build.json) · [测试映射](survey.json) · [原项目许可](../notices/OnionProtocol.txt) · [Timeline 识别署名](../notices/KKSceneTimelineInfo-NOTICE.txt)

[原场景读取器](../../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_timeline.go) · [原时间轴](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/scene.js) · [动作格式](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-motion.js) · [采样器](../../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-renderer.js)

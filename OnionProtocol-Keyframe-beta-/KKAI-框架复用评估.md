# OnionProtocol 能为 KKAI 做什么

本机评估 · 2026-12-31 · 源码 `OnionProtocol-Keyframe-beta-(src)` · 分支 `main` · 提交 `44621fb4b47f70847d973460b43a5bb2c4a0eaeb`

**建议先复用场景卡读取、Timeline XML 导出和离线骨架预览。** KKAI 可以在工作室之外筛选动作、核对轨道绑定和检查腕部轨迹。CharaStudio 仍负责验证实际播放时钟、FK/IK 覆盖顺序、最终骨骼和场景保存重载。

## 可以直接查看的成果

| 文件 | 作用 |
|---|---|
| `OnionProtocol.V3.exe`（本地） | 从原提交编译的 Windows x64 桌面版。可查看场景树及导出 Timeline XML。原提交的角色骨骼字典存在下述错位。 |
| 验证版程序（本地 `验证/OnionProtocol.SceneCheck.exe`） | 仅调整场景卡中角色 FK 和 IK 的读取顺序。查看控制量时用此版的「场景卡工具 → 分析 → 导出 JSON」。一次运行一个版本，避免单实例机制切回已打开的窗口。 |
| [最小修正补丁](验证/scene-key-first.patch) | 通过编译时文件映射验证，原 Git 工作区保持干净。此修正会改变场景 JSON 的字段值，旧版对齐参考样本待核。 |
| [KKAI 右臂样本](验证/KKAI-right-arm.onion.json) | 使用 KKAI 既有数据生成的 1 秒动作 JSON。配有匹配播放器的完整预览版可从角色预览的动作导入入口读取。只有肩、肘、腕旋转，无人物卡或模型资源。 |
| [离线复算](验证/check-right-arm.mjs) | 在本目录执行 `node .\验证\check-right-arm.mjs`。需要相邻源码和原 KKAI 数据。复核基准哈希、骨架、插值、JSON 读取与 Unity 数据包编码。 |

两份程序均为 Go 桌面版，Go 1.24.6、CGO 关闭、production 构建。独立播放器需要 Unity 2022.3.22f1 Windows Mono。机器上找到的编辑器是 5.6.2。下载目录中 pre.3 的预览脚本与当前提交有差异，本次没有混装。测试调用了解析器及预览计算代码，尚未检查桌面窗口交互、完整人物渲染或 Unity 播放。

## 1　离线读取场景及 Timeline

Go 后端定位 PNG 的 IEND，读取 Studio 对象树、角色控制量、环境和 KKEx 插件块。场景 JSON 提供对象字段和 Timeline 摘要。动作研究同时需要原始 XML，才能拿到完整键值、曲线、轨道所有者和路径。

按文件大小升序，在本机 `UserData/studio/scene` 顶层只读抽查最小的五张 PNG。五张场景版本均为 1.0.4.2。表内对象数包含子对象。统计程序只记录数字和技术字段。

| 样本 | 对象 | 角色 | Timeline 轨道 | XML 关键帧 | 修正后每人骨骼记录 |
|---|---:|---:|---:|---:|---|
| S01 | 77 | 2 | 51 | 1,969 | 134、121 |
| S02 | 5 | 2 | 0 | 0 | 114、117 |
| S03 | 2 | 2 | 2 | 24 | 114、117 |
| S04 | 124 | 3 | 53 | 1,592 | 134、134、130 |
| S05 | 3 | 1 | 2 | 3 | 114 |
| 合计 | 211 | 10 | 108 | 3,588 | 1,229 |

- 4 张卡有 Timeline。100 条带对象引用的轨道均能解析到对象索引，全部轨道有 7,176 个曲线节点。18 条 `guideObjectRot` 共有 665 个四元数键，均读到 valueX/Y/Z/W，模长平方与 1 的差小于 0.0001。对象对应的语义仍需核验。
- 为查找右臂实例，另对前 15 张较小卡做轨道标记筛查，选中 S14 单独验证。它有 161 条轨道、3,205 个键。按对象和路径筛出的两条 `cf_j_hand_R` 旋转轨共 2 个键、4 个曲线节点，已在内存中实际选出。两个角色均开着 FK 和 IK，每轨只有一个键，无法据此推断腕部运动。
- 解析器用排序后的对象字典键解释 `objectIndex`。保留整个对象表后再筛选轨道，跨场景需要重新绑定。轨道预览最多显示每轨 256 个时间点。完整动作应读取 XML，按 owner、id、目标对象、路径、启用状态和曲线核验。分类为 animation 只能用于初筛。
- 当前源码将场景文件限制为 1 GiB，Timeline XML 限制为 64 MiB。本机该目录的 90 张顶层 PNG 中有 2 张超过场景上限。抽查结果仅覆盖所列版本和样本。

源码入口　[场景分析](../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_analysis.go) · [Timeline 解析与选择](../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_timeline.go) · [JSON 和 XML 导出](../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_ui.go)

### 已复现的读取错误

原版 [scene_objects.go 第 178 行附近](../OnionProtocol-Keyframe-beta-%28src%29/internal/desktop/scene_objects.go) 先调用 `r.bone()` 再读取字典键。实测 10 名角色在导出结构中每人只剩 1 条 bones 和 1 条 ik_targets。记录总字节数仍匹配，后续字段能够照常读取，场景分析成功提示无法发现此错误。

本机工作室的 `Studio.OICharInfo.Save` 先写整数键，再写对象记录。FK 对应 IL_0058 / IL_0066，IK 对应 IL_00c4 / IL_00d2。Load 的读键位置分别为 IL_003f 和 IL_0096。对象记录包括 dicKey 和 ChangeAmount 的位置、旋转、缩放。倒序时末尾的 scale.z 会被用作字典键，多个相同值互相覆盖。按实机顺序重读后，每人有 114–134 条骨骼记录及 13 条 IK，十人均找到右肩、肘、腕的键 15、16、17。还需按 enable_fk、active_fk、enable_ik、active_ik 判断哪些控制量生效。

本机 CharaStudio 的 Assembly-CSharp.dll SHA-256 为 `902b9a237337b17a64514bdb0d857b460ece4fb6a57c658375dd32c5fa504c45`。本次仅在 KK 样本上验证了字段顺序，KKS 及旧场景版本待对照。

## 2　3D 骨架和动作能否复用

[Python 角色读取器](../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/character_core/rig.py) 从本地资源读取骨架、体型和骨骼修正。[Three.js 模块](../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-renderer.js) 建骨架、应用静态姿势、采样动画。独立 Unity 工程的 [CharacterRuntime.cs](../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/CharacterRuntime.cs) 消费每骨骼 10 个浮点数的位置、四元数、缩放。[CharacterMotion.cs](../OnionProtocol-Keyframe-beta-%28src%29/tools/unity_preview/UnityPreview/Assets/Runtime/CharacterMotion.cs) 另支持曲线通道。场景卡读取与人物预览是两条独立路径，现成代码还缺少从任意 Studio 场景到完整多角色回放的转换。

**骨骼匹配。** 本机 `p_cf_body_bone` 基础骨架读取到 580 个节点、579 条路径绑定。把 KKAI 的 54 条已验证 FK 路径截到角色骨架根之下，去掉会话内同级索引并检查唯一性，54 条均匹配。单看 `bone_00.asset` 的 Studio 数字 ID 只匹配 52 条，缺少左右足骨 357 和 372。应保留完整路径及冲突检查。实际预览器的 supportsMotion 只需任意一条匹配就能通过，KKAI 应逐条核对所需关节。

| 路径末端 | 本机 Studio 骨骼编号 | 本机预览骨架路径 CRC32 |
|---|---:|---:|
| cf_j_arm00_R | 15 | 2367934743 |
| cf_j_forearm01_R | 16 | 1140841689 |
| cf_j_hand_R | 17 | 2474537456 |

**动作对照。** 使用既有 motion_baseline 的 15 节祖先链，调用 makeRig 和 applyStudioPose。按绝对 Z → X → Y 角度应用 13 个时刻，Three.js 预览空间对 Unity 的 X 做镜像，换回 KKAI 坐标为 (−x, z, y)。以单独的四元数 SLERP 对照 KKAI 的 101 个时刻，最大腕部差约 9.17 × 10⁻¹⁶ U。

再把每秒 100 个间隔的密集四元数写成 [Onion 动作格式](../OnionProtocol-Keyframe-beta-%28src%29/frontend/model-motion.js)，通过 motionSource、animation 及 encodeUnityClip 重新读取和采样。3 条轨道、12 个数值通道，首尾相同，编码包 4,964 字节。相对 KKAI 同一骨架的离线轨迹，腕部最大差约 **1.05 × 10⁻⁸ U**。该值衡量两套计算的一致性。KKAI 原轨迹自身相对腕部目标最大误差仍约 0.001368 U。工作室实机播放误差仍未知。密集采样之间的插值、角色体型差异、IK、衣物物理及真实播放时序尚未包括在对照中。

## 3　对 KKAI 的用途

1. **离线动作调查**　用修正后的对象 JSON 配对完整 Timeline XML，先按人物、控制组、运动键数量、路径和曲线筛选样本。分开保存原始控制输入与预测姿态。未解析插件或缺少绑定时保留未知。
2. **求解后预览**　沿用现有 Python 求解器，将结果转换为已验证的动作 JSON。先核对骨骼路径和缩放，再检查腕部轨迹、异常旋转与回环。头发、裙摆、胸部不在本次动作样本内。
3. **实机验收**　保留轻量 CharaStudio 桥接。新会话从右肩双键开始，记录原生时间、实际关节、控制值和恢复结果。当前预览项目不能解释此前两次进程退出。

测试记录　原版 18 项选定 Go 测试通过，2 项因缺少 V2 参考样本跳过。修正版 10 项选定原有 Go 测试通过，相同 2 项跳过。Node 模型测试 310 项、Python 离线测试 59 项及动作读取测试 3 项通过。未运行全项目发行流程。

许可与来源　仓库 [LICENSE](notices/OnionProtocol.txt) 自标 MITNC-1.1（Source-Available），含第 2 节的使用和再分发条件。Timeline 识别另附 [AX-MMD 署名说明](notices/KKSceneTimelineInfo-NOTICE.txt)。本次通过本地文件接口做互操作验证。


## 构建与对照记录

`.build-44621fb` 位于本次指定目标目录，保留约 366 MiB 的便携 Go 工具链、隔离的 Python 依赖、临时对照源码及测试日志。Go 编译缓存和模块缓存已清理。可查阅 [场景对照日志](.build-44621fb/comparison.log)、[轨道字段检查](.build-44621fb/schema.log) 和 [S14 选轨记录](.build-44621fb/arm.log)。其中 S01 至 S05 的比较日志为修正后读数，原版观测详见正文。


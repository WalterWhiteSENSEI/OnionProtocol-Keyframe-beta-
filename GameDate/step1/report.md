# KKAI CharaStudio 实机采集报告

## 交付与验收

用户在本机打开 CharaStudio 并加载角色。采集器使用匿名编号 character_001，在 Unity 第 45578 帧记录了选中角色当前的 T 形姿态。采样在主线程 WaitForEndOfFrame 执行，位于正常的 Update、LateUpdate 及渲染之后。采集期间没有编辑角色姿态、保存场景或导出角色卡。自定义插件之间的回调顺序未单独测量。

| 文件 | 实机结果 |
| --- | --- |
| [manifest.json](manifest.json) | kkai.game.raw.v1，采集器 1.1.0，包含运行时版本、坐标字段来源及帧索引 |
| [skeleton.json](skeleton.json) | 994 个层级节点，其中 320 个出现在 SkinnedMeshRenderer.bones 中，19 项暂定语义映射 |
| [snapshots/initial.json](snapshots/initial.json) | 骨骼、碰撞体和控制器同帧数据，含 128 条 FK 和 13 条 IK 记录 |
| [colliders.json](colliders.json) | 60 个碰撞组件，含各自宿主、骨骼关联、原始参数、已枚举登记和 Unity 物理层忽略矩阵 |
| [capture-validation.json](evidence/capture-validation.json) | 骨骼与碰撞体 ID 覆盖率均为 100%，父节点、引用、向量、矩阵、同帧原始参数和四元数检查通过 |

实测 Unity 版本为 5.6.2f1，CharaStudio 进程的 Application.version 为 1.0。历史日志记录 BepInEx 5.4.23.5。运行时确认 Modding API 1.48.1、Runtime Unity Editor 6.3.2、KKPE 2.21.5、Colliders 1.3.1 和 Cloth colliders support 1.1。安装目录的 version 文件显示 HF Patch v4.2，Koikatu 主游戏的内容版本没有独立证据，game_version 为 null。[本机程序集指纹与历史日志](evidence/local-api.txt)

## 骨骼与控制器

- 采集以 SkinnedMeshRenderer.bones 和 rootBone 为起点，补充头身骨架、Studio 控制器骨骼及实际 Transform 祖先。逐节点保存来源。完整层级路径带本次运行场景标识与同级索引，可区分同名节点。角色入口及角色范围以外的节点名称已用占位符替代，父子层级与原索引保留。位置、旋转和缩放从 Transform 读取。
- Unity 人形 Avatar 接口本帧未提供可用映射。19 项映射据实机层级中的唯一骨骼名、控制器目标及蒙皮引用推定，状态均为 tentative。bone_id 指向运动学关节，deform_bone_id 单独给出已出现在蒙皮引用中的候选变形节点。例如左肘运动学关节为 cf_j_forearm01_L，同时被 Studio FK 和 IK 引用，变形候选为 cf_s_forearm01_L。骨盆变形对应目前缺少明确证据。映射没有经过解剖轴或动作对照验证。
- FK 来源为 OCIChar.listBones、GuideObject 和 FKCtrl.TargetInfo。本机 FKCtrl.LateUpdate 调用 TargetInfo.Update，由后者将 Quaternion.Euler(ChangeAmount.rot) 写入目标 Transform.localRotation。IK 来源为 OCIChar.listIKTarget，实际骨骼为 boneObject，控制目标为 targetObject。本帧 Studio 的 FK、IK 模式均关闭，128 条 FK 逐项均为未启用。IK 控制组件本身启用，Final IK 组件关闭，13 条 IK 的逐项生效状态为 null。已保留各级开关及存在的控制参数。
- 994 个节点的静止局部变换均为 null。Mesh.bindposes 字段在本地程序集存在，网格绑定逆矩阵与角色真实局部零位的关系尚未验证。解剖轴、控制旋转顺序、限位与零位也保留 null。[程序集证据](evidence/local-api.txt)

## 碰撞体类型、登记与缩放

| 完整类型 | 球体 | 胶囊体 | 本帧状态 |
| --- | ---: | ---: | --- |
| DynamicBoneCollider, Assembly-CSharp | 6 | 35 | 41 个组件启用，宿主均在层级中激活 |
| UnityEngine.SphereCollider, UnityEngine | 6 | 0 | 组件禁用，宿主均在层级中激活 |
| UnityEngine.CapsuleCollider, UnityEngine | 0 | 13 | 组件禁用，宿主均在层级中激活 |

- 38 个 DynamicBoneCollider 在角色范围内有登记，共 28 个 DynamicBone 消费组件、916 条列表登记。其余 3 个在此范围内未发现登记。它们均为 Outside。Unity Collider 未发现 Cloth 登记，其具体用途保留 null。Unity 物理层级过滤保存为 32×32 忽略矩阵，true 表示该层组合被忽略。单对物理忽略项、场景范围之外的消费者、实际粒子碰撞对与物理接触仍未枚举。
- 59 个组件找到可证实的蒙皮骨骼或控制关节祖先作为层级关联。59 个组件的宿主 Transform 与关联骨骼分开记录。剩余组件的宿主为 KK_Colliders_cf_j_root，原始参数是 Radius=100、Height=0。本采集范围内未找到符合条件的骨骼祖先或登记消费者，用途细分未知。
- 原项目截图中大腿胶囊的 Radius=0.100、Height=0.400。本帧左右两侧的 cf_hit_thigh02 都有同参数的已启用 DynamicBoneCollider，Center=[0, −0.06, 0]、Direction=Y、Bound=Outside。相同宿主还各有一个禁用的 UnityEngine.CapsuleCollider，Radius=0.096、Height=0.500。KKPE 的 HSPE.AMModules.CollidersEditor.DrawFields 读取并显示 DynamicBoneCollider 原始字段，RefreshColliderList 枚举该类型。J694 与本帧组件的对应关系未知。[原截图](../interfaces/koikatu_collider_observation.png)
- 本机 DynamicBoneCollider.Collide 计算局部中心线半长 s=(m_Height−m_Radius)/2。s≤0 走球分支。s>0 时从局部中心沿 m_Direction 取 ±s，经 TransformPoint 变为世界端点。单位缩放下该胶囊的中心线长为 H−R，几何含端帽总长为 H+R。传入碰撞例程的世界半径为 m_Radius×abs(transform.lossyScale.z)。枚举 Direction 为 X=0、Y=1、Z=2，Bound 为 Outside=0、Inside=1。
- 左大腿实例的 lossyScale 约为 (0.763063, 0.893742, 0.696868)。用本帧矩阵和程序集公式推算，胶囊世界中心线长约 0.268123，世界半径约 0.069687，均为 Unity 单位。计算使用宿主的实际矩阵，包含父层级变换。非均匀缩放下中心线按方向变换，半径由 lossyScale.z 单独决定。镜像、受控父层缩放变化及原生 Unity 胶囊求解细节未做实机对照。[程序集证据](evidence/local-api.txt)

## 坐标与未验证项

四元数以 x、y、z、w 保存。世界矩阵是 Transform.localToWorldMatrix 的原始 Matrix4x4[row,column] 值。Unity MultiplyPoint3x4 按列向量约定计算。采集时逐节点核对世界矩阵对原点与单位基点的作用和 TransformPoint 一致。离线校验核对本地和世界平移、父矩阵与局部矩阵的组合。608 个节点的 lossyScale 分量绝对值呈非均匀缩放，世界矩阵的线性部分没有观察到负行列式。

本帧角色的解剖左侧落在更负的世界 X，头部位于足部的更正 Y。这是当前角色姿态的测量，场景轴语义、手性、米制比例，以及已知位移、旋转、FK 与 IK 操作的对照仍未标定。相关字段保留 null。

## 复现

用游戏目录之外的 .NET SDK 构建采集协程。在 CharaStudio 选中一个已加载角色，打开现有 Runtime Unity Editor 的 C# REPL，调用采集器并执行校验。此次通过插件管理器将 Runtime Unity Editor 的快捷键临时从 F12 调至 F7，采集结束后恢复了快捷键和窗口设置，恢复后配置文件 SHA-256 与操作前一致。没有安装临时插件。详细命令和停用办法见采集器说明。[采集器说明](collector/README.md)


# Koikatu 碰撞体数据读取接口（设计草案）

## OBS-KK-001：2026-11-29 用户实机观察

依据用户提供的 CharaStudio 截图和说明：KK 人物及用户所称 J694 的碰撞代理由球体与胶囊体构成。截图直接显示大腿胶囊体及 Advanced mode / Colliders 面板，字段 Center、Direction、Bound、Radius、Height（截图中 Radius=0.100、Height=0.400，原始单位未验证）。球体与 J694 属用户实机报告，本截图未独立展示。保留原图 `koikatu_collider_observation.png`。

## 待读取的数据（接口设计，不是已发现的游戏 API）

| 字段 | 含义 |
|---|---|
| character_id, collider_id, bone_id | 人物、碰撞体与关联骨骼稳定标识 |
| component_type, shape_type | 原始组件类型与确认后的 sphere/capsule 类型 |
| center_local_raw, direction_raw | 原始局部中心与轴向枚举/向量 |
| radius_raw, height_raw, bound_raw | 原始尺寸、边界模式 |
| enabled, active | 组件及所属对象状态 |
| collider_world_matrix, bone_world_matrix | 同帧的世界变换（含缩放信息） |
| source, snapshot_id | 来源与采样帧标识 |
| units, axis_convention | 已验证的单位与坐标系，否则 unknown |
| collision_role, collision_filters | 碰撞用途及过滤关系，未知则 null |

先做只读枚举与导出：`list_colliders(character_id)` 和 `get_collider_snapshot(character_id)` 为拟议的内部接口名，非游戏现有函数。静态参数与同帧动态变换分开存储。

## 标定与转换

1. 核实组件真实类型，区分 Dynamic Bone、Unity Collider 或其他插件组件；不将 Bound 直接解释为普通人体自碰撞。
2. 实测 Center、Direction、Radius、Height 的坐标空间与单位、Height 是否含两个半球、是否允许退化为球，以及父层缩放、非均匀缩放和镜像影响。未知时不强制转换为胶囊体。
3. 若验证 Height 为含端帽总高度 H 且无非均匀缩放，中心线半长为 max(H/2-r,0)；若 Height 为中心线长度，半长为 H/2。结合已标定的局部轴、中心、变换及单位生成 KKAI 胶囊端点、半径。球体生成世界中心与半径。非均匀缩放需单独处理或声明近似，不能盲目用单一半径。
4. 读取真实碰撞体后替换 EXP-007 的人工代理参数，并实测与实际游戏渲染/碰撞行为的对应关系。游戏中存在代理并不证明支持全身自碰撞；按具体用途筛选，并在 KKAI 中独立构建需要的自碰撞检测对。

状态：观察已记录；游戏组件读取、坐标/尺寸标定和接口实现均待开发。

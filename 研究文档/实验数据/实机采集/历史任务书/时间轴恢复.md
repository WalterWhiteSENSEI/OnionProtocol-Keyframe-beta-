# KKAI 下一阶段集中任务：轻量 MCP 桥接与 Timeline 原生 K 帧闭环

先阅读 docs/KKAI_RESEARCH_DEVELOPMENT_RULES.md、docs/dev_motion_v021.md、GameDate/motion_bridge_master/report.md、api/README.md（位于原采集目录）。已有 72 文件完整性及 12 个独立委托工况已通过，不重采 371 帧、200 静态姿态或 54 条 FK 路径。保留原包及两个退出现场。所有新增结果存放 D:\Code\KKAI\GameDate\mcp_timeline_recovery，最终打包 mcp_timeline_recovery.zip。允许分阶段执行且单次任务尽量完成全部可行项；涉及游戏操作、安装或保存先集中取得授权。不要修改原 Timeline DLL、原有场景和人物卡；只在一次性测试场景或副本中操作。

## P0-A：退出诊断与边界
- 记录当前实际 CharaStudio、Unity、Timeline 版本、插件哈希及进程身份；复用上轮程序集证据。获取退出码、事件查看器 Application Error/WER、Unity player log、崩溃转储（若已有且用户允许），对照候选读取前后时间。未知原因如实标 null；不要断言某插件导致退出。不要反复运行已导致退出的旧长协程。现有临时副本未保存且最后 finally 无回执，重新启动后实际确认原始场景状态。
- 不一次性做全量扫描+求解+等待+播放；各 RPC 单独返回，外部 orchestrator 管理步骤，Unity 主线程只执行短小游戏操作，避免阻塞，逐步骤先落盘 request_started/finished/frame/timestamp/error。原生回调的具体线程及阶段用实测证据确认。

## P0-B：外部 MCP 与轻量游戏桥接
- KKAI、LLM、NumPy/SciPy、MCP Server 留在游戏外；游戏进程仅最小 C# BepInEx 桥接。尽量复用已有经过验证的读取器与现有桥接，不在游戏内嵌入 Python 或 MCP SDK、不替换 Timeline。外部 MCP Server 暂用 stdio（若既有客户端有已验证替代方案可说明），对游戏使用仅本机的通信通道，默认非远程开放；游戏端所有 Unity 对象操作由主线程队列在适当阶段执行。具体传输与协议版本记录，不擅自改正式产品架构。
- 先完成读接口 health / list_characters / get_pose / get_controllers / get_colliders / timeline.list_tracks / timeline.get_keyframes，返回 session、角色稳定路径、对象键、Timeline 版本、owner/id/parameter 绑定、控制组门控与时钟。记录 MCP tools/list 与 tools/call 的实际输入输出、断开和超时行为。接口草案可沿用前约定；必须记录实际方法与参数。
- 写接口先做 preflight：只在新会话确认目标人物与骨骼路径，核对前值、模式、FK 响应路径、现有轨道与键冲突、秒/float 时间和曲线。带 request_id、session、状态版本；拒绝过期、重复不一致、目标冲突、未经授权写入。批量写入失败明确返回已完成项，验证撤销或回滚，不承诺未经实测的原子性。无权限不修改。避免提供任意代码执行、任意文件读写工具。

## P0-C：原生 Timeline 最小闭环（按顺序，前一步成功才进入下一步）
1. 读-only 健康检查反复稳定，记录进程与游戏帧。
2. 停止/暂停状态下，单角色单右肩全三轴轨道（owner Timeline/id guideObjectRot，以实际绑定为准），先 2 个小幅 K 帧（0,0.5s），明确设置线性 outgoing curve；读回键时间、值、曲线，检查原场景轨道不被覆盖。若需反射使用实际程序集的已验证方法，记录签名；不要仅构造 detached 对象充当注册轨。
3. 原生 seek 到 0,0.125,0.25,0.375,0.5s，分别回读目标参数、局部四元数、最终关节矩阵；同一时刻重 seek、边界时间与恢复单独测试。依据真实播放/更新阶段等待有效反馈，不在写后立刻把旧帧当新帧。
4. 原生播放、暂停、循环、停止，记录每帧 Unity frameCount、realtime、Time.time、Timeline time、timeScale、最终骨骼及控制值。用独立离线 SLERP 对比，角度误差使用四元数而非原始 Euler 差值；固定首段目标建议沿用现有容差 0.002 U（仅对旧腕目标，其他工况另声明）。
5. 两轨和三轨（右肩肘腕）同帧写入验证，多轨顺序、FK 与 IK 组切换、曲线与相同时间键冲突、超调及最小时间分辨率逐项测试，失败继续独立可执行任务。优先完整 Guide rotation，不使用 ShalltyUtils XYZ 子轨代替。
6. 若稳定，通过外部程序重新从当前 session 新鲜基准生成新候选，再将 native_candidate 转成经过验证的轨道写入操作；旧会话生成的 native_candidate.json 仅用于离线检查，不得直接执行。外部生成与游戏写入必须分离，写前核对状态。记录完整目标/预测/实测误差、时钟、恢复、碰撞代理变化；无反馈时误差 null。
7. 在另行授权的临时测试场景内保存、重新加载、核验轨道身份重绑定、K 帧及插值曲线，然后原生重播。只调用原生保存与加载能力，不臆造 XML 格式。记录文件哈希、对照样本及清理回执。

## P1/P2（P0 稳定后）
- 已验证 54 FK 路径继续保留稳定路径与组门控，补齐每项输入的后代矩阵实际响应、更多人物体型、手掌背/脚底/解剖屈伸轴、动态碰撞体（DynamicBone 与 Unity Collider 区分）、J694 实例、尺度；不要再写裙摆/头发/胸部除非另有研究授权。
- 多轨闭环稳定才采动态动作集，目标 20–40 个独立动作（抬臂、挥手、双手接近、脚部锁定、转身、循环等），每个动作标明时间、控制模式、目标、实际状态、实测失败、采样频率、身份、授权。数量不是成功条件，禁止用离线预测冒充实机数据。
- 可并行做静态证据整理和工具单元测试，不能并行写同一游戏实例。

## 交付
```
manifest.json              # schema, status, sessions, sizes, SHA256
report.md                  # 验收与明确阻塞
api/                       # 实际签名、协议、版本、轨道绑定与证据
bridge/                    # 轻量 C# 源码、构建、外部 MCP Server 源码与使用说明
execution/                 # requests.jsonl, responses.jsonl, registered_tracks.json, keyframes.json, feedback.jsonl, validation.json
capture/                   # 新会话基准/控制器/碰撞体及可复现字段
crash_evidence/            # 退出时间线、可取得的相关日志及脱敏说明
cleanup/                   # 恢复、失败、场景持久化范围
```
每项明确 observed / offline_only / blocked / failed，区分委托、注册轨道、实际播放。没有获得证据时保持 null。每个已执行写入应有真实回读；每个阻塞记录原因。不要修改本项目 UI 或擅自新增产品功能，不把整个 KKAI 安装进游戏。

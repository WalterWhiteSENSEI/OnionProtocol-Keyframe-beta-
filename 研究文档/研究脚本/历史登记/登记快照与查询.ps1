# Run from D:\Code\KKAI; append only once, preserve previous README.
$path = 'agentreadme.md'
$marker = '## DEV-002/003 - 统一快照与空间查询'
if (-not (Test-Path $path) -or -not (Select-String -Path $path -SimpleMatch $marker -Quiet -Encoding UTF8)) {
@'

## DEV-002/003 - 统一快照与空间查询

- src/python/kkai/snapshot.py：规范化骨骼及碰撞体快照。
- src/python/kkai/query.py：确定性空间查询及姿态差异。
- src/python/kkai/benchmark.py：EXP-009 合成对照数据与评分。
- scripts/demo_snapshot.py：合成骨架三维诊断图与数据导出。
- scripts/prepare_exp009.py：准备三组提示及独立答案键、评分。
- scripts/register_dev002_003.ps1：本阶段 README 登记（避免重复追加）。
- tests/test_dev002_003.py：新增集成测试。
- docs/dev002_003_data.md：内部协议与实验限制。
- GameDate/README.md：Codex / 本地 Agent 的游戏原始数据采集任务。
- 状态：参考环境 16 项测试通过；本机待复核，实机采集及 LLM 实验待开展。
- 开发约定：UI、产品功能、交互设计须与负责人讨论；原实验不改动。

'@ | Add-Content -Encoding UTF8 $path
}

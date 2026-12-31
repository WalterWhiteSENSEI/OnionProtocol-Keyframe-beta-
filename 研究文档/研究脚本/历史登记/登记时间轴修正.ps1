$marker = '## Motion V0.2.1 - Timeline 插值与约束修正'
if (-not (Test-Path 'agentreadme.md') -or -not (Select-String -Path 'agentreadme.md' -SimpleMatch $marker -Quiet -Encoding UTF8)) {
@'

## Motion V0.2.1 - Timeline 插值与约束修正

- src/python/kkai/motion_solver.py：硬约束边界修复。
- src/python/kkai/timeline_native.py：完整 Guide 旋转轨离线 SLERP 模型。
- scripts/audit_timeline_native.py：新采集验收与离线轨迹对照。
- tests/test_motion_v021.py：6项新增测试；参考环境累计66项通过。
- docs/dev_motion_v021.md：待论文软件实现部分的开发记录。
- research/knowledge/09_temporal_motion.md：动态理论草稿，2.8.10–2.8.22。
- GameDate/README_MCP_TIMELINE_RECOVERY.md：独立外部MCP与轻量游戏端桥接闭环任务。
- scripts/register_motion_v021.ps1：本更新登记脚本。
- 输出：data/processed/timeline_native/。
- 状态：离线通过，Timeline实际播放未验证；旧候选禁止直接执行。

'@ | Add-Content -Encoding UTF8 agentreadme.md
}

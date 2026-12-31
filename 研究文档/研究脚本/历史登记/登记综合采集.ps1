$marker = '## DEV-006B - 综合采集接入与实机题库'
if (-not (Test-Path 'agentreadme.md') -or -not (Select-String -Path 'agentreadme.md' -SimpleMatch $marker -Quiet -Encoding UTF8)) {
@'

## DEV-006B - 综合采集接入与实机题库

- game_master.py：综合采集校验、实机FK回放、离线逆解。
- master_benchmark.py：实机姿态分组、三组对照题库。
- scripts/inspect_game_master.py：诊断、PNG/HTML及题库生成。
- scripts/run_exp009_real.py：可配置模型实验及自动评分（默认不调用）。
- tests/test_dev006_master.py：综合采集回归测试。
- docs/dev006_master.md：设计及实验限制。
- GameDate/README_MASTER_FOLLOWUP.md：后续集中实机闭环与独立角色验证。
- 输出：data/processed/game_master/、data/processed/exp009_real/。
- 保留原始实验及数据；UI、产品功能与交互共同设计。

'@ | Add-Content -Encoding UTF8 agentreadme.md
}

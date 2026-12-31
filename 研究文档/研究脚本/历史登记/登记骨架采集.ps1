$path = 'agentreadme.md'
$marker = '## DEV-005A - Koikatu 原始数据接入'
if (-not (Test-Path $path) -or -not (Select-String -Path $path -SimpleMatch $marker -Quiet -Encoding UTF8)) {
@'

## DEV-005A - Koikatu 原始数据接入

- src/python/kkai/game_raw.py：真实骨骼、控制器和碰撞体原始数据读取及几何计算。
- scripts/inspect_game_capture.py：只读诊断与三维可视化。
- tests/test_dev005_raw.py：实机数据回归测试。
- docs/dev005_raw_capture.md：技术说明与限制。
- GameDate/README_CALIBRATION.md：第二阶段实机标定任务。
- data/processed/game_initial/：运行后生成原始单位查询结果与三维诊断图。
- 参考环境22项测试通过；未标定坐标与控制器，不执行游戏写入。

'@ | Add-Content -Encoding UTF8 $path
}

$path = 'agentreadme.md'
$marker = '## DEV-005B - Koikatu 实机标定'
if (-not (Test-Path $path) -or -not (Select-String -Path $path -SimpleMatch $marker -Quiet -Encoding UTF8)) {
@'

## DEV-005B - Koikatu 实机标定

- src/python/kkai/game_calibration.py：坐标转换、受控仿射 FK 回放、IK 实测反馈。
- scripts/inspect_game_calibration.py：正式标定批次诊断与三维图。
- tests/test_dev005_calibration.py：8 项标定回归测试；原始数据测试兼容 GameDate/step1。
- docs/dev005_calibration.md：开发说明及适用范围。
- GameDate/README_CALIBRATION_NEXT.md：下一阶段实机采集要求。
- data/processed/game_calibration/：运行生成 JSON、PNG、交互式 HTML。
- 参考环境30项测试通过。保持 Unity unit；尚未实现游戏写入或全身解剖标定。

'@ | Add-Content -Encoding UTF8 $path
}

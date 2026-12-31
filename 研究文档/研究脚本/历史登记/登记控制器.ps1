$path = 'agentreadme.md'
$marker = '## DEV-005C - 实机控制器与离线逆解'
if (-not (Test-Path $path) -or -not (Select-String -Path $path -SimpleMatch $marker -Quiet -Encoding UTF8)) {
@'

## DEV-005C - 实机控制器与离线逆解

- src/python/kkai/game_control.py：ZXY绝对FK、仿射回放、人体参考系、IK输入转换、离线腕部逆解。
- tests/test_dev005c_control.py：9项新增测试。
- scripts/inspect_game_control.py：生成诊断JSON、PNG及HTML。
- docs/dev005c_control.md：开发说明、局限与依据。
- GameDate/README_CONTROL_BRIDGE.md：下一阶段执行桥接验证规范。
- data/processed/game_control/：运行生成结果与不可直接执行的离线候选。
- 参考环境累计39项测试通过；等待新候选实机执行验证。

'@ | Add-Content -Encoding UTF8 $path
}

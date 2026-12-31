Add-Type -Path 'E:\H\Koikatu\BepInEx\core\Mono.Cecil.dll'
$kkpeDll=(Get-ChildItem -LiteralPath 'E:\H\Koikatu\BepInEx\plugins' -Filter 'KKPE.dll' -Recurse | Select-Object -First 1).FullName
$poseAsm=[Mono.Cecil.AssemblyDefinition]::ReadAssembly($kkpeDll)
$bonesType=$poseAsm.MainModule.GetType('HSPE.AMModules.BonesEditor/TimelineCompatibility')
$boneEditor=$poseAsm.MainModule.GetType('HSPE.AMModules.BonesEditor')
$snippets = @(
    $poseAsm.Name.FullName
    (Get-FileHash -LiteralPath $kkpeDll -Algorithm SHA256).Hash
    $bonesType.Methods | Where-Object Name -eq 'ReadParameterFromXml' | ForEach-Object { $_.FullName
        $_.Body.Instructions | ForEach-Object ToString }
    $bonesType.NestedTypes | ForEach-Object { $_.Methods } | Where-Object { $_.HasBody -and $_.Name -match '0_(0|2|5|7|10|12)$' } | ForEach-Object {
        $_.FullName
        $_.Body.Instructions | Where-Object { $_.OpCode.Name -match '^call|^ldstr' } | ForEach-Object ToString }
    $boneEditor.Methods | Where-Object { $_.Name -match '^SetBone(Rotation|Position|Scale)$|^LateUpdate$|^IKExecutionOrderOnPostLateUpdate$|^ApplyBoneManualCorrection$' } | ForEach-Object {
        $_.FullName
        $_.Body.Instructions | Where-Object { $_.Operand -match '::(set_local|get_local|SetBone|Apply|_dirty|.*FK|.*_rot|.*changeAmount|GetBoneInfo|get_active)|^IL_006b|::rotation' } | ForEach-Object ToString }
)
$poseAsm.Dispose()
$snippets | Set-Content -LiteralPath (Join-Path $PSScriptRoot '姿态编辑器指令.txt') -Encoding utf8

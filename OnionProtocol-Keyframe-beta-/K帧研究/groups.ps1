Add-Type -Path 'E:\H\Koikatu\BepInEx\core\Mono.Cecil.dll'
$asm=[Mono.Cecil.AssemblyDefinition]::ReadAssembly('E:\H\Koikatu\CharaStudio_Data\Managed\Assembly-CSharp.dll')
$fkType=$asm.MainModule.GetType('Studio.FKCtrl')
$fld=($fkType.Methods | Where-Object Name -eq '.cctor').Body.Instructions[3].Operand
$blob=$fld.Resolve().InitialValue
if ($blob.Length -ne 28) { throw 'Unexpected FK parts size' }
$parts=@(0..6 | ForEach-Object { [BitConverter]::ToInt32($blob,4*$_) })
$evidence=[ordered]@{
    studio_sha256=(Get-FileHash -LiteralPath $asm.MainModule.FileName -Algorithm SHA256).Hash
    timeline_sha256=(Get-FileHash -LiteralPath 'E:\H\Koikatu\BepInEx\plugins\Timeline.dll' -Algorithm SHA256).Hash
    fk_parts=$parts
    groups=@($asm.MainModule.GetType('Studio.OIBoneInfo/BoneGroup').Fields | Where-Object HasConstant | Select-Object Name,Constant)
    ik_targets=@($asm.MainModule.GetType('Studio.OICharInfo/IKTargetEN').Fields | Where-Object HasConstant | Select-Object Name,Constant)
    ik_group_selection=@($asm.MainModule.GetType('Studio.OCIChar').Methods | Where-Object Name -eq 'ActiveIK' | ForEach-Object { $_.Body.Instructions | Where-Object Offset -le 0x0048 | ForEach-Object ToString })
    ik_work_name=@($asm.MainModule.GetType('Studio.AddObjectAssist').Methods | Where-Object { $_.Name -eq 'AddIKTarget' -and $_.Parameters.Count -eq 7 } | ForEach-Object { $_.Body.Instructions | Where-Object { $_.Offset -ge 0xba -and $_.Offset -le 0xdc } | ForEach-Object ToString })
}
$asm.Dispose()
$evidence | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'native-groups.json') -Encoding utf8

$unity=[Mono.Cecil.AssemblyDefinition]::ReadAssembly('E:\H\Koikatu\CharaStudio_Data\Managed\UnityEngine.dll')
$mathIL=@(
    (Get-FileHash -LiteralPath $unity.MainModule.FileName -Algorithm SHA256).Hash
    $unity.MainModule.GetType("UnityEngine.Mathf").Methods | Where-Object Name -eq Approximately | ForEach-Object {
        $_.FullName
        $_.Body.Instructions | ForEach-Object ToString }
)
$mathIL | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'mathf-il.txt') -Encoding utf8
$unity.Dispose()

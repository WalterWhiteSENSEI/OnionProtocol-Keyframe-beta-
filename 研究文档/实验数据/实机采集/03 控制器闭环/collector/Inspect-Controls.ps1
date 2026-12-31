param([string]$GameRoot='E:\H\Koikatu')
$ErrorActionPreference = 'Stop'
$null=[Reflection.Assembly]::LoadFrom((Join-Path $GameRoot 'BepInEx\core\Mono.Cecil.dll'))
$managed=Join-Path $GameRoot 'CharaStudio_Data\Managed'
function Read-Method($dll,$type,$names) {
    $module=[Mono.Cecil.ModuleDefinition]::ReadModule((Join-Path $managed $dll))
    $t=$module.GetType($type)
    foreach($method in $t.Methods | Where-Object Name -In $names) {
        ''
        $method.FullName
        "Implementation attributes: $($method.ImplAttributes)"
        if ($method.HasBody) { $method.Body.Instructions | ForEach-Object ToString }
    }
}
foreach($dll in 'Assembly-CSharp.dll','UnityEngine.dll') {
    $hash=Get-FileHash -LiteralPath (Join-Path $managed $dll) -Algorithm SHA256
    "$dll SHA256 $($hash.Hash)"
}
Read-Method 'Assembly-CSharp.dll' 'Studio.FKCtrl' 'LateUpdate'
Read-Method 'Assembly-CSharp.dll' 'Studio.FKCtrl/TargetInfo' 'Update'
Read-Method 'Assembly-CSharp.dll' 'Studio.GuideObject' @('CalcPosition','CalcRotation')
Read-Method 'Assembly-CSharp.dll' 'Studio.ChangeAmount' @('set_pos','set_rot')
Read-Method 'UnityEngine.dll' 'UnityEngine.Quaternion' @('Euler','Internal_FromEulerRad','INTERNAL_CALL_Internal_FromEulerRad')


param([string]$Game = 'E:\H\Koikatu', [string]$Output = (Split-Path $PSScriptRoot))
$ErrorActionPreference = 'Stop'
Add-Type -Path (Join-Path $Game 'BepInEx/core/Mono.Cecil.dll')
function Expand-Types($Types) {
    foreach ($type in $Types) {
        $type
        if ($type.HasNestedTypes) { Expand-Types $type.NestedTypes }
    }
}
$dll = Join-Path $Game 'BepInEx/plugins/KK_ShalltyUtils.dll'
$asm = [Mono.Cecil.AssemblyDefinition]::ReadAssembly($dll)
try {
    $types = @(Expand-Types $asm.MainModule.Types)
    $methods = @($types | ForEach-Object Methods | Where-Object HasBody)
    $registrations = @($methods | Where-Object {
        $_.Body.Instructions | Where-Object {
            $_.OpCode.Name -eq 'ldstr' -and $_.Operand -in @('guideObjectXRot','fkEnabled','ikEnabled','guideObjectXPos')
        }
    })
    $all = @($registrations)
    foreach ($method in $registrations) {
        $all += @($method.Body.Instructions | Where-Object OpCode -match 'ldftn' |
            ForEach-Object { $_.Operand.Resolve() } | Where-Object HasBody)
    }
    $il = foreach ($method in ($all | Sort-Object FullName -Unique)) {
        '# ' + $method.FullName
        $method.Body.Instructions | ForEach-Object { $_.ToString() }
        ''
    }
    $il | Set-Content -Encoding utf8 (Join-Path $Output 'evidence/shalltyutils-track-il.txt')
} finally { $asm.Dispose() }

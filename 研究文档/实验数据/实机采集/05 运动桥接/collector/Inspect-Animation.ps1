param([string]$Game = 'E:\H\Koikatu', [string]$Output = (Split-Path $PSScriptRoot))
$ErrorActionPreference = 'Stop'
Add-Type -Path (Join-Path $Game 'BepInEx/core/Mono.Cecil.dll')
function Expand-Types($types) {
    foreach ($type in $types) {
        $type
        if ($type.HasNestedTypes) { Expand-Types $type.NestedTypes }
    }
}
$plugins = Get-ChildItem (Join-Path $Game 'BepInEx/plugins') -Recurse -File -Filter '*.dll' |
    Where-Object Name -match 'timeline|animation|advik|pose|runtimeunity|kkpe|vmd|shalltyutils|nodesconstraints'
$plugins += Get-ChildItem (Join-Path $Game 'BepInEx') -File -Filter '*VMD*.dll'
$installed = foreach ($dll in ($plugins | Sort-Object FullName -Unique)) {
    $asm = [Mono.Cecil.AssemblyDefinition]::ReadAssembly($dll.FullName)
    try {
        $types = @(Expand-Types $asm.MainModule.Types)
        $metadata = foreach ($t in $types) {
            $plugin = @($t.CustomAttributes | Where-Object AttributeType -match '^BepInEx\.BepInPlugin$')
            if (!$plugin) { continue }
            [ordered]@{
                type = $t.FullName
                guid = $plugin[0].ConstructorArguments[0].Value
                name = $plugin[0].ConstructorArguments[1].Value
                version = $plugin[0].ConstructorArguments[2].Value
                declared_constraints = @($t.CustomAttributes | Where-Object AttributeType -match 'BepInDependency|BepInProcess' |
                    ForEach-Object { [ordered]@{attribute=$_.AttributeType.FullName; args=@($_.ConstructorArguments | ForEach-Object Value)} })
            }
        }
        [ordered]@{path=$dll.FullName.Substring($Game.TrimEnd('\','/').Length+1).Replace('\','/')
            bytes=$dll.Length; sha256=(Get-FileHash -LiteralPath $dll.FullName).Hash.ToLowerInvariant()
            assembly=$asm.Name.Name; assembly_version=$asm.Name.Version.ToString()
            references=@($asm.MainModule.AssemblyReferences | ForEach-Object FullName); bepinex=@($metadata)
            live_loaded=$null; live_reason='Requires current process Chainloader observation.' }
    } finally { $asm.Dispose() }
}
$install = [ordered]@{install_root=$Game; source='Installed assemblies read with Mono.Cecil, no game code invoked.'
    process=@(Get-Process CharaStudio -ErrorAction SilentlyContinue | Select-Object Id,StartTime)
    plugins=@($installed)}
$install | ConvertTo-Json -Depth 12 | Set-Content -Encoding utf8 (Join-Path $Output 'inventory/installed.json')
$dllPath = Join-Path $Game 'BepInEx/plugins/Timeline.dll'
$asm = [Mono.Cecil.AssemblyDefinition]::ReadAssembly($dllPath)
try {
    $types = @(Expand-Types $asm.MainModule.Types)
    $signatures = foreach ($t in $types) {
        if ($t.Name -match '^<' -and $t.Name -notmatch 'Update|Load|Save|Interp|Initialize|Playback') { continue }
        '[' + $t.Attributes + '] ' + $t.FullName
        foreach ($f in $t.Fields) { '  [' + $f.Attributes + '] ' + $f.FullName }
        foreach ($m in $t.Methods) { '  [' + $m.Attributes + '] ' + $m.FullName }
    }
    $signatures | Set-Content -Encoding utf8 (Join-Path $Output 'api/timeline-signatures.txt')
    $main = $types | Where-Object FullName -eq 'Timeline.Timeline'
    $il = foreach ($t in $types) {
        if ($t -ne $main -and $t.FullName -notmatch 'Interpolable|Keyframe|DictionaryTree' -and $t.Name -notmatch 'Update|Init|Load|Save' -and -not ($t.Methods.Name -match '<Interpolate>|<FindOccupant>')) { continue }
        foreach ($m in $t.Methods) {
            if (!$m.HasBody -or ($t -eq $main -and $m.Name -notmatch 'Update|Play|Pause|Stop|Seek|FindOccupant|Time|Duration|Interpol|Keyframe|XML|Save|Load|Init|Scene|fps')) { continue }
            '# ' + $m.FullName
            $m.Body.Instructions | ForEach-Object { $_.ToString() }
            ''
        }
    }
    $il | Set-Content -Encoding utf8 (Join-Path $Output 'evidence/timeline-il.txt')
} finally { $asm.Dispose() }

Add-Type -Path 'E:\H\Koikatu\BepInEx\core\Mono.Cecil.dll'
$mePath='E:\H\Koikatu\BepInEx\plugins\KK_Plugins\KK_MaterialEditor.dll'
$meAsm=[Mono.Cecil.AssemblyDefinition]::ReadAssembly($mePath)
$ErrorActionPreference = 'Stop'
try {
    $helper = $meAsm.MainModule.GetType('MaterialEditorAPI.TimelineCompatibilityHelper')
    $lines = @(
        $meAsm.Name.FullName
        (Get-FileHash -LiteralPath $mePath -Algorithm SHA256).Hash
        foreach ($class in 'SceneController','MaterialEditorCharaController') {
            $type = $meAsm.MainModule.GetType("KK_Plugins.MaterialEditor.$class")
            $type.Methods | Where-Object {
                $_.IsPublic -and $_.Name -match '^(GetMaterial|SetMaterial|SetRenderer|SetProjector)'
            } | ForEach-Object FullName
        }
        $helper.Methods | Where-Object Name -in 'IsCompatibleWithTarget','ReadMaterialInfoXml','CheckIntegrity' |
            ForEach-Object {
                $_.FullName
                $_.Body.Instructions | ForEach-Object ToString
            }
    )
    $lines | Set-Content -LiteralPath (Join-Path $PSScriptRoot '材质接口证据.txt') -Encoding utf8
} finally { $meAsm.Dispose() }

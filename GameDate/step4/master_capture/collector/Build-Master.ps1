param([string]$GameRoot = 'E:\H\Koikatu', [string]$AssemblyName = 'KkaiMasterCapture')
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$history = Split-Path $root
if ((Split-Path $history -Leaf) -eq 'master_capture') { $history = Split-Path $history }
$build = New-Item -ItemType Directory -Force (Join-Path $root '.staging')
$sdks = @(& dotnet --list-sdks)
if (($sdks | Select-Object -Last 1) -notmatch '^(\S+) \[(.+)\]$') { throw 'Roslyn SDK unavailable' }
$csc = Join-Path $Matches[2] "$($Matches[1])\Roslyn\bincore\csc.dll"
$managed = Join-Path $GameRoot 'CharaStudio_Data\Managed'
$refs = 'mscorlib.dll','System.dll','System.Core.dll','UnityEngine.dll','Assembly-CSharp.dll','Assembly-CSharp-firstpass.dll' |
    ForEach-Object { '/reference:' + (Join-Path $managed $_) }
$refs += '/reference:' + (Join-Path $GameRoot 'BepInEx\core\BepInEx.dll')
$phaseOne = Join-Path $history 'step1\collector\KkaiReadOnlyCapture.cs'
$phaseTwo = Join-Path $history 'step2\calibration\collector\KkaiCalibrationCapture.cs'
$phaseThree = Join-Path $history 'step3\calibration_next\collector'
$source = Get-Content -Raw -LiteralPath $phaseOne -Encoding utf8
foreach ($member in 'WriteJson','Record','Matrix') {
    $pattern = "(?m)^    private static ([^{};\r\n]* $member\()"
    if ([regex]::Matches($source, $pattern).Count -ne 1) { throw "Missing raw member: $member" }
    $source = [regex]::Replace($source, $pattern, '    internal static $1')
}
$source = $source.Replace('private sealed class Session','internal sealed class Session')
$source = $source.Replace('internal void Export(string outputPath)','internal void Export(string outputPath, Action<Dictionary<string, object>[]> output = null)')
$inject = @'
            if (output != null)
            {
                output(new[] { skeleton, staticColliders, snapshot, manifest });
                return;
            }
            Publish(outputPath,
'@
$source = $source.Replace('            Publish(outputPath,', $inject)
$raw = Join-Path $build.FullName 'KkaiReadOnlyCapture.BuildInput.cs'
[IO.File]::WriteAllText($raw, $source, [Text.UTF8Encoding]::new($false))
$dll = Join-Path $build.FullName "$AssemblyName.dll"
& dotnet $csc /nologo /noconfig /nostdlib+ /langversion:6 /target:library /deterministic+ /warnaserror+ "/out:$dll" $refs $raw $phaseTwo (Join-Path $phaseThree 'KkaiCalibrationNext.cs') (Join-Path $phaseThree 'KkaiNextEvidence.cs') (Join-Path $PSScriptRoot 'MasterCapture.cs') (Join-Path $PSScriptRoot 'MasterSurface.cs')
if ($LASTEXITCODE -ne 0) { throw "Compilation failed with exit $LASTEXITCODE" }
Get-Item -LiteralPath $dll

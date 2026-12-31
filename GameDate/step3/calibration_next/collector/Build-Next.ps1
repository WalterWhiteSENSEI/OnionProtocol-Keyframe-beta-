param(
    [Parameter(Mandatory)][string]$OutputDirectory,
    [string]$GameRoot = 'E:\H\Koikatu',
    [ValidatePattern('^[A-Za-z0-9_.-]+$')][string]$AssemblyName = 'KkaiCalibrationNext'
)
$ErrorActionPreference = 'Stop'
$sdks = @(& dotnet --list-sdks)
if (!$sdks -or $LASTEXITCODE -ne 0) { throw 'Install a .NET SDK with the Roslyn compiler.' }
$sdkLine = $sdks | Select-Object -Last 1
if ($sdkLine -notmatch '^(\S+) \[(.+)\]$') { throw "Unexpected SDK listing: $sdkLine" }
$compiler = Join-Path $Matches[2] "$($Matches[1])\Roslyn\bincore\csc.dll"
$managed = Join-Path $GameRoot 'CharaStudio_Data\Managed'
$references = 'mscorlib.dll','System.dll','System.Core.dll','UnityEngine.dll','Assembly-CSharp.dll','Assembly-CSharp-firstpass.dll' |
    ForEach-Object { '/reference:' + (Join-Path $managed $_) }
$references += '/reference:' + (Join-Path $GameRoot 'BepInEx\core\BepInEx.dll')
$output = New-Item -ItemType Directory -Path $OutputDirectory -Force
$assembly = Join-Path $output.FullName "$AssemblyName.dll"
$phaseOne = Join-Path $PSScriptRoot '..\..\step1\collector\KkaiReadOnlyCapture.cs'
$companion = Join-Path $PSScriptRoot '..\..\step2\calibration\collector\KkaiCalibrationCapture.cs'
$sharedSource = Get-Content -LiteralPath $phaseOne -Raw -Encoding utf8
foreach ($member in 'WriteJson','Record','Matrix') {
    $pattern = "(?m)^    private static ([^{};\r\n]* $member\()"
    if ([regex]::Matches($sharedSource, $pattern).Count -ne 1) {
        throw "Could not locate the phase-one serializer member $member."
    }
    $sharedSource = [regex]::Replace($sharedSource, $pattern, '    internal static $1')
}
$phaseOne = Join-Path $output.FullName 'KkaiReadOnlyCapture.BuildInput.cs'
[IO.File]::WriteAllText($phaseOne, $sharedSource, [Text.UTF8Encoding]::new($false))

& dotnet $compiler /nologo /noconfig /nostdlib+ /langversion:6 /target:library /deterministic+ /warnaserror+ "/out:$assembly" $references $phaseOne $companion (Join-Path $PSScriptRoot 'KkaiCalibrationNext.cs') (Join-Path $PSScriptRoot 'KkaiNextEvidence.cs')
if ($LASTEXITCODE -ne 0) { throw "Calibration collector could not compile (exit $LASTEXITCODE)." }
Get-Item -LiteralPath $assembly



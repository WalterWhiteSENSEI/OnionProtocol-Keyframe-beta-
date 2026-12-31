param(
    [Parameter(Mandatory)][string]$OutputDirectory,
    [string]$GameRoot = 'E:\H\Koikatu',
    [ValidatePattern('^[A-Za-z0-9_.-]+$')][string]$AssemblyName = 'KkaiReadOnlyCapture'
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
$assembly = Join-Path $output.FullName ("$AssemblyName.dll")
& dotnet $compiler /nologo /noconfig /nostdlib+ /langversion:6 /target:library /deterministic+ /warnaserror+ "/out:$assembly" $references (Join-Path $PSScriptRoot 'KkaiReadOnlyCapture.cs')
if ($LASTEXITCODE -ne 0) { throw "Capture could not compile (exit $LASTEXITCODE)." }
Get-Item -LiteralPath $assembly


param([switch]$Test)
$ErrorActionPreference = 'Stop'
$root = (Get-Item -LiteralPath $PSScriptRoot).Parent.Parent.Parent.FullName
$dest = Join-Path $root 'OnionProtocol-Keyframe-beta-'
$source = Join-Path (Split-Path $dest) 'OnionProtocol-Keyframe-beta-(src)'
$stage = Join-Path $dest '.build-44621fb'
New-Item -ItemType Directory -Force -Path $stage | Out-Null
$go = Join-Path $stage 'go\bin\go.exe'
if (-not (Test-Path -LiteralPath $go -PathType Leaf)) {
    $go = (Get-Command go -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    if (-not $go) { throw '请安装 Go 1.24.6 或更高版本，并将 go 加入 PATH。' }
}
$env:GOPATH = Join-Path $stage 'gopath'
$env:GOCACHE = Join-Path $stage 'gocache'
$env:GOMODCACHE = Join-Path $env:GOPATH 'pkg\mod'
$scratch = Join-Path $root '临时（已归档）\构建'
New-Item -ItemType Directory -Force -Path $scratch | Out-Null
$env:GOTMPDIR = $scratch
$env:TEMP = $scratch
$env:TMP = $scratch
$env:CGO_ENABLED = '0'
$env:GOWORK = 'off'
$env:GOTOOLCHAIN = 'local'
$env:GOENV = 'off'
$env:GOTELEMETRY = 'off'
$study = Join-Path (Split-Path $PSScriptRoot) '关键帧调查'
$overlay = Join-Path $scratch 'overlay.json'
$mod = Join-Path $PSScriptRoot 'kkai.mod'
# Go 从上游模块根目录解析映射两侧的相对路径。
$map = [ordered]@{}
function Add-Overlay($virtual, $real, $folder = $PSScriptRoot) {
    $map[$virtual] = [IO.Path]::GetRelativePath($source, (Join-Path $folder $real)).Replace('\','/')
}
Add-Overlay 'internal/desktop/scene_objects.go' 'scene_objects_key_first.go' (Join-Path (Split-Path $PSScriptRoot) '框架对照')
Add-Overlay 'internal/desktop/scene_timeline.go' 'scene_timeline_keyframes.go' $study
$paths = Get-Content -Raw -Encoding utf8 -LiteralPath (Join-Path $study '控制器路径.json') | ConvertFrom-Json
$groups = Get-Content -Raw -Encoding utf8 -LiteralPath (Join-Path $study '原生控制组.json') | ConvertFrom-Json
if ($paths.fk.Count -ne 54 -or $paths.ik.Count -ne 13 -or $groups.fk_parts.Count -ne 7) {
    throw '控制路径或控制组与标定记录不一致'
}
$controls = [ordered]@{FK=$paths.fk; IK=$paths.ik; Parts=$groups.fk_parts} | ConvertTo-Json -Depth 8 -Compress
$quoted = ConvertTo-Json -InputObject $controls -Compress
@("package desktop", "const kkaiPaths = $quoted") | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'kkai_paths.go') -Encoding utf8
foreach ($file in Get-ChildItem -LiteralPath $PSScriptRoot -Filter 'kkai_*.go') {
    Add-Overlay "internal/desktop/$($file.Name)" $file.Name
}
Add-Overlay 'internal/desktop/kkai_key_count_test.go' 'kkai_key_count_test.go' $study
Add-Overlay 'main.go' 'main.go'
$frontend = Get-Content -Raw -Encoding utf8 -LiteralPath (Join-Path $source 'frontend/scene.js')
$preview = 'canExport && (data.interpolable_count > rows.length || rows.some('
if ($frontend.Split($preview).Count -ne 2) { throw '请重新核对关键帧预览' }
$frontend = $frontend.Replace($preview, 'canExport && (last > scale || data.interpolable_count > rows.length || rows.some(')
$hook = '    window.onionI18n.present(report, () => window.onionReportText(raw));'
if ($frontend.Split($hook).Count -ne 2) { throw '请重新核对分析报告入口' }
$addon = Get-Content -Raw -Encoding utf8 -LiteralPath (Join-Path $PSScriptRoot 'ask.js')
$frontend.Replace($hook, $hook + [Environment]::NewLine + $addon) | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'scene.js') -Encoding utf8
Add-Overlay 'frontend/scene.js' 'scene.js'
@{Replace=$map} | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $overlay -Encoding utf8
$flags = @("-overlay=$overlay", "-modfile=$mod", '-mod=readonly', '-buildvcs=false')

# 仅在显式指定样本或目录时查找 S01。缺省情况下 TestKKAIEmbedded 自行跳过。
if ($Test -and $env:KKAI_TEST_SCENE) {
    $env:KKAI_TEST_SCENE = (Get-Item -LiteralPath $env:KKAI_TEST_SCENE).FullName
} elseif ($Test -and $env:KKAI_STUDIO_SCENES -and (Test-Path -LiteralPath $env:KKAI_STUDIO_SCENES -PathType Container)) {
    $scenes = (Get-Item -LiteralPath $env:KKAI_STUDIO_SCENES).FullName
    $sample = (Get-Content -Raw -Encoding utf8 -LiteralPath (Join-Path $study '场景卡索引.json') | ConvertFrom-Json)[0]
    foreach ($png in Get-ChildItem -File -LiteralPath $scenes -Recurse -Filter '*.png') {
        $rel = [IO.Path]::GetRelativePath($scenes, $png.FullName).Replace('\','/')
        $hash = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes($rel)))
        if ($hash -eq $sample.PathHash) {
            $env:KKAI_TEST_SCENE = $png.FullName
            break
        }
    }
}
Push-Location -LiteralPath $source
try {
    if ($Test) {
        & $go test @flags -count=1 -run 'TestKKAI|TestScene|Test.*Scene' -v ./internal/desktop
    } else {
        $out = Join-Path $dest '双接口研究'
        New-Item -ItemType Directory -Force -Path $out | Out-Null
        $binary = Join-Path $out 'OnionProtocol.KKAI.exe'
        $native = Join-Path (Split-Path $PSScriptRoot) '时间轴实机/全身求解.cpp'
        & g++ -std=c++14 -O3 -Wall -Wextra -Werror -static $native -o (Join-Path $out 'kkai-fullbody.exe')
        if ($LASTEXITCODE -ne 0) { throw "C++ exit $LASTEXITCODE" }
        & $go build -mod=readonly -buildvcs=false -tags 'desktop,production' -ldflags '-s -w -H windowsgui' -o (Join-Path $dest 'OnionProtocol.V3.exe') .
        if ($LASTEXITCODE -ne 0) { throw "Upstream Go exit $LASTEXITCODE" }
        & $go build @flags -tags 'desktop,production' -ldflags '-s -w -H windowsgui' -o $binary .
    }
    if ($LASTEXITCODE -ne 0) { throw "Go exit $LASTEXITCODE" }
} finally { Pop-Location }

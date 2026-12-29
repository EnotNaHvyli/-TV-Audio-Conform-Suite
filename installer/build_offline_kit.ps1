<#
.SYNOPSIS
    Builds the self-contained offline per-user installation kit for TV Audio Conform Suite.
.DESCRIPTION
    Builds fast-starting conform_ui.exe and downmix_ui.exe via PyInstaller using %TEMP%
    workpaths and no UPX, stages the closed runtime layout under
    %TEMP%\TV-Audio-Conform-Suite-Offline with SHA256SUMS.txt, and packs it into
    TV-Audio-Conform-Suite-Offline-win64.zip in the repository root.
#>
[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$StageDir = Join-Path $env:TEMP "TV-Audio-Conform-Suite-Offline"
$StageBinDir = Join-Path $StageDir "bin"
$OutZip = Join-Path $RepoRoot "TV-Audio-Conform-Suite-Offline-win64.zip"

$FfmpegSrc = Join-Path $RepoRoot "dist\ffmpeg.exe"
$FfprobeSrc = Join-Path $RepoRoot "dist\ffprobe.exe"

if (-not (Test-Path -LiteralPath $FfmpegSrc)) {
    throw "Missing source binary: $FfmpegSrc"
}
if (-not (Test-Path -LiteralPath $FfprobeSrc)) {
    throw "Missing source binary: $FfprobeSrc"
}

if (Test-Path -LiteralPath $StageDir) {
    Remove-Item -LiteralPath $StageDir -Recurse -Force
}
New-Item -ItemType Directory -Path $StageBinDir -Force | Out-Null

$Apps = @(
    @{ Name = "conform_ui"; Entry = "conform_24_25\src\ui_conform.py"; PathEx = "conform_24_25\src" },
    @{ Name = "downmix_ui"; Entry = "downmix_51_20\src\ui_downmix.py"; PathEx = "downmix_51_20\src" }
)

foreach ($app in $Apps) {
    $workPath = Join-Path $env:TEMP ("pyinstaller_offline_" + $app.Name)
    $distPath = Join-Path $env:TEMP ("pyinstaller_offline_dist_" + $app.Name)
    $specPath = Join-Path $env:TEMP ("pyinstaller_offline_spec_" + $app.Name)

    foreach ($p in @($workPath, $distPath, $specPath)) {
        if (Test-Path -LiteralPath $p) {
            Remove-Item -LiteralPath $p -Recurse -Force
        }
    }

    Write-Host "[BUILD] $($app.Name) (no UPX, TEMP workpath)..."
    & py -m PyInstaller `
        --noconfirm `
        --clean `
        --onefile `
        --windowed `
        --noupx `
        --name $app.Name `
        --paths (Join-Path $RepoRoot $app.PathEx) `
        --workpath $workPath `
        --distpath $distPath `
        --specpath $specPath `
        (Join-Path $RepoRoot $app.Entry)

    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed for $($app.Name) with exit code $LASTEXITCODE"
    }

    $builtExe = Join-Path $distPath ($app.Name + ".exe")
    if (-not (Test-Path -LiteralPath $builtExe)) {
        throw "Expected executable not found: $builtExe"
    }
    Copy-Item -LiteralPath $builtExe -Destination (Join-Path $StageDir ($app.Name + ".exe")) -Force
}

Write-Host "[STAGE] Copying ffmpeg.exe and ffprobe.exe..."
Copy-Item -LiteralPath $FfmpegSrc -Destination (Join-Path $StageBinDir "ffmpeg.exe") -Force
Copy-Item -LiteralPath $FfprobeSrc -Destination (Join-Path $StageBinDir "ffprobe.exe") -Force

foreach ($script in @("install.ps1", "uninstall.ps1", "Install.cmd", "Uninstall.cmd")) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $script) -Destination (Join-Path $StageDir $script) -Force
}

Write-Host "[HASH] Generating SHA256SUMS.txt..."
$HashTargets = @(
    "conform_ui.exe",
    "downmix_ui.exe",
    "bin\ffmpeg.exe",
    "bin\ffprobe.exe",
    "install.ps1",
    "uninstall.ps1",
    "Install.cmd",
    "Uninstall.cmd"
)

$Lines = foreach ($rel in $HashTargets) {
    $full = Join-Path $StageDir $rel
    $h = (Get-FileHash -Algorithm SHA256 -LiteralPath $full).Hash.ToLowerInvariant()
    "$h  $rel"
}
[System.IO.File]::WriteAllLines((Join-Path $StageDir "SHA256SUMS.txt"), $Lines, [System.Text.UTF8Encoding]::new($false))

if (Test-Path -LiteralPath $OutZip) {
    Remove-Item -LiteralPath $OutZip -Force
}
Write-Host "[ZIP] Packing $OutZip..."
Compress-Archive -Path (Join-Path $StageDir "*") -DestinationPath $OutZip -CompressionLevel Optimal -Force

Write-Host "[DONE] Offline kit staged at: $StageDir"
Write-Host "[DONE] Archive created at: $OutZip"

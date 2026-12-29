param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\TV Audio Conform Suite"),
    [switch]$NoShortcuts
)

$ErrorActionPreference = "Stop"
$sourceDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$sumsFile = Join-Path $sourceDir "SHA256SUMS.txt"

if (-not (Test-Path -LiteralPath $sumsFile)) {
    throw "Missing SHA256SUMS.txt in $sourceDir"
}

New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $InstallDir "bin") | Out-Null

$entries = Get-Content -LiteralPath $sumsFile | Where-Object { $_.Trim() -ne "" }
foreach ($line in $entries) {
    $parts = $line -split "\s+", 2
    $expectedHash = $parts[0].Trim().ToUpperInvariant()
    $relPath = $parts[1].Trim().TrimStart("*")

    $src = Join-Path $sourceDir $relPath
    $dst = Join-Path $InstallDir $relPath
    $dstParent = Split-Path -Parent $dst
    if ($dstParent -and -not (Test-Path -LiteralPath $dstParent)) {
        New-Item -ItemType Directory -Force -Path $dstParent | Out-Null
    }

    Copy-Item -LiteralPath $src -Destination $dst -Force
    $actualHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $dst).Hash.ToUpperInvariant()
    if ($actualHash -ne $expectedHash) {
        throw "SHA-256 mismatch for $relPath (expected $expectedHash, got $actualHash)"
    }
}

Copy-Item -LiteralPath $sumsFile -Destination (Join-Path $InstallDir "SHA256SUMS.txt") -Force
Copy-Item -LiteralPath (Join-Path $sourceDir "uninstall.ps1") -Destination (Join-Path $InstallDir "uninstall.ps1") -Force
Copy-Item -LiteralPath (Join-Path $sourceDir "Uninstall.cmd") -Destination (Join-Path $InstallDir "Uninstall.cmd") -Force

if (-not $NoShortcuts) {
    $shell = New-Object -ComObject WScript.Shell
    $startMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\TV Audio Conform Suite"
    $desktopDir = [Environment]::GetFolderPath("Desktop")
    New-Item -ItemType Directory -Force -Path $startMenuDir | Out-Null

    $apps = @(
        @{ Name = "TV Audio Conform"; Exe = "conform_ui.exe" },
        @{ Name = "TV Audio Downmix"; Exe = "downmix_ui.exe" }
    )
    foreach ($app in $apps) {
        foreach ($folder in @($startMenuDir, $desktopDir)) {
            $lnk = $shell.CreateShortcut((Join-Path $folder "$($app.Name).lnk"))
            $lnk.TargetPath = Join-Path $InstallDir $app.Exe
            $lnk.WorkingDirectory = $InstallDir
            $lnk.Save()
        }
    }
}

Write-Host "Installed and verified in: $InstallDir" -ForegroundColor Green

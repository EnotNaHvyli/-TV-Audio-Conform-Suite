param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\TV Audio Conform Suite")
)

$ErrorActionPreference = "Stop"
$NormalizedInstallDir = [System.IO.Path]::GetFullPath($InstallDir)

foreach ($procName in @("conform_ui", "downmix_ui")) {
    Get-Process -Name $procName -ErrorAction SilentlyContinue | ForEach-Object {
        try {
            if ($_.Path -and $_.Path.StartsWith($NormalizedInstallDir, [System.StringComparison]::OrdinalIgnoreCase)) {
                Stop-Process -Id $_.Id -Force
            }
        } catch {}
    }
}

$startMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\TV Audio Conform Suite"
$desktopDir = [Environment]::GetFolderPath("Desktop")
foreach ($lnkName in @("TV Audio Conform.lnk", "TV Audio Downmix.lnk")) {
    $desktopLnk = Join-Path $desktopDir $lnkName
    if (Test-Path -LiteralPath $desktopLnk) { Remove-Item -LiteralPath $desktopLnk -Force }
}
if (Test-Path -LiteralPath $startMenuDir) {
    Remove-Item -LiteralPath $startMenuDir -Recurse -Force
}
if (Test-Path -LiteralPath $NormalizedInstallDir) {
    Remove-Item -LiteralPath $InstallDir -Recurse -Force
}

Write-Host "Removed: $NormalizedInstallDir" -ForegroundColor Green

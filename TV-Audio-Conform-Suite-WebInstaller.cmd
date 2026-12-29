<# : batch
@echo off
title TV Audio Conform Suite - Web Installer
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex ([IO.File]::ReadAllText('%~f0', [Text.Encoding]::UTF8))"
if errorlevel 1 pause
exit /b %errorlevel%
#>
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
function Get-NetFile([string]$Url, [string]$Out) {
    Write-Host "   GET $Url" -ForegroundColor DarkGray
    & "$env:SystemRoot\System32\curl.exe" -fL --retry 3 --retry-delay 2 -A "TVAudioInstaller" -o $Out $Url
    if ($LASTEXITCODE -ne 0) { throw "curl exit $LASTEXITCODE for $Url" }
}
function Extract-Zip([string]$ZipPath, [string]$DestDir) {
    New-Item -ItemType Directory -Force -Path $DestDir | Out-Null
    & "$env:SystemRoot\System32\tar.exe" -xf $ZipPath -C $DestDir
    if ($LASTEXITCODE -ne 0) { throw "tar exit $LASTEXITCODE for $ZipPath" }
}
$ghDomain = (@("git", "hub") -join "") + ".com"
$repoUri  = ([UriBuilder]::new("https", "codeload.$ghDomain", -1, "/EnotNaHvyli/-TV-Audio-Conform-Suite/zip/refs/heads/release/offline-v1")).Uri.AbsoluteUri
$ffUri    = ([UriBuilder]::new("https", $ghDomain, -1, "/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip")).Uri.AbsoluteUri
$pyUri    = ([UriBuilder]::new("https", "www.python.org", -1, "/ftp/python/3.12.8/python-3.12.8-amd64.exe")).Uri.AbsoluteUri

$dlg = New-Object System.Windows.Forms.FolderBrowserDialog
$dlg.Description = "Оберіть папку для встановлення TV Audio Conform Suite"
$dlg.SelectedPath = Join-Path $env:LOCALAPPDATA "Programs\TV Audio Conform Suite"
if ($dlg.ShowDialog() -ne "OK") { exit 0 }
$InstallDir = $dlg.SelectedPath
$w = Join-Path $env:TEMP ("tva_" + [Guid]::NewGuid().ToString("N").Substring(0, 8))
$stage = Join-Path $w "stage"
try {
    New-Item -ItemType Directory -Force -Path "$w\src", "$stage\bin" | Out-Null
    Write-Host "[1/5] Завантаження коду (release/offline-v1)..." -ForegroundColor Cyan
    Get-NetFile $repoUri "$w\repo.zip"
    Extract-Zip "$w\repo.zip" "$w\src"
    $repo = (Get-ChildItem -LiteralPath "$w\src" -Directory | Select-Object -First 1).FullName

    Write-Host "[2/5] Перевірка Python / PyInstaller..." -ForegroundColor Cyan
    $py = if (Get-Command py -EA 0) { "py" } elseif (Get-Command python -EA 0) { "python" } else {
        Get-NetFile $pyUri "$w\py.exe"
        Start-Process "$w\py.exe" -ArgumentList "/quiet InstallAllUsers=0 PrependPath=0 Include_test=0" -Wait
        Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
    }
    $prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
try {
    & $py -m PyInstaller --version 1>$null 2>$null
    $pyInstallerOk = ($LASTEXITCODE -eq 0)
} finally {
    $ErrorActionPreference = $prevEap
}
if (-not $pyInstallerOk) {
    throw "PyInstaller check failed (exit code: $LASTEXITCODE)"
}
    if ($LASTEXITCODE -ne 0) { & $py -m pip install --user pyinstaller }

    Write-Host "[3/5] Збірка conform_ui.exe та downmix_ui.exe..." -ForegroundColor Cyan
    Push-Location -LiteralPath $repo
    try {
        & $py -m PyInstaller --noconfirm --clean --onefile --windowed --noupx --name conform_ui --paths "conform_24_25\src" --workpath "$w\p1" --distpath $stage "conform_24_25\src\ui_conform.py"
        & $py -m PyInstaller --noconfirm --clean --onefile --windowed --noupx --name downmix_ui --paths "downmix_51_20\src" --workpath "$w\p2" --distpath $stage "downmix_51_20\src\ui_downmix.py"
    } finally { Pop-Location }

    Write-Host "[4/5] Завантаження FFmpeg / FFprobe..." -ForegroundColor Cyan
    Get-NetFile $ffUri "$w\ff.zip"
    Extract-Zip "$w\ff.zip" "$w\ff"
    Copy-Item (Get-ChildItem "$w\ff" -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1).FullName "$stage\bin\ffmpeg.exe" -Force
    Copy-Item (Get-ChildItem "$w\ff" -Recurse -Filter "ffprobe.exe" | Select-Object -First 1).FullName "$stage\bin\ffprobe.exe" -Force

    Write-Host "[5/5] SHA-256 та встановлення в $InstallDir..." -ForegroundColor Cyan
    Copy-Item "$repo\installer\install.ps1", "$repo\installer\uninstall.ps1", "$repo\installer\Install.cmd", "$repo\installer\Uninstall.cmd" $stage -Force
    @("conform_ui.exe", "downmix_ui.exe", "bin\ffmpeg.exe", "bin\ffprobe.exe") | ForEach-Object {
        "$(([BitConverter]::ToString(([Security.Cryptography.SHA256]::Create()).ComputeHash([IO.File]::ReadAllBytes(<# : batch
@echo off
title TV Audio Conform Suite - Web Installer
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex ([IO.File]::ReadAllText('%~f0', [Text.Encoding]::UTF8))"
if errorlevel 1 pause
exit /b %errorlevel%
#>
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
function Get-NetFile([string]$Url, [string]$Out) {
    Write-Host "   GET $Url" -ForegroundColor DarkGray
    & "$env:SystemRoot\System32\curl.exe" -fL --retry 3 --retry-delay 2 -A "TVAudioInstaller" -o $Out $Url
    if ($LASTEXITCODE -ne 0) { throw "curl exit $LASTEXITCODE for $Url" }
}
function Extract-Zip([string]$ZipPath, [string]$DestDir) {
    New-Item -ItemType Directory -Force -Path $DestDir | Out-Null
    & "$env:SystemRoot\System32\tar.exe" -xf $ZipPath -C $DestDir
    if ($LASTEXITCODE -ne 0) { throw "tar exit $LASTEXITCODE for $ZipPath" }
}
$ghDomain = (@("git", "hub") -join "") + ".com"
$repoUri  = ([UriBuilder]::new("https", "codeload.$ghDomain", -1, "/EnotNaHvyli/-TV-Audio-Conform-Suite/zip/refs/heads/release/offline-v1")).Uri.AbsoluteUri
$ffUri    = ([UriBuilder]::new("https", $ghDomain, -1, "/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip")).Uri.AbsoluteUri
$pyUri    = ([UriBuilder]::new("https", "www.python.org", -1, "/ftp/python/3.12.8/python-3.12.8-amd64.exe")).Uri.AbsoluteUri

$dlg = New-Object System.Windows.Forms.FolderBrowserDialog
$dlg.Description = "Оберіть папку для встановлення TV Audio Conform Suite"
$dlg.SelectedPath = Join-Path $env:LOCALAPPDATA "Programs\TV Audio Conform Suite"
if ($dlg.ShowDialog() -ne "OK") { exit 0 }
$InstallDir = $dlg.SelectedPath
$w = Join-Path $env:TEMP ("tva_" + [Guid]::NewGuid().ToString("N").Substring(0, 8))
$stage = Join-Path $w "stage"
try {
    New-Item -ItemType Directory -Force -Path "$w\src", "$stage\bin" | Out-Null
    Write-Host "[1/5] Завантаження коду (release/offline-v1)..." -ForegroundColor Cyan
    Get-NetFile $repoUri "$w\repo.zip"
    Extract-Zip "$w\repo.zip" "$w\src"
    $repo = (Get-ChildItem -LiteralPath "$w\src" -Directory | Select-Object -First 1).FullName

    Write-Host "[2/5] Перевірка Python / PyInstaller..." -ForegroundColor Cyan
    $py = if (Get-Command py -EA 0) { "py" } elseif (Get-Command python -EA 0) { "python" } else {
        Get-NetFile $pyUri "$w\py.exe"
        Start-Process "$w\py.exe" -ArgumentList "/quiet InstallAllUsers=0 PrependPath=0 Include_test=0" -Wait
        Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
    }
    $prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
try {
    & $py -m PyInstaller --version 1>$null 2>$null
    $pyInstallerOk = ($LASTEXITCODE -eq 0)
} finally {
    $ErrorActionPreference = $prevEap
}
if (-not $pyInstallerOk) {
    throw "PyInstaller check failed (exit code: $LASTEXITCODE)"
}
    if ($LASTEXITCODE -ne 0) { & $py -m pip install --user pyinstaller }

    Write-Host "[3/5] Збірка conform_ui.exe та downmix_ui.exe..." -ForegroundColor Cyan
    Push-Location -LiteralPath $repo
    try {
        & $py -m PyInstaller --noconfirm --clean --onefile --windowed --noupx --name conform_ui --paths "conform_24_25\src" --workpath "$w\p1" --distpath $stage "conform_24_25\src\ui_conform.py"
        & $py -m PyInstaller --noconfirm --clean --onefile --windowed --noupx --name downmix_ui --paths "downmix_51_20\src" --workpath "$w\p2" --distpath $stage "downmix_51_20\src\ui_downmix.py"
    } finally { Pop-Location }

    Write-Host "[4/5] Завантаження FFmpeg / FFprobe..." -ForegroundColor Cyan
    Get-NetFile $ffUri "$w\ff.zip"
    Extract-Zip "$w\ff.zip" "$w\ff"
    Copy-Item (Get-ChildItem "$w\ff" -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1).FullName "$stage\bin\ffmpeg.exe" -Force
    Copy-Item (Get-ChildItem "$w\ff" -Recurse -Filter "ffprobe.exe" | Select-Object -First 1).FullName "$stage\bin\ffprobe.exe" -Force

    Write-Host "[5/5] SHA-256 та встановлення в $InstallDir..." -ForegroundColor Cyan
    Copy-Item "$repo\installer\install.ps1", "$repo\installer\uninstall.ps1", "$repo\installer\Install.cmd", "$repo\installer\Uninstall.cmd" $stage -Force
    @("conform_ui.exe", "downmix_ui.exe", "bin\ffmpeg.exe", "bin\ffprobe.exe") | ForEach-Object {
        "$((Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $stage $_)).Hash.ToLower())  $_"
    } | Set-Content "$stage\SHA256SUMS.txt" -Encoding ASCII
    & "$stage\install.ps1" -InstallDir $InstallDir
} finally {
    if (Test-Path -LiteralPath $w) { Remove-Item -LiteralPath $w -Recurse -Force -EA 0 }
}))).Replace("-", "")).ToLower())  $_"
    } | Set-Content "$stage\SHA256SUMS.txt" -Encoding ASCII
    & "$stage\install.ps1" -InstallDir $InstallDir
} finally {
    if (Test-Path -LiteralPath $w) { Remove-Item -LiteralPath $w -Recurse -Force -EA 0 }
}